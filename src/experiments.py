"""Bộ thí nghiệm Monte Carlo (K1–K6) kiểm định trung lập các giả thuyết H1, H2, H3.

Mỗi kịch bản chạy lặp qua `MONTE_CARLO_SEEDS` (20 seeds) và xuất cả trung bình (mean)
lẫn độ lệch chuẩn (std). Mô hình All-Pay lý thuyết (2A) và PGA thực tế (2B) được
đánh giá và xuất bảng riêng biệt.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

from src.cascade_simulator import run_cascade_simulation
from src.config import (
    BONUS,
    CLOSE_FACTOR_NORMAL,
    DEFAULT_BASE_GAS_USD,
    DEFAULT_CONGESTION_ALPHA,
    DEFAULT_M,
    LT,
    MONTE_CARLO_SEEDS,
    P0,
    TABLES_DIR,
    depth_L_to_usdc_reserve,
    usdc_reserve_to_tvl,
)
from src.lending_pool import generate_positions
from src.pga_game import compare_pga_models_across_n

NUMERIC_SUMMARY_KEYS = [
    "rounds",
    "final_price",
    "price_drop_pct",
    "amplification",
    "total_liquidations",
    "total_repaid_musd",
    "total_sold_eth",
    "total_sold_musd",
    "skipped_positions_final",
    "partially_liquidated_count",
    "unliquidated_count",
    "unliquidated_debt_musd",
    "zero_collateral_deficit_count",
    "realized_zero_collateral_deficit_musd",
    "residual_unbacked_debt_musd",
    "base_execution_gas_usd",
    "winner_priority_bids_usd",
    "loser_pga_or_revert_gas_usd",
    "total_pga_excess_gas_burned_usd",
    "total_realized_winner_pnl_usd",
    "avg_realized_winner_pnl_per_liq_usd",
]


def _build_position_cache(seeds: Iterable[int]) -> dict[int, dict[str, np.ndarray]]:
    return {s: generate_positions(n_positions=DEFAULT_M, p0=P0, lt=LT, seed=s) for s in seeds}


def _aggregate_runs(runs: list[dict]) -> dict[str, float]:
    out: dict[str, float] = {}
    for key in NUMERIC_SUMMARY_KEYS:
        vals = [float(r[key]) for r in runs]
        out[f"{key}_mean"] = float(np.mean(vals))
        out[f"{key}_std"] = float(np.std(vals))
    return out


def run_k1_liquidity_sensitivity(
    pos_cache: dict[int, dict[str, np.ndarray]],
    shock: float = -0.10,
    depth_values: tuple[float, ...] = (
        20e6, 30e6, 40e6, 50e6, 60e6, 75e6, 100e6, 150e6, 200e6, 500e6
    ),
) -> tuple[pd.DataFrame, dict[float, pd.DataFrame]]:
    """K1 (H1): Kiểm tra độ sâu thanh khoản L / dự trữ USDC y có tạo ngưỡng khuếch đại Cascade hay không."""
    rows = []
    for depth_L in depth_values:
        usdc_res = depth_L_to_usdc_reserve(depth_L)
        tvl = usdc_reserve_to_tvl(usdc_res)
        runs = []
        for s, pos in pos_cache.items():
            summ, _ = run_cascade_simulation(
                pos,
                shock=shock,
                usdc_reserve=usdc_res,
                bonus=BONUS,
                close_factor=CLOSE_FACTOR_NORMAL,
                n_bots=5,
                base_gas_usd=DEFAULT_BASE_GAS_USD,
                congestion_alpha=DEFAULT_CONGESTION_ALPHA,
                pga_mode="realistic",
                seed=s,
            )
            runs.append(summ)
        row = {
            "depth_L_musd": depth_L / 1e6,
            "usdc_reserve_musd": usdc_res / 1e6,
            "tvl_musd": tvl / 1e6,
            "shock_pct": shock * 100.0,
        }
        row.update(_aggregate_runs(runs))
        rows.append(row)

    # Single-seed round-by-round price trajectories for Figure 1
    first_seed = next(iter(pos_cache))
    path_depths = [30e6, 50e6, 100e6, 500e6]
    price_paths: dict[float, pd.DataFrame] = {}
    for d_L in path_depths:
        _, df_log = run_cascade_simulation(
            pos_cache[first_seed],
            shock=shock,
            depth_L=d_L,
            bonus=BONUS,
            close_factor=CLOSE_FACTOR_NORMAL,
            n_bots=5,
            base_gas_usd=DEFAULT_BASE_GAS_USD,
            congestion_alpha=DEFAULT_CONGESTION_ALPHA,
            pga_mode="realistic",
            seed=first_seed,
        )
        price_paths[d_L / 1e6] = df_log

    return pd.DataFrame(rows), price_paths


def run_k2_bonus_sensitivity(
    pos_cache: dict[int, dict[str, np.ndarray]],
    shock: float = -0.12,
    depth_L: float = 60e6,
    base_gas_usd: float = 80.0,
    bonus_values: tuple[float, ...] = (0.005, 0.01, 0.02, 0.03, 0.05, 0.08, 0.10, 0.15),
) -> pd.DataFrame:
    """K2 (H2): Kiểm tra quan hệ phi tuyến / không đơn điệu của Bonus beta lên nợ tồn và nợ thiếu hụt khi có nghẽn gas."""
    rows = []
    for beta in bonus_values:
        runs = []
        for s, pos in pos_cache.items():
            summ, _ = run_cascade_simulation(
                pos,
                shock=shock,
                depth_L=depth_L,
                bonus=beta,
                close_factor=CLOSE_FACTOR_NORMAL,
                n_bots=5,
                base_gas_usd=base_gas_usd,
                congestion_alpha=DEFAULT_CONGESTION_ALPHA,
                pga_mode="realistic",
                seed=s,
            )
            runs.append(summ)
        row = {
            "bonus_pct": beta * 100.0,
            "depth_L_musd": depth_L / 1e6,
            "usdc_reserve_musd": depth_L_to_usdc_reserve(depth_L) / 1e6,
            "base_gas_usd": base_gas_usd,
            "shock_pct": shock * 100.0,
        }
        row.update(_aggregate_runs(runs))
        rows.append(row)

    return pd.DataFrame(rows)


def run_k3_close_factor(
    pos_cache: dict[int, dict[str, np.ndarray]],
    shock: float = -0.12,
    depth_L: float = 50e6,
) -> pd.DataFrame:
    """K3: So sánh các chính sách Close Factor (25%, 50%, 100%, Aave V3 Dual 50%/100%)."""
    configs = [
        ("CF 25%", 0.25, False),
        ("CF 50% (Baseline)", 0.50, False),
        ("CF 100% (Full)", 1.00, False),
        ("Aave V3 Dual (50%/100%)", 0.50, True),
    ]
    rows = []
    for label, cf, dual in configs:
        runs = []
        for s, pos in pos_cache.items():
            summ, _ = run_cascade_simulation(
                pos,
                shock=shock,
                depth_L=depth_L,
                bonus=BONUS,
                close_factor=cf,
                use_v3_dual_close=dual,
                n_bots=5,
                base_gas_usd=DEFAULT_BASE_GAS_USD,
                congestion_alpha=DEFAULT_CONGESTION_ALPHA,
                pga_mode="realistic",
                seed=s,
            )
            runs.append(summ)
        row = {
            "policy": label,
            "close_factor": cf,
            "use_v3_dual_close": dual,
            "depth_L_musd": depth_L / 1e6,
        }
        row.update(_aggregate_runs(runs))
        rows.append(row)
    return pd.DataFrame(rows)


def run_k4_pga_competition(
    pos_cache: dict[int, dict[str, np.ndarray]],
    shock: float = -0.12,
    depth_L: float = 60e6,
    n_values: tuple[int, ...] = (1, 2, 3, 4, 5, 7, 10),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """K4 (H3): Kiểm tra tác động số lượng bot N lên gas đốt & lợi nhuận, tách bạch Model 2A và Model 2B."""
    df_standalone = compare_pga_models_across_n(V=300.0, n_values=n_values, n_trials=600, seed=42)

    rows = []
    for mode in ("all_pay", "realistic"):
        for n in n_values:
            runs = []
            for s, pos in pos_cache.items():
                summ, _ = run_cascade_simulation(
                    pos,
                    shock=shock,
                    depth_L=depth_L,
                    bonus=BONUS,
                    close_factor=CLOSE_FACTOR_NORMAL,
                    n_bots=n,
                    base_gas_usd=DEFAULT_BASE_GAS_USD,
                    congestion_alpha=DEFAULT_CONGESTION_ALPHA,
                    pga_mode=mode,
                    seed=s,
                )
                runs.append(summ)
            row = {
                "pga_mode": mode,
                "n_bots": n,
                "depth_L_musd": depth_L / 1e6,
            }
            row.update(_aggregate_runs(runs))
            rows.append(row)

    return df_standalone, pd.DataFrame(rows)


def run_k5_design_comparison(
    pos_cache: dict[int, dict[str, np.ndarray]],
    shock: float = -0.15,
    depth_L: float = 50e6,
) -> pd.DataFrame:
    """K5: So sánh Baseline (Fixed 5% + PGA) với 3 giải pháp thiết kế giảm rủi ro."""
    designs = [
        ("Baseline (Fixed 5% + CF 50% + PGA)", 0.05, 0.50, False, "realistic"),
        ("Reduced Close Factor (CF 25%)", 0.05, 0.25, False, "realistic"),
        ("Dynamic Bonus (3% -> 8%)", 0.03, 0.50, True, "realistic"),
        ("Reverse Dutch Auction", 0.05, 0.50, False, "dutch_auction"),
    ]
    rows = []
    for label, beta, cf, dyn_b, mode in designs:
        runs = []
        for s, pos in pos_cache.items():
            summ, _ = run_cascade_simulation(
                pos,
                shock=shock,
                depth_L=depth_L,
                bonus=beta,
                close_factor=cf,
                dynamic_bonus=dyn_b,
                n_bots=5,
                base_gas_usd=DEFAULT_BASE_GAS_USD,
                congestion_alpha=DEFAULT_CONGESTION_ALPHA,
                pga_mode=mode,
                seed=s,
            )
            runs.append(summ)
        row = {
            "design": label,
            "depth_L_musd": depth_L / 1e6,
            "shock_pct": shock * 100.0,
        }
        row.update(_aggregate_runs(runs))
        rows.append(row)
    return pd.DataFrame(rows)


def run_k6_synthetic_stress_test(
    pos_cache: dict[int, dict[str, np.ndarray]],
) -> pd.DataFrame:
    """K6: Kịch bản Stress Test cực đoan giả định (cú sốc -40% + phí gas tăng 10 lần).

    Được định danh rõ là stress test giả định chứ KHÔNG phải tái hiện chính xác
    dữ liệu lịch sử của sự kiện Black Thursday (03/2020) hay Crash 05/2021.
    """
    cases = [
        ("Synthetic Stress (L=$50M, Baseline PGA)", 50e6, "realistic"),
        ("Synthetic Stress (L=$100M, Baseline PGA)", 100e6, "realistic"),
        ("Synthetic Stress (L=$50M, Dutch Auction)", 50e6, "dutch_auction"),
        ("Synthetic Stress (L=$100M, Dutch Auction)", 100e6, "dutch_auction"),
    ]
    rows = []
    for label, d_L, mode in cases:
        runs = []
        for s, pos in pos_cache.items():
            summ, _ = run_cascade_simulation(
                pos,
                shock=-0.40,
                depth_L=d_L,
                bonus=BONUS,
                close_factor=CLOSE_FACTOR_NORMAL,
                n_bots=5,
                base_gas_usd=250.0,  # 10x baseline gas spike
                congestion_alpha=1.0,
                pga_mode=mode,
                seed=s,
            )
            runs.append(summ)
        row = {
            "scenario": label,
            "depth_L_musd": d_L / 1e6,
            "usdc_reserve_musd": depth_L_to_usdc_reserve(d_L) / 1e6,
            "shock_pct": -40.0,
            "base_gas_usd": 250.0,
            "note": "Synthetic Extreme Stress Test (not historical replay)",
        }
        row.update(_aggregate_runs(runs))
        rows.append(row)
    return pd.DataFrame(rows)


def run_all_experiments(
    seeds: list[int] | None = None,
    output_dir: Path = TABLES_DIR,
) -> dict[str, object]:
    """Run all Monte Carlo experiments K1-K6 and save summary CSV tables."""
    used_seeds = MONTE_CARLO_SEEDS if seeds is None else seeds
    output_dir.mkdir(parents=True, exist_ok=True)
    pos_cache = _build_position_cache(used_seeds)

    df_k1, price_paths = run_k1_liquidity_sensitivity(pos_cache)
    df_k2 = run_k2_bonus_sensitivity(pos_cache)
    df_k3 = run_k3_close_factor(pos_cache)
    df_k4_standalone, df_k4_cascade = run_k4_pga_competition(pos_cache)
    df_k5 = run_k5_design_comparison(pos_cache)
    df_k6 = run_k6_synthetic_stress_test(pos_cache)

    df_k1.to_csv(output_dir / "k1_liquidity_sensitivity.csv", index=False)
    df_k2.to_csv(output_dir / "k2_bonus_sensitivity.csv", index=False)
    df_k3.to_csv(output_dir / "k3_close_factor.csv", index=False)
    df_k4_standalone.to_csv(output_dir / "k4_pga_standalone_models.csv", index=False)
    df_k4_cascade.to_csv(output_dir / "k4_pga_cascade_sweep.csv", index=False)
    df_k5.to_csv(output_dir / "k5_design_comparison.csv", index=False)
    df_k6.to_csv(output_dir / "k6_synthetic_stress_test.csv", index=False)

    return {
        "k1": df_k1,
        "price_paths": price_paths,
        "k2": df_k2,
        "k3": df_k3,
        "k4_standalone": df_k4_standalone,
        "k4_cascade": df_k4_cascade,
        "k5": df_k5,
        "k6": df_k6,
    }
