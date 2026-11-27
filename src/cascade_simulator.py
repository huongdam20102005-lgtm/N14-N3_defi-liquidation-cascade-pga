"""Bộ máy mô phỏng Liquidation Cascade 7 bước chuẩn nhân quả Blockchain (Lending + PGA + Uniswap V2).

Tuân thủ nghiêm ngặt thứ tự nhân quả trong từng vòng Cascade:
  Bước 1: Lọc các vị thế đủ điều kiện thanh lý (HF < 1) tại giá giao ngay hiện tại.
  Bước 2: Tính lợi nhuận ước tính trước giao dịch V_ex_ante bằng hàm đọc độc lập
          `quote_individual_sells` trên dự trữ pool hiện hành (mô phỏng hành vi đánh giá
          phân tán trong Mempool trước khi thấy tổng lượng xả cùng block, tránh lỗi
          đóng băng giả trên bể thanh khoản mỏng).
  Bước 3: Chạy đấu giá PGA / Dutch Auction TRƯỚC khi cập nhật C hoặc D để xác định `won_mask` và phí gas.
  Bước 4: Cập nhật đồng thời thế chấp C và dư nợ D CHỈ cho các vị thế thắng `won_mask`.
  Bước 5: Gom tổng lượng WETH thực sự bị tịch thu (`Delta_X`) trên tập `won_mask`.
  Bước 6: Thực thi ĐÚNG 1 LẦN swap gộp trên Uniswap V2 (`x * y = k`) -> `avg_exec_price`, `P_{t+1}`.
  Bước 7: Chốt lợi nhuận thực nhận ex-post từ `avg_exec_price` (không tính trùng trượt giá
          và không cộng trùng 3 loại gas, giữ nguyên hiệu ứng Winner's Curse thực tế),
          sau đó đẩy giá spot mới `P_{t+1}` sang vòng tiếp theo.

Các chỉ số nợ cuối kỳ (`unliquidated_debt_usd`, `realized_zero_collateral_deficit_usd`,
`residual_unbacked_debt_usd`) CHỈ được đánh giá sau khi vòng lặp kết thúc hoàn toàn.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.amm_market import UniswapV2Pool
from src.config import (
    BONUS,
    CLOSE_FACTOR_NORMAL,
    DEFAULT_BASE_GAS_USD,
    DEFAULT_CONGESTION_ALPHA,
    DEFAULT_SWAP_FEE,
    LT,
    P0,
    depth_L_to_usdc_reserve,
)
from src.lending_pool import (
    apply_liquidation_update,
    compute_health_factor,
    compute_liquidation_proposal,
    evaluate_terminal_debt_states,
)
from src.pga_game import (
    simulate_dutch_auction,
    simulate_realistic_n_bot_pga,
    simulate_theoretical_all_pay_pga,
)


def run_cascade_simulation(
    positions: dict[str, np.ndarray],
    shock: float = -0.10,
    usdc_reserve: float | None = None,
    depth_L: float | None = None,
    bonus: float = BONUS,
    close_factor: float = CLOSE_FACTOR_NORMAL,
    use_v3_dual_close: bool = False,
    dynamic_bonus: bool = False,
    n_bots: int = 5,
    base_gas_usd: float = DEFAULT_BASE_GAS_USD,
    congestion_alpha: float = DEFAULT_CONGESTION_ALPHA,
    pga_mode: str = "realistic",
    swap_fee: float = DEFAULT_SWAP_FEE,
    max_rounds: int = 50,
    seed: int = 42,
    p0: float = P0,
    lt: float = LT,
    dutch_max_bonus: float = 0.10,
    cost_low: float = 5.0,
    cost_high: float = 80.0,
    revert_gas_usd: float = 10.0,
) -> tuple[dict[str, float | int | str], pd.DataFrame]:
    """Chạy một lượt mô phỏng Liquidation Cascade hoàn chỉnh theo đúng quy trình 7 bước nhân quả."""
    if pga_mode not in {"realistic", "all_pay", "dutch_auction"}:
        raise ValueError(f"Unsupported pga_mode: {pga_mode}")
    if usdc_reserve is None:
        if depth_L is None:
            raise ValueError("Provide either `usdc_reserve` or `depth_L`.")
        usdc_reserve = depth_L_to_usdc_reserve(depth_L)

    rng = np.random.default_rng(seed)
    pool = UniswapV2Pool(usdc_reserve=usdc_reserve, initial_price=p0, fee=swap_fee)
    shocked_price = float(p0) * (1.0 + float(shock))
    pool.apply_exogenous_price_shock(shocked_price)

    C = positions["collateral"].copy()
    D = positions["debt"].copy()
    part_mask = np.zeros(len(C), dtype=bool)

    initial_total_debt = float(D.sum())
    initial_total_coll_usd = float(C.sum() * p0)

    total_repaid_usd = 0.0
    total_sold_eth = 0.0
    total_sold_usd_spot = 0.0
    total_usdc_received = 0.0
    total_base_gas_usd = 0.0
    total_winner_priority_bids_usd = 0.0
    total_loser_pga_or_revert_gas_usd = 0.0
    total_pga_excess_gas_burned_usd = 0.0
    total_winner_private_cost_usd = 0.0
    total_realized_winner_pnl_usd = 0.0
    total_liquidations = 0
    final_round_skipped = 0
    completed_rounds = 0

    log = [
        {
            "round": 0,
            "spot_price": pool.spot_price,
            "eligible_count": 0,
            "won_count": 0,
            "skipped_count": 0,
            "repaid_usd": 0.0,
            "sold_eth": 0.0,
            "sold_usd_spot": 0.0,
            "usdc_out": 0.0,
            "avg_exec_price": pool.spot_price,
            "base_gas_usd": 0.0,
            "winner_priority_bids_usd": 0.0,
            "loser_gas_usd": 0.0,
            "pga_excess_gas_usd": 0.0,
            "realized_winner_pnl_usd": 0.0,
            "price_impact_pct": 0.0,
        }
    ]

    for r in range(1, max_rounds + 1):
        spot = pool.spot_price

        # --- Bước 1: Lọc vị thế đủ điều kiện (HF < 1) ---
        hf_curr = compute_health_factor(C, D, spot, lt)
        eligible_mask = (hf_curr < 1.0) & (D > 1e-6) & (C > 1e-9)
        n_eligible = int(eligible_mask.sum())
        if n_eligible == 0:
            break

        if dynamic_bonus:
            round_bonus = min(0.10, float(bonus) + 0.02 * min(2.5, n_eligible / 80.0))
        else:
            round_bonus = float(bonus)

        prop = compute_liquidation_proposal(
            C,
            D,
            price=spot,
            lt=lt,
            bonus=round_bonus,
            close_factor=close_factor,
            use_v3_dual_close=use_v3_dual_close,
        )

        # --- Bước 2: Ước tính ex-ante (đọc AMM độc lập từng vị thế, KHÔNG đổi pool) ---
        g_base_t = float(base_gas_usd) * (1.0 + float(congestion_alpha) * (n_eligible / 50.0))
        p_hat_vec = pool.quote_individual_sells(prop["seized_eth"])
        v_ex_ante = prop["seized_eth"] * p_hat_vec - prop["repay_usd"] - g_base_t

        # --- Bước 3: Chạy PGA / Dutch Auction TRƯỚC khi cập nhật C & D ---
        won_mask = np.zeros_like(eligible_mask, dtype=bool)
        g_win_arr = np.zeros(len(C), dtype=float)
        loser_gas_arr = np.zeros(len(C), dtype=float)
        excess_gas_arr = np.zeros(len(C), dtype=float)
        c_win_arr = np.zeros(len(C), dtype=float)
        exec_repay = prop["repay_usd"].copy()
        exec_seized = prop["seized_eth"].copy()

        eligible_indices = np.flatnonzero(eligible_mask)
        for idx in eligible_indices:
            if pga_mode == "realistic":
                res = simulate_realistic_n_bot_pga(
                    V_ex_ante=float(v_ex_ante[idx]),
                    n_bots=n_bots,
                    rng=rng,
                    cost_low=cost_low,
                    cost_high=cost_high,
                    revert_gas_usd=revert_gas_usd,
                )
                if res["executed"]:
                    won_mask[idx] = True
                    g_win_arr[idx] = float(res["winner_priority_bid"])
                    loser_gas_arr[idx] = float(res["loser_revert_gas_usd"])
                    excess_gas_arr[idx] = float(res["total_pga_excess_gas_usd"])
                    c_win_arr[idx] = float(res["winner_private_cost_usd"])
            elif pga_mode == "all_pay":
                res = simulate_theoretical_all_pay_pga(
                    V_ex_ante=float(v_ex_ante[idx]),
                    n_bots=n_bots,
                    rng=rng,
                )
                if res["executed"]:
                    won_mask[idx] = True
                    g_win_arr[idx] = float(res["winner_priority_bid"])
                    loser_gas_arr[idx] = float(res["loser_pga_gas_usd"])
                    excess_gas_arr[idx] = float(res["total_pga_excess_gas_usd"])
                    c_win_arr[idx] = 0.0
            else:  # dutch_auction
                res = simulate_dutch_auction(
                    repay_usd=float(prop["repay_usd"][idx]),
                    collateral_eth=float(C[idx]),
                    spot_price=spot,
                    quote_avg_price=float(p_hat_vec[idx]),
                    base_gas_usd=g_base_t,
                    n_bots=n_bots,
                    rng=rng,
                    max_bonus=dutch_max_bonus,
                    cost_low=cost_low,
                    cost_high=cost_high,
                )
                if res["executed"]:
                    won_mask[idx] = True
                    exec_repay[idx] = float(res["effective_repay_usd"])
                    exec_seized[idx] = float(res["effective_seized_eth"])
                    g_win_arr[idx] = 0.0
                    loser_gas_arr[idx] = 0.0
                    excess_gas_arr[idx] = 0.0
                    c_win_arr[idx] = float(res["winner_private_cost_usd"])

        n_won = int(won_mask.sum())
        n_skipped = n_eligible - n_won
        final_round_skipped = n_skipped

        if n_won == 0:
            log.append(
                {
                    "round": r,
                    "spot_price": spot,
                    "eligible_count": n_eligible,
                    "won_count": 0,
                    "skipped_count": n_skipped,
                    "repaid_usd": 0.0,
                    "sold_eth": 0.0,
                    "sold_usd_spot": 0.0,
                    "usdc_out": 0.0,
                    "avg_exec_price": spot,
                    "base_gas_usd": 0.0,
                    "winner_priority_bids_usd": 0.0,
                    "loser_gas_usd": 0.0,
                    "pga_excess_gas_usd": 0.0,
                    "realized_winner_pnl_usd": 0.0,
                    "price_impact_pct": 0.0,
                }
            )
            break

        # --- Bước 4: Cập nhật đồng thời C và D CHỈ cho các vị thế thắng ---
        C, D, part_mask = apply_liquidation_update(
            C, D, part_mask, won_mask, exec_repay, exec_seized
        )

        # --- Bước 5: Gom tổng lượng WETH thực sự bị tịch thu ---
        delta_eth = float(exec_seized[won_mask].sum())
        round_repaid = float(exec_repay[won_mask].sum())
        sold_usd_spot = delta_eth * spot

        # --- Bước 6: Thực thi ĐÚNG 1 LẦN swap gộp trên Uniswap V2 ---
        swap = pool.execute_batch_sell(delta_eth)
        avg_exec_price = swap["avg_exec_price"]
        usdc_out = swap["usdc_out"]
        new_spot = swap["new_spot_price"]

        # --- Bước 7: Chốt PnL thực tế ex-post từ `avg_exec_price` (không trùng trượt giá/gas) ---
        round_base_gas = n_won * g_base_t
        round_g_win = float(g_win_arr[won_mask].sum())
        round_loser_gas = float(loser_gas_arr[won_mask].sum())
        round_excess_gas = float(excess_gas_arr[won_mask].sum())
        round_c_win = float(c_win_arr[won_mask].sum())
        pnl_vec = (
            (exec_seized[won_mask] * avg_exec_price - exec_repay[won_mask])
            - g_base_t
            - g_win_arr[won_mask]
            - c_win_arr[won_mask]
        )
        round_realized_pnl = float(pnl_vec.sum())

        completed_rounds = r
        total_liquidations += n_won
        total_repaid_usd += round_repaid
        total_sold_eth += delta_eth
        total_sold_usd_spot += sold_usd_spot
        total_usdc_received += usdc_out
        total_base_gas_usd += round_base_gas
        total_winner_priority_bids_usd += round_g_win
        total_loser_pga_or_revert_gas_usd += round_loser_gas
        total_pga_excess_gas_burned_usd += round_excess_gas
        total_winner_private_cost_usd += round_c_win
        total_realized_winner_pnl_usd += round_realized_pnl

        log.append(
            {
                "round": r,
                "spot_price": new_spot,
                "eligible_count": n_eligible,
                "won_count": n_won,
                "skipped_count": n_skipped,
                "repaid_usd": round_repaid,
                "sold_eth": delta_eth,
                "sold_usd_spot": sold_usd_spot,
                "usdc_out": usdc_out,
                "avg_exec_price": avg_exec_price,
                "base_gas_usd": round_base_gas,
                "winner_priority_bids_usd": round_g_win,
                "loser_gas_usd": round_loser_gas,
                "pga_excess_gas_usd": round_excess_gas,
                "realized_winner_pnl_usd": round_realized_pnl,
                "price_impact_pct": swap["price_impact_pct"],
            }
        )

    final_price = pool.spot_price
    term = evaluate_terminal_debt_states(C, D, final_price, lt, part_mask)

    price_drop_frac = 1.0 - (final_price / float(p0))
    amplification = price_drop_frac / abs(float(shock)) if abs(shock) > 1e-12 else 1.0

    summary: dict[str, float | int | str] = {
        "pga_mode": pga_mode,
        "rounds": completed_rounds,
        "initial_price": float(p0),
        "shocked_price": shocked_price,
        "final_price": final_price,
        "price_drop_pct": 100.0 * price_drop_frac,
        "amplification": amplification,
        "initial_total_debt_musd": initial_total_debt / 1e6,
        "initial_total_coll_musd": initial_total_coll_usd / 1e6,
        "total_liquidations": total_liquidations,
        "total_repaid_musd": total_repaid_usd / 1e6,
        "total_sold_eth": total_sold_eth,
        "total_sold_musd": total_sold_usd_spot / 1e6,
        "total_usdc_received_musd": total_usdc_received / 1e6,
        "skipped_positions_final": final_round_skipped,
        "partially_liquidated_count": term["partially_liquidated_count"],
        "unliquidated_count": term["unliquidated_count"],
        "unliquidated_debt_musd": term["unliquidated_debt_usd"] / 1e6,
        "zero_collateral_deficit_count": term["zero_collateral_deficit_count"],
        "realized_zero_collateral_deficit_musd": term["realized_zero_collateral_deficit_usd"] / 1e6,
        "residual_unbacked_debt_musd": term["residual_unbacked_debt_usd"] / 1e6,
        "base_execution_gas_usd": total_base_gas_usd,
        "winner_priority_bids_usd": total_winner_priority_bids_usd,
        "loser_pga_or_revert_gas_usd": total_loser_pga_or_revert_gas_usd,
        "total_pga_excess_gas_burned_usd": total_pga_excess_gas_burned_usd,
        "total_winner_private_cost_usd": total_winner_private_cost_usd,
        "total_realized_winner_pnl_usd": total_realized_winner_pnl_usd,
        "avg_realized_winner_pnl_per_liq_usd": (
            total_realized_winner_pnl_usd / total_liquidations if total_liquidations > 0 else 0.0
        ),
    }

    return summary, pd.DataFrame(log)


if __name__ == "__main__":
    from src.lending_pool import generate_positions

    pos = generate_positions(seed=42)
    summ, df_log = run_cascade_simulation(
        pos,
        shock=-0.12,
        depth_L=60e6,
        bonus=0.05,
        close_factor=0.50,
        n_bots=5,
        pga_mode="realistic",
        seed=42,
    )
    print("=== Single Cascade Run Summary (depth_L=$60M, y=$120M, shock=-12%) ===")
    for k, v in summ.items():
        if isinstance(v, float):
            print(f"  {k:40s}: {v:,.4f}")
        else:
            print(f"  {k:40s}: {v}")
    print("\nRound Log:")
    print(df_log[["round", "spot_price", "eligible_count", "won_count", "skipped_count", "sold_eth", "pga_excess_gas_usd", "realized_winner_pnl_usd"]].round(2).to_string(index=False))
