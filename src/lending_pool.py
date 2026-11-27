"""Mô hình bể cho vay Aave V3 (WETH/USDC): sinh vị thế, tính Health Factor,
chia phần thanh lý theo Close Factor, cập nhật đồng thời C/D và đánh giá 3 tầng nợ cuối kỳ.
"""

from __future__ import annotations

import numpy as np

from src.config import (
    BONUS,
    CLOSE_FACTOR_CRITICAL,
    CLOSE_FACTOR_NORMAL,
    DEFAULT_M,
    HF_CRITICAL_THRESHOLD,
    LT,
    P0,
)


def compute_health_factor(
    collateral: np.ndarray | float,
    debt: np.ndarray | float,
    price: float,
    lt: float = LT,
) -> np.ndarray | float:
    """Tính hệ số an toàn: HF = (C * P * theta) / D."""
    c_arr = np.asarray(collateral, dtype=float)
    d_arr = np.asarray(debt, dtype=float)
    hf = np.where(d_arr > 1e-9, (c_arr * float(price) * float(lt)) / np.maximum(d_arr, 1e-9), np.inf)
    if np.ndim(collateral) == 0 and np.ndim(debt) == 0:
        return float(hf)
    return hf


def compute_trigger_prices(
    collateral: np.ndarray | float,
    debt: np.ndarray | float,
    lt: float = LT,
) -> np.ndarray | float:
    """Tính giá kích hoạt thanh lý P_trigger = D / (C * theta) tại ngưỡng HF = 1."""
    c_arr = np.asarray(collateral, dtype=float)
    d_arr = np.asarray(debt, dtype=float)
    trig = np.where(
        (c_arr > 1e-12) & (d_arr > 1e-9),
        d_arr / np.maximum(c_arr * float(lt), 1e-12),
        0.0,
    )
    if np.ndim(collateral) == 0 and np.ndim(debt) == 0:
        return float(trig)
    return trig


def generate_positions(
    n_positions: int = DEFAULT_M,
    p0: float = P0,
    lt: float = LT,
    seed: int = 42,
) -> dict[str, np.ndarray]:
    """Sinh danh mục vị thế vay giả lập (thế chấp WETH, nợ USDC).

    Thế chấp theo phân phối LogNormal(mean=2.0, sigma=1.0) WETH, HF0 ban đầu theo
    1 + Gamma(shape=2.0, scale=0.15), sau đó suy ra dư nợ ban đầu từ HF0.
    """
    rng = np.random.default_rng(seed)
    collateral = rng.lognormal(mean=2.0, sigma=1.0, size=n_positions).astype(float)
    hf0 = 1.0 + rng.gamma(shape=2.0, scale=0.15, size=n_positions).astype(float)
    debt = (collateral * float(p0) * float(lt)) / hf0
    trigger_price = compute_trigger_prices(collateral, debt, lt)
    return {
        "collateral": collateral,
        "debt": debt,
        "hf0": hf0,
        "trigger_price": trigger_price,
    }


def compute_liquidation_proposal(
    collateral: np.ndarray,
    debt: np.ndarray,
    price: float,
    lt: float = LT,
    bonus: float = BONUS,
    close_factor: float = CLOSE_FACTOR_NORMAL,
    use_v3_dual_close: bool = False,
    hf_critical: float = HF_CRITICAL_THRESHOLD,
    close_factor_critical: float = CLOSE_FACTOR_CRITICAL,
) -> dict[str, np.ndarray]:
    """Xác định các vị thế đủ điều kiện (HF < 1) và tính nợ trả thay / WETH tịch thu dự kiến.

    Áp chặt giới hạn Close Factor (gồm cả chế độ Dual Close của Aave V3 nếu bật)
    và trần thế chấp để lượng WETH tịch thu không vượt quá C_i hiện có.
    KHÔNG làm thay đổi trực tiếp mảng collateral hoặc debt.
    """
    if price <= 0:
        raise ValueError("price must be positive.")
    if not (0.0 < close_factor <= 1.0):
        raise ValueError("close_factor must be in (0, 1].")
    if bonus < 0.0:
        raise ValueError("bonus must be non-negative.")

    c_arr = np.asarray(collateral, dtype=float)
    d_arr = np.asarray(debt, dtype=float)
    hf = compute_health_factor(c_arr, d_arr, price, lt)

    eligible_mask = (hf < 1.0) & (d_arr > 1e-6) & (c_arr > 1e-9)

    if use_v3_dual_close:
        phi = np.where(hf < hf_critical, float(close_factor_critical), float(close_factor))
    else:
        phi = np.full_like(d_arr, float(close_factor), dtype=float)

    desired_repay = np.where(eligible_mask, phi * d_arr, 0.0)
    desired_seized = desired_repay * (1.0 + float(bonus)) / float(price)

    # Chặn trần lượng tịch thu theo tài sản thế chấp C_i còn lại; quy đổi lại nợ trả tương ứng
    capped_mask = eligible_mask & (desired_seized > c_arr)
    seized_eth = np.where(capped_mask, c_arr, desired_seized)
    repay_usd = np.where(
        capped_mask,
        (c_arr * float(price)) / (1.0 + float(bonus)),
        desired_repay,
    )

    gross_bonus_usd = seized_eth * float(price) - repay_usd

    return {
        "hf": hf,
        "eligible_mask": eligible_mask,
        "effective_close_factor": np.where(eligible_mask, phi, 0.0),
        "repay_usd": repay_usd,
        "seized_eth": seized_eth,
        "gross_bonus_usd": gross_bonus_usd,
    }


