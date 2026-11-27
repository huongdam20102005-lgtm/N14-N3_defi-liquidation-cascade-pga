"""Mô hình hóa Lý thuyết Trò chơi cho Cạnh tranh Liquidator (SPE, All-Pay PGA, PGA Thực tế, Dutch Auction).

Tách bạch nghiêm ngặt các mô hình và kế toán phí Gas:
  1. `solve_sequential_two_bot_spe`: Đấu giá tuần tự 2 bot dạng mở rộng minh họa
     Cân bằng Hoàn hảo từng Trò chơi con (SPE) bằng Quy nạp ngược (Backward Induction).
  2. `simulate_theoretical_all_pay_pga` (Mô hình 2A): Đấu giá All-Pay đối xứng N bot.
     Tổng excess gas kỳ vọng bằng đúng V với mọi N >= 2 (nhảy bậc từ N=1 lên N>=2).
  3. `simulate_realistic_n_bot_pga` (Mô hình 2B): Đấu giá PGA cạnh tranh N bot có chi phí
     vận hành dị biệt và phí gas hủy ngang (revert gas) cho các bot thua.
  4. `simulate_dutch_auction`: Cơ chế đấu giá Hà Lan ngược (giải pháp thiết kế ở K5).

Các thành phần phí Gas được tách riêng và KHÔNG BAO GIỜ cộng trùng:
  - G_base (`base_execution_gas`): trừ 1 lần trong V_ex_ante và 1 lần trong PnL_ex_post.
  - g_win (`winner_priority_bid`): phí ưu tiên người thắng trả thêm trên G_base.
  - G_fail (`loser_revert_gas`): phí gas cháy oan do giao dịch lỗi của bot thua ở Mô hình 2B (bằng 0 ở 2A).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def solve_sequential_two_bot_spe(
    V: float,
    delta: float = 5.0,
) -> dict[str, object]:
    """Giải bài toán đấu giá gas tuần tự 2 bot bằng Quy nạp ngược (Backward Induction).

    Các quy tắc trò chơi dạng mở rộng (nêu tường minh để đảm bảo tính chặt chẽ SPE):
      1. Thứ tự đi & quan sát: Bot A đi trước chọn g_A thuộc {0} U [0, inf);
         Bot B quan sát hoàn toàn g_A rồi mới quyết định có tham gia và đặt g_B.
      2. Bước tăng tối thiểu (delta > 0): Để vượt mặt/thay thế Bot A trong Mempool,
         Bot B phải đặt ít nhất g_B >= g_A + delta (gắn với luật tăng phí tối thiểu khi replace tx).
      3. Quy tắc phá hòa: Khi Bot B hòa vốn (payoff = 0), Bot B chọn đứng ngoài.
         Nhờ vậy miền chặn [V - delta, inf) là tập đóng, tồn tại mức bid tối thiểu xác định.
      4. Cấu trúc payoff all-pay: Người thắng nhận V - g_i; người thua đã vào mất -g_i;
         người đứng ngoài nhận 0.
    """
    if V <= 0:
        return {
            "V": float(V),
            "delta": float(delta),
            "equilibrium_type": "No Entry (V <= 0)",
            "g_a_star": 0.0,
            "b_enters": False,
            "g_b_star": 0.0,
            "payoff_a": 0.0,
            "payoff_b": 0.0,
            "gas_burned": 0.0,
            "response_table": pd.DataFrame(),
        }

    if V <= delta:
        g_a_star = 0.0
        payoff_a = float(V)
        eq_type = "Uncontested Entry (0 < V <= delta)"
    else:
        g_a_star = float(V - delta)
        payoff_a = float(delta)
        eq_type = "Preemptive SPE (g_A* = V - delta, B stays out)"

    # Build illustrative strategy-response table matching the report hand-worked example
    candidate_bids = [None, min(10.0, max(0.0, V * 0.1)), min(40.0, max(0.0, V * 0.4)), max(0.0, V - delta - 1.0), g_a_star]
    seen = set()
    rows = []
    for g_a in candidate_bids:
        key = None if g_a is None else round(g_a, 4)
        if key in seen:
            continue
        seen.add(key)
        if g_a is None:
            b_bid = delta if V > delta else 0.0
            rows.append({
                "A_action": "Skip",
                "B_best_response": f"Enter, gas={b_bid:.1f}",
                "Payoff_A": 0.0,
                "Payoff_B": round(V - b_bid, 4),
            })
        elif V - (g_a + delta) > 1e-12:
            b_bid = g_a + delta
            rows.append({
                "A_action": f"Enter, gas={g_a:.1f}",
                "B_best_response": f"Enter, gas={b_bid:.1f}",
                "Payoff_A": round(-g_a, 4),
                "Payoff_B": round(V - b_bid, 4),
            })
        else:
            rows.append({
                "A_action": f"Enter, gas={g_a:.1f}",
                "B_best_response": "Skip (indifferent or loss)",
                "Payoff_A": round(V - g_a, 4),
                "Payoff_B": 0.0,
            })

    return {
        "V": float(V),
        "delta": float(delta),
        "equilibrium_type": eq_type,
        "g_a_star": g_a_star,
        "b_enters": False,
        "g_b_star": 0.0,
        "payoff_a": payoff_a,
        "payoff_b": 0.0,
        "gas_burned": g_a_star,
        "response_table": pd.DataFrame(rows),
    }


def simulate_theoretical_all_pay_pga(
    V_ex_ante: float,
    n_bots: int,
    rng: np.random.Generator,
) -> dict[str, float | bool | int]:
    """Mô hình 2A: Đấu giá PGA All-Pay đối xứng N bot tại cân bằng chiến lược hỗn hợp.

    Với N >= 2 bot giống hệt nhau, thông tin đầy đủ và cơ hội V > 0, mỗi bot rút mức bid
    theo hàm phân phối tích lũy cân bằng duy nhất:
        F(g) = (g / V)^(1 / (N - 1)) trên [0, V]  =>  g_k = V * U_k^(N - 1).
    Về mặt lý thuyết, E[sum_k g_k] = V và E[payoff_k] = 0 với MỌI N >= 2.
    """
    if V_ex_ante <= 0.0 or n_bots <= 0:
        return {
            "executed": False,
            "n_entrants": 0,
            "winner_priority_bid": 0.0,
            "loser_pga_gas_usd": 0.0,
            "loser_revert_gas_usd": 0.0,
            "total_pga_excess_gas_usd": 0.0,
            "winner_private_cost_usd": 0.0,
        }

    if n_bots == 1:
        return {
            "executed": True,
            "n_entrants": 1,
            "winner_priority_bid": 0.0,
            "loser_pga_gas_usd": 0.0,
            "loser_revert_gas_usd": 0.0,
            "total_pga_excess_gas_usd": 0.0,
            "winner_private_cost_usd": 0.0,
        }

    u = rng.uniform(0.0, 1.0, size=n_bots)
    bids = float(V_ex_ante) * (u ** (n_bots - 1))
    g_win = float(bids.max())
    total_bids = float(bids.sum())
    loser_pga = total_bids - g_win

    return {
        "executed": True,
        "n_entrants": int(n_bots),
        "winner_priority_bid": g_win,
        "loser_pga_gas_usd": loser_pga,
        "loser_revert_gas_usd": 0.0,  # Pure all-pay bids already represent total bid burn
        "total_pga_excess_gas_usd": total_bids,
        "winner_private_cost_usd": 0.0,
    }


def simulate_realistic_n_bot_pga(
    V_ex_ante: float,
    n_bots: int,
    rng: np.random.Generator,
    cost_low: float = 5.0,
    cost_high: float = 80.0,
    revert_gas_usd: float = 10.0,
) -> dict[str, float | bool | int]:
    """Mô hình 2B: Đấu giá PGA thực tế N bot có chi phí vận hành dị biệt và Revert Gas.

    Mỗi bot k có chi phí vận hành/độ trễ/hedging riêng c_k ~ U[cost_low, cost_high].
    Chỉ những bot có giá trị ròng v_k = V_ex_ante - c_k > 0 mới tham gia đấu giá.
    Nếu không có bot nào có v_k > 0, vị thế bị bỏ qua (`executed = False`).
    """
    if V_ex_ante <= 0.0 or n_bots <= 0:
        return {
            "executed": False,
            "n_entrants": 0,
            "winner_priority_bid": 0.0,
            "loser_pga_gas_usd": 0.0,
            "loser_revert_gas_usd": 0.0,
            "total_pga_excess_gas_usd": 0.0,
            "winner_private_cost_usd": 0.0,
        }

    costs = rng.uniform(cost_low, cost_high, size=n_bots)
    private_vals = float(V_ex_ante) - costs
    active_mask = private_vals > 0.0
    m = int(active_mask.sum())

    if m == 0:
        return {
            "executed": False,
            "n_entrants": 0,
            "winner_priority_bid": 0.0,
            "loser_pga_gas_usd": 0.0,
            "loser_revert_gas_usd": 0.0,
            "total_pga_excess_gas_usd": 0.0,
            "winner_private_cost_usd": 0.0,
        }

    win_idx = int(np.argmax(private_vals))
    v_win = float(private_vals[win_idx])
    c_win = float(costs[win_idx])

    if m == 1:
        g_win = 0.0
        g_fail = 0.0
    else:
        # Mức bid cạnh tranh giữa m đối thủ tham gia: (m - 1) / m * v_win
        g_win = v_win * ((m - 1) / float(m))
        g_fail = (m - 1) * float(revert_gas_usd)

    return {
        "executed": True,
        "n_entrants": m,
        "winner_priority_bid": g_win,
        "loser_pga_gas_usd": 0.0,
        "loser_revert_gas_usd": g_fail,
        "total_pga_excess_gas_usd": g_win + g_fail,
        "winner_private_cost_usd": c_win,
    }


def simulate_dutch_auction(
    repay_usd: float,
    collateral_eth: float,
    spot_price: float,
    quote_avg_price: float,
    base_gas_usd: float,
    n_bots: int,
    rng: np.random.Generator,
    max_bonus: float = 0.10,
    cost_low: float = 5.0,
    cost_high: float = 80.0,
    trigger_margin: float = 0.002,
) -> dict[str, float | bool | int]:
    """Cơ chế thanh lý Đấu giá Hà Lan ngược (Reverse Dutch Auction — giải pháp K5).

    Phần thưởng thanh lý tăng dần từ 0 lên `max_bonus`. Bot có chi phí thấp nhất sẽ
    chốt lệnh ngay khi phần thưởng vừa đủ bù phí gas nền, trượt giá AMM ước tính và
    chi phí riêng cộng thêm `trigger_margin`, qua đó triệt tiêu cuộc đua PGA và Revert Gas.
    """
    if repay_usd <= 1e-6 or collateral_eth <= 1e-9 or spot_price <= 0.0 or n_bots <= 0:
        return {
            "executed": False,
            "n_entrants": 0,
            "winning_bonus": 0.0,
            "effective_repay_usd": 0.0,
            "effective_seized_eth": 0.0,
            "winner_priority_bid": 0.0,
            "loser_pga_gas_usd": 0.0,
            "loser_revert_gas_usd": 0.0,
            "total_pga_excess_gas_usd": 0.0,
            "winner_private_cost_usd": 0.0,
        }

    costs = rng.uniform(cost_low, cost_high, size=n_bots)
    c_min = float(costs.min())
    price_ratio = max(quote_avg_price / spot_price, 1e-9)

    required_bonus = ((repay_usd + base_gas_usd + c_min) / (repay_usd * price_ratio)) - 1.0
    winning_bonus = max(0.0, required_bonus + trigger_margin)

    if winning_bonus > max_bonus:
        return {
            "executed": False,
            "n_entrants": 0,
            "winning_bonus": 0.0,
            "effective_repay_usd": 0.0,
            "effective_seized_eth": 0.0,
            "winner_priority_bid": 0.0,
            "loser_pga_gas_usd": 0.0,
            "loser_revert_gas_usd": 0.0,
            "total_pga_excess_gas_usd": 0.0,
            "winner_private_cost_usd": 0.0,
        }

    desired_seized = repay_usd * (1.0 + winning_bonus) / spot_price
    if desired_seized > collateral_eth:
        effective_seized = float(collateral_eth)
        effective_repay = (effective_seized * spot_price) / (1.0 + winning_bonus)
    else:
        effective_seized = float(desired_seized)
        effective_repay = float(repay_usd)

    est_pnl = effective_seized * quote_avg_price - effective_repay - base_gas_usd - c_min
    if est_pnl <= 0.0:
        return {
            "executed": False,
            "n_entrants": 0,
            "winning_bonus": 0.0,
            "effective_repay_usd": 0.0,
            "effective_seized_eth": 0.0,
            "winner_priority_bid": 0.0,
            "loser_pga_gas_usd": 0.0,
            "loser_revert_gas_usd": 0.0,
            "total_pga_excess_gas_usd": 0.0,
            "winner_private_cost_usd": 0.0,
        }

    return {
        "executed": True,
        "n_entrants": 1,
        "winning_bonus": float(winning_bonus),
        "effective_repay_usd": float(effective_repay),
        "effective_seized_eth": float(effective_seized),
        "winner_priority_bid": 0.0,
        "loser_pga_gas_usd": 0.0,
        "loser_revert_gas_usd": 0.0,
        "total_pga_excess_gas_usd": 0.0,
        "winner_private_cost_usd": c_min,
    }


def compare_pga_models_across_n(
    V: float = 300.0,
    n_values: tuple[int, ...] = (1, 2, 3, 4, 5, 7, 10),
    n_trials: int = 500,
    seed: int = 42,
    cost_low: float = 5.0,
    cost_high: float = 80.0,
    revert_gas_usd: float = 10.0,
) -> pd.DataFrame:
    """So sánh tách bạch Mô hình 2A (All-Pay lý thuyết) vs Mô hình 2B (PGA thực tế)
    theo số bot N = 1..10 mà không gộp chung kết luận giữa lý thuyết và thực tế.
    """
    rng = np.random.default_rng(seed)
    rows = []

    for n in n_values:
        # Model 2A: Symmetric All-Pay
        allpay_gas = []
        allpay_win_surplus = []
        allpay_per_bot_net = []
        for _ in range(n_trials):
            res_a = simulate_theoretical_all_pay_pga(V, n, rng)
            allpay_gas.append(res_a["total_pga_excess_gas_usd"])
            allpay_win_surplus.append(V - res_a["winner_priority_bid"])
            allpay_per_bot_net.append((V - res_a["total_pga_excess_gas_usd"]) / float(n))

        # Model 2B: Realistic Heterogeneous-Cost PGA
        real_gas = []
        real_win_bid = []
        real_revert = []
        real_win_profit = []
        for _ in range(n_trials):
            res_b = simulate_realistic_n_bot_pga(
                V, n, rng, cost_low=cost_low, cost_high=cost_high, revert_gas_usd=revert_gas_usd
            )
            real_gas.append(res_b["total_pga_excess_gas_usd"])
            real_win_bid.append(res_b["winner_priority_bid"])
            real_revert.append(res_b["loser_revert_gas_usd"])
            if res_b["executed"]:
                net = V - res_b["winner_private_cost_usd"] - res_b["winner_priority_bid"]
            else:
                net = 0.0
            real_win_profit.append(net)

        rows.append({
            "n_bots": n,
            "allpay_mean_total_gas_usd": float(np.mean(allpay_gas)),
            "allpay_std_total_gas_usd": float(np.std(allpay_gas)),
            "allpay_mean_winner_surplus_usd": float(np.mean(allpay_win_surplus)),
            "allpay_empirical_per_bot_profit_usd": float(np.mean(allpay_per_bot_net)),
            "allpay_theoretical_per_bot_profit_usd": 0.0 if n >= 2 else float(V),
            "realistic_mean_total_excess_gas_usd": float(np.mean(real_gas)),
            "realistic_std_total_excess_gas_usd": float(np.std(real_gas)),
            "realistic_mean_winner_bid_usd": float(np.mean(real_win_bid)),
            "realistic_mean_loser_revert_gas_usd": float(np.mean(real_revert)),
            "realistic_mean_winner_net_profit_usd": float(np.mean(real_win_profit)),
        })

    return pd.DataFrame(rows)


if __name__ == "__main__":
    print("=== 1. Sequential Two-Bot SPE Example (V=100, delta=5) ===")
    spe = solve_sequential_two_bot_spe(V=100.0, delta=5.0)
    print(f"Equilibrium: {spe['equilibrium_type']}")
    print(f"g_A* = {spe['g_a_star']:.1f}, Payoffs = ({spe['payoff_a']:.1f}, {spe['payoff_b']:.1f})")
    print(spe["response_table"].to_string(index=False))

    print("\n=== 2. Model 2A (Theoretical All-Pay) vs Model 2B (Realistic PGA), V=300 USD ===")
    df_cmp = compare_pga_models_across_n(V=300.0, n_trials=600, seed=42)
    print(df_cmp.round(2).to_string(index=False))
