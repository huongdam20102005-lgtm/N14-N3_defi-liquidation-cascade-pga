"""Điểm chạy chính: thực thi toàn bộ kịch bản Monte Carlo K1–K6 và xuất bảng CSV + biểu đồ PNG."""

from __future__ import annotations

import time

from src.config import AAVE_PARAM_SOURCE, FIGURES_DIR, MONTE_CARLO_SEEDS, TABLES_DIR
from src.experiments import run_all_experiments
from src.visualize import generate_all_figures


def main() -> None:
    t0 = time.perf_counter()
    print(f"Starting simulation suite ({len(MONTE_CARLO_SEEDS)} Monte Carlo seeds)...")
    print(f"Parameters source: {AAVE_PARAM_SOURCE}\n")

    results = run_all_experiments(seeds=MONTE_CARLO_SEEDS, output_dir=TABLES_DIR)
    figure_paths = generate_all_figures(results, out_dir=FIGURES_DIR)

    elapsed = time.perf_counter() - t0
    print("=== K1: Liquidity Depth Sensitivity (shock=-10%) ===")
    print(
        results["k1"][
            [
                "depth_L_musd",
                "usdc_reserve_musd",
                "rounds_mean",
                "price_drop_pct_mean",
                "amplification_mean",
                "unliquidated_debt_musd_mean",
                "residual_unbacked_debt_musd_mean",
            ]
        ]
        .round(3)
        .to_string(index=False)
    )

    print("\n=== K2: Liquidation Bonus Sensitivity (shock=-12%, L=$60M, base_gas=$80) ===")
    print(
        results["k2"][
            [
                "bonus_pct",
                "total_liquidations_mean",
                "price_drop_pct_mean",
                "unliquidated_debt_musd_mean",
                "residual_unbacked_debt_musd_mean",
            ]
        ]
        .round(3)
        .to_string(index=False)
    )

    print("\n=== K5: Design Mitigations Comparison (shock=-15%, L=$50M) ===")
    print(
        results["k5"][
            [
                "design",
                "price_drop_pct_mean",
                "unliquidated_debt_musd_mean",
                "residual_unbacked_debt_musd_mean",
                "total_pga_excess_gas_burned_usd_mean",
            ]
        ]
        .round(3)
        .to_string(index=False)
    )

    print("\n=== K6: Synthetic Extreme Stress Test (shock=-40%, base_gas=$250) ===")
    print(
        results["k6"][
            [
                "scenario",
                "price_drop_pct_mean",
                "unliquidated_debt_musd_mean",
                "realized_zero_collateral_deficit_musd_mean",
                "residual_unbacked_debt_musd_mean",
            ]
        ]
        .round(3)
        .to_string(index=False)
    )

    print(f"\nCompleted in {elapsed:.2f}s.")
    print(f"CSV tables saved to: {TABLES_DIR}")
    print(f"PNG figures saved ({len(figure_paths)} files) to: {FIGURES_DIR}")


if __name__ == "__main__":
    main()