def apply_liquidation_update(
    collateral: np.ndarray,
    debt: np.ndarray,
    partially_liquidated_mask: np.ndarray,
    won_mask: np.ndarray,
    repay_usd: np.ndarray,
    seized_eth: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cập nhật đồng thời thế chấp và dư nợ CHỈ cho các vị thế thắng đấu giá PGA.

    Đánh dấu cờ vị thế đã thanh lý để bước cuối phân biệt rõ vị thế chưa xử lý
    và vị thế đã bị thanh lý một phần.
    """
    c_new = collateral.copy()
    d_new = debt.copy()
    part_new = partially_liquidated_mask.copy()

    if np.any(won_mask):
        c_new[won_mask] = np.maximum(0.0, c_new[won_mask] - seized_eth[won_mask])
        d_new[won_mask] = np.maximum(0.0, d_new[won_mask] - repay_usd[won_mask])
        c_new[c_new < 1e-12] = 0.0
        d_new[d_new < 1e-9] = 0.0
        part_new[won_mask] = True

    return c_new, d_new, part_new


def evaluate_terminal_debt_states(
    collateral: np.ndarray,
    debt: np.ndarray,
    final_price: float,
    lt: float,
    partially_liquidated_mask: np.ndarray,
) -> dict[str, float | int]:
    """Đánh giá 3 tầng nợ cuối kỳ CHỈ sau khi mô phỏng đã kết thúc hoàn toàn.

    Phân tách rõ:
      - unliquidated_debt_usd: Dư nợ của các vị thế vẫn có HF < 1 khi vòng lặp dừng.
      - realized_zero_collateral_deficit_usd: Nợ còn sót trên vị thế đã cạn sạch thế chấp C_i = 0
        (tiệm cận định nghĩa nợ xấu kế toán của giao thức Aave).
      - residual_unbacked_debt_usd: sum_i max(0, D_i - C_i * P_final), tức nợ không bảo đảm
        ước tính theo giá thị trường cuối kỳ (mark-to-market Estimated Bad Debt).
    """
    final_hf = compute_health_factor(collateral, debt, final_price, lt)
    active_debt_mask = debt > 1e-6
    unliquidated_mask = (final_hf < 1.0) & active_debt_mask
    zero_coll_mask = (collateral <= 1e-9) & active_debt_mask

    residual_unbacked = np.maximum(0.0, debt - collateral * float(final_price))

    return {
        "unliquidated_count": int(unliquidated_mask.sum()),
        "unliquidated_debt_usd": float(debt[unliquidated_mask].sum()),
        "partially_liquidated_count": int(partially_liquidated_mask.sum()),
        "zero_collateral_deficit_count": int(zero_coll_mask.sum()),
        "realized_zero_collateral_deficit_usd": float(debt[zero_coll_mask].sum()),
        "residual_unbacked_debt_usd": float(residual_unbacked.sum()),
    }


if __name__ == "__main__":
    print("=== 1. Hand-worked PDF Example (10 ETH, 12,000 USDC, LT=0.825, P0=2000) ===")
    c_ex = np.array([10.0])
    d_ex = np.array([12000.0])
    part_ex = np.array([False])
    lt_ex = 0.825

    hf_init = compute_health_factor(c_ex, d_ex, price=2000.0, lt=lt_ex)[0]
    trig_p = compute_trigger_prices(c_ex, d_ex, lt=lt_ex)[0]
    print(f"Initial HF: {hf_init:.3f} | Trigger Price: {trig_p:.2f} USD")

    prop = compute_liquidation_proposal(
        c_ex, d_ex, price=1400.0, lt=lt_ex, bonus=0.05, close_factor=0.50
    )
    print(
        f"At P=1400 USD -> HF: {prop['hf'][0]:.4f} | Repay: {prop['repay_usd'][0]:.2f} USDC "
        f"| Seized: {prop['seized_eth'][0]:.3f} ETH | Gross Bonus: {prop['gross_bonus_usd'][0]:.2f} USD"
    )
    c_after, d_after, part_after = apply_liquidation_update(
        c_ex, d_ex, part_ex, prop["eligible_mask"], prop["repay_usd"], prop["seized_eth"]
    )
    hf_after = compute_health_factor(c_after, d_after, price=1400.0, lt=lt_ex)[0]
    print(f"Post-liquidation: C={c_after[0]:.2f} ETH, D={d_after[0]:.2f} USDC, HF={hf_after:.3f}")

    print("\n=== 2. Synthetic Portfolio Summary (M=2000, Aave V3 LT=0.83, seed=42) ===")
    pos = generate_positions(n_positions=DEFAULT_M, p0=P0, lt=LT, seed=42)
    print(f"Total Collateral: {pos['collateral'].sum():,.2f} WETH (${pos['collateral'].sum()*P0/1e6:,.2f}M)")
    print(f"Total Debt:       ${pos['debt'].sum()/1e6:,.2f}M USDC")
    print(f"HF0 range:        [{pos['hf0'].min():.3f}, {pos['hf0'].max():.3f}], median={np.median(pos['hf0']):.3f}")
