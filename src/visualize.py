"""Module vẽ biểu đồ Matplotlib xuất 6 hình ảnh chất lượng cao (300 DPI) dạng PNG."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "mpl_cache"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import FIGURES_DIR

plt.rcParams.update({
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.grid": True,
    "grid.alpha": 0.25,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


def plot_fig1_price_paths(price_paths: dict[float, pd.DataFrame], out_dir: Path) -> Path:
    """Figure 1: Spot WETH price trajectory across cascade rounds for varying L."""
    fig, ax = plt.subplots(figsize=(8.5, 5.0), dpi=300)
    colors = {30.0: "#d62728", 50.0: "#ff7f0e", 100.0: "#1f77b4", 500.0: "#2ca02c"}

    for d_L, df_log in price_paths.items():
        y_res = 2.0 * d_L
        ax.plot(
            df_log["round"],
            df_log["spot_price"],
            marker="o",
            markersize=4,
            linewidth=2.0,
            color=colors.get(d_L, None),
            label=f"L = {d_L:.0f}M USD (USDC reserve y = {y_res:.0f}M USD)",
        )

    ax.axhline(2000.0, color="gray", linestyle="--", linewidth=1.0, alpha=0.7, label="Giá ban đầu P0 = 2,000 USD")
    ax.set_title("Quỹ đạo giá WETH qua các vòng Liquidation Cascade (Cú sốc -10%, seed=42)")
    ax.set_xlabel("Vòng thanh lý (Round / Subgame)")
    ax.set_ylabel("Giá giao ngay WETH trên Uniswap (USD)")
    ax.legend(loc="center right", bbox_to_anchor=(0.98, 0.50), fontsize=8.5)
    fig.tight_layout()

    path = out_dir / "fig1_cascade_price_paths.png"
    fig.savefig(path, dpi=300)
    plt.close(fig)
    return path


def plot_fig2_h1_liquidity(df_k1: pd.DataFrame, out_dir: Path) -> Path:
    """Figure 2 (K1 - H1): Cascade amplification and terminal debt vs liquidity depth L."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.8), dpi=300)

    x = df_k1["depth_L_musd"]
    amp_m, amp_s = df_k1["amplification_mean"], df_k1["amplification_std"]
    ax1.plot(x, amp_m, marker="o", color="#1f77b4", linewidth=2.2, label="Hệ số khuếch đại (Mean)")
    ax1.fill_between(x, np.maximum(1.0, amp_m - amp_s), amp_m + amp_s, color="#1f77b4", alpha=0.18, label="±1 Std (20 seeds)")
    ax1.axhline(1.0, color="gray", linestyle="--", linewidth=1.0, label="Không khuếch đại (= 1.0)")
    ax1.set_xscale("log")
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{int(v)}" for v in x], rotation=35)
    ax1.set_title("K1 (H1): Hệ số khuếch đại theo độ sâu L (L = y/2)")
    ax1.set_xlabel("Độ sâu tuyến tính L (Triệu USD, thang log)")
    ax1.set_ylabel("Hệ số khuếch đại (Price Drop / Initial Shock)")
    ax1.legend(fontsize=8.5)

    unliq_m = df_k1["unliquidated_debt_musd_mean"]
    unb_m = df_k1["residual_unbacked_debt_musd_mean"]
    ax2.plot(x, unliq_m, marker="s", color="#ff7f0e", linewidth=2.0, label="Unliquidated Debt (HF < 1 còn tồn)")
    ax2.plot(x, unb_m, marker="^", color="#d62728", linewidth=2.0, label="Residual Unbacked Debt (Est. Bad Debt)")
    ax2.set_xscale("log")
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"{int(v)}" for v in x], rotation=35)
    ax2.set_title("K1 (H1): Dư nợ chưa thanh lý & Nợ không bảo đảm cuối kỳ")
    ax2.set_xlabel("Độ sâu tuyến tính L (Triệu USD, thang log)")
    ax2.set_ylabel("Giá trị nợ cuối kỳ (Triệu USD)")
    ax2.legend(fontsize=8.5)

    fig.tight_layout()
    path = out_dir / "fig2_h1_liquidity_sensitivity.png"
    fig.savefig(path, dpi=300)
    plt.close(fig)
    return path


def plot_fig3_h2_bonus(df_k2: pd.DataFrame, out_dir: Path) -> Path:
    """Figure 3 (K2 - H2): Liquidation Bonus vs Unliquidated Debt, Price Drop, and Residual Unbacked Debt."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.8), dpi=300)

    b = df_k2["bonus_pct"]
    ax1.errorbar(
        b,
        df_k2["unliquidated_debt_musd_mean"],
        yerr=df_k2["unliquidated_debt_musd_std"],
        marker="o",
        capsize=3,
        color="#ff7f0e",
        linewidth=2.0,
        label="Unliquidated Debt ($M)",
    )
    ax1.set_title("K2 (H2): Tác động của Bonus lên Nợ chưa thanh lý & Mức sụt giá")
    ax1.set_xlabel("Liquidation Bonus β (%)")
    ax1.set_ylabel("Unliquidated Debt (Triệu USD)", color="#ff7f0e")
    ax1_r = ax1.twinx()
    l1_r = ax1_r.plot(b, df_k2["price_drop_pct_mean"], marker="d", linestyle="--", color="#1f77b4", label="Mức sụt giá (%)")
    ax1_r.set_ylabel("Mức giảm giá cộng dồn (%)", color="#1f77b4")
    ax1_r.grid(False)
    h1, lbl1 = ax1.get_legend_handles_labels()
    h1_r, lbl1_r = ax1_r.get_legend_handles_labels()
    ax1.legend(h1 + h1_r, lbl1 + lbl1_r, loc="upper left", fontsize=8)

    ax2.errorbar(
        b,
        df_k2["residual_unbacked_debt_musd_mean"],
        yerr=df_k2["residual_unbacked_debt_musd_std"],
        marker="^",
        capsize=3,
        color="#d62728",
        linewidth=2.0,
        label="Residual Unbacked Debt ($M)",
    )
    ax2.set_title("K2 (H2): Số vụ thanh lý & Residual Unbacked Debt theo Bonus")
    ax2.set_xlabel("Liquidation Bonus β (%)")
    ax2.set_ylabel("Residual Unbacked Debt (Triệu USD)", color="#d62728")
    ax2_r = ax2.twinx()
    ax2_r.plot(b, df_k2["total_liquidations_mean"], marker="s", linestyle="--", color="#2ca02c", label="Số vụ thanh lý")
    ax2_r.set_ylabel("Tổng số vị thế được thanh lý", color="#2ca02c")
    ax2_r.grid(False)
    h2, lbl2 = ax2.get_legend_handles_labels()
    h2_r, lbl2_r = ax2_r.get_legend_handles_labels()
    ax2.legend(h2 + h2_r, lbl2 + lbl2_r, loc="upper left", fontsize=8)

    fig.tight_layout()
    path = out_dir / "fig3_h2_bonus_sensitivity.png"
    fig.savefig(path, dpi=300)
    plt.close(fig)
    return path


def plot_fig4_k3_close_factor(df_k3: pd.DataFrame, out_dir: Path) -> Path:
    """Figure 4 (K3): Comparison of Close Factor policies."""
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4), dpi=300)
    labels = df_k3["policy"].tolist()
    x = np.arange(len(labels))
    colors = ["#2ca02c", "#1f77b4", "#d62728", "#9467bd"]

    metrics = [
        ("price_drop_pct_mean", "price_drop_pct_std", "Mức giảm giá cộng dồn (%)", "Sụt giá WETH (%)"),
        ("unliquidated_debt_musd_mean", "unliquidated_debt_musd_std", "Unliquidated Debt ($M)", "Triệu USD"),
        ("residual_unbacked_debt_musd_mean", "residual_unbacked_debt_musd_std", "Residual Unbacked Debt ($M)", "Triệu USD"),
    ]

    for ax, (m_col, s_col, title, ylabel) in zip(axes, metrics):
        ax.bar(x, df_k3[m_col], yerr=df_k3[s_col], capsize=4, color=colors, alpha=0.88)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=22, ha="right", fontsize=8.5)
        ax.set_title(title)
        ax.set_ylabel(ylabel)

    fig.suptitle("K3: So sánh tác động các cơ chế Close Factor (Cú sốc -12%, L = $50M)", fontweight="bold")
    fig.tight_layout()
    path = out_dir / "fig4_k3_close_factor.png"
    fig.savefig(path, dpi=300)
    plt.close(fig)
    return path


def plot_fig5_h3_pga_comparison(
    df_standalone: pd.DataFrame,
    df_cascade: pd.DataFrame,
    out_dir: Path,
) -> Path:
    """Figure 5 (K4 - H3): Strictly separate Model 2A (Theoretical All-Pay) vs Model 2B (Realistic PGA)."""
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(12.5, 8.6), dpi=300)

    # Top-left: Standalone Model 2A (Theoretical All-Pay, V=300)
    n = df_standalone["n_bots"]
    ax1.errorbar(
        n,
        df_standalone["allpay_mean_total_gas_usd"],
        yerr=df_standalone["allpay_std_total_gas_usd"],
        marker="o",
        capsize=3,
        color="#9467bd",
        linewidth=2.0,
        label="Tổng Gas Bid (Mô phỏng 600 lần)",
    )
    ax1.axhline(300.0, color="gray", linestyle="--", linewidth=1.2, label="Giá trị lý thuyết E[Σg] = V = $300 (N ≥ 2)")
    ax1.plot(n, df_standalone["allpay_empirical_per_bot_profit_usd"], marker="^", color="#d62728", linestyle=":", label="Lợi nhuận TB mỗi bot")
    ax1.set_title("Mô hình 2A (Lý thuyết All-Pay): Tổng bid = V với mọi N ≥ 2")
    ax1.set_xlabel("Số lượng bot N")
    ax1.set_ylabel("USD")
    ax1.legend(fontsize=8)

    # Top-right: Standalone Model 2B (Realistic Heterogeneous PGA, V=300)
    ax2.plot(n, df_standalone["realistic_mean_total_excess_gas_usd"], marker="o", color="#1f77b4", linewidth=2.2, label="Tổng Excess Gas (Bid + Revert)")
    ax2.plot(n, df_standalone["realistic_mean_winner_bid_usd"], marker="s", linestyle="--", color="#2ca02c", label="Priority Bid người thắng (g_win)")
    ax2.plot(n, df_standalone["realistic_mean_loser_revert_gas_usd"], marker="x", linestyle="--", color="#ff7f0e", label="Revert Gas bot thua (G_fail)")
    ax2.plot(n, df_standalone["realistic_mean_winner_net_profit_usd"], marker="^", color="#d62728", label="Lợi nhuận ròng người thắng")
    ax2.set_title("Mô hình 2B (PGA thực tế chi phí dị biệt): Xu hướng theo N")
    ax2.set_xlabel("Số lượng bot N")
    ax2.set_ylabel("USD")
    ax2.legend(fontsize=8)

    # Bottom-left: Full Cascade Gas Burned (2A vs 2B plotted separately)
    df_2a = df_cascade[df_cascade["pga_mode"] == "all_pay"]
    df_2b = df_cascade[df_cascade["pga_mode"] == "realistic"]
    ax3.errorbar(
        df_2a["n_bots"],
        df_2a["total_pga_excess_gas_burned_usd_mean"] / 1e3,
        yerr=df_2a["total_pga_excess_gas_burned_usd_std"] / 1e3,
        marker="o",
        capsize=3,
        color="#9467bd",
        linewidth=2.0,
        label="Cascade với All-Pay 2A ($k)",
    )
    ax3.errorbar(
        df_2b["n_bots"],
        df_2b["total_pga_excess_gas_burned_usd_mean"] / 1e3,
        yerr=df_2b["total_pga_excess_gas_burned_usd_std"] / 1e3,
        marker="s",
        capsize=3,
        color="#1f77b4",
        linewidth=2.0,
        label="Cascade với PGA thực tế 2B ($k)",
    )
    ax3.set_title("Toàn Cascade: Tổng Excess Gas bị đốt trong PGA ($k)")
    ax3.set_xlabel("Số lượng bot N")
    ax3.set_ylabel("Nghìn USD ($k)")
    ax3.legend(fontsize=8.5)

    # Bottom-right: Full Cascade Winner Avg Realized PnL per Liquidation
    ax4.errorbar(
        df_2a["n_bots"],
        df_2a["avg_realized_winner_pnl_per_liq_usd_mean"],
        yerr=df_2a["avg_realized_winner_pnl_per_liq_usd_std"],
        marker="o",
        capsize=3,
        color="#9467bd",
        linewidth=2.0,
        label="All-Pay 2A: PnL thực tế TB / vụ",
    )
    ax4.errorbar(
        df_2b["n_bots"],
        df_2b["avg_realized_winner_pnl_per_liq_usd_mean"],
        yerr=df_2b["avg_realized_winner_pnl_per_liq_usd_std"],
        marker="s",
        capsize=3,
        color="#1f77b4",
        linewidth=2.0,
        label="PGA thực tế 2B: PnL thực tế TB / vụ",
    )
    ax4.set_title("Toàn Cascade: Lợi nhuận ròng thực tế TB của người thắng / vụ")
    ax4.set_xlabel("Số lượng bot N")
    ax4.set_ylabel("USD / vị thế thanh lý")
    ax4.legend(fontsize=8.5)

    fig.suptitle("K4 (H3): Tách bạch Mô hình All-Pay Lý thuyết (2A) và PGA Thực tế (2B)", fontweight="bold")
    fig.tight_layout()
    path = out_dir / "fig5_h3_pga_models_comparison.png"
    fig.savefig(path, dpi=300)
    plt.close(fig)
    return path


def plot_fig6_k5_designs(df_k5: pd.DataFrame, out_dir: Path) -> Path:
    """Figure 6 (K5): Design mitigation comparison across 4 metrics."""
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.2), dpi=300)
    labels = df_k5["design"].tolist()
    x = np.arange(len(labels))
    colors = ["#7f7f7f", "#1f77b4", "#ff7f0e", "#2ca02c"]

    specs = [
        (axes[0, 0], "price_drop_pct_mean", "price_drop_pct_std", 1.0, "Mức giảm giá cộng dồn (%)", "%"),
        (axes[0, 1], "residual_unbacked_debt_musd_mean", "residual_unbacked_debt_musd_std", 1.0, "Residual Unbacked Debt ($M)", "Triệu USD"),
        (axes[1, 0], "unliquidated_debt_musd_mean", "unliquidated_debt_musd_std", 1.0, "Unliquidated Debt ($M)", "Triệu USD"),
        (axes[1, 1], "total_pga_excess_gas_burned_usd_mean", "total_pga_excess_gas_burned_usd_std", 1e-3, "Tổng Excess Gas đốt cho PGA ($k)", "Nghìn USD"),
    ]

    for ax, m_col, s_col, scale, title, ylabel in specs:
        ax.bar(x, df_k5[m_col] * scale, yerr=df_k5[s_col] * scale, capsize=4, color=colors, alpha=0.9)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=16, ha="right", fontsize=8)
        ax.set_title(title)
        ax.set_ylabel(ylabel)

    fig.suptitle("K5: So sánh Giải pháp thiết kế giảm rủi ro (Cú sốc -15%, L = $50M)", fontweight="bold")
    fig.tight_layout()
    path = out_dir / "fig6_k5_design_comparison.png"
    fig.savefig(path, dpi=300)
    plt.close(fig)
    return path


def generate_all_figures(results: dict[str, object], out_dir: Path = FIGURES_DIR) -> list[Path]:
    """Xuất toàn bộ 6 biểu đồ PNG từ từ điển kết quả thực nghiệm."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = [
        plot_fig1_price_paths(results["price_paths"], out_dir),
        plot_fig2_h1_liquidity(results["k1"], out_dir),
        plot_fig3_h2_bonus(results["k2"], out_dir),
        plot_fig4_k3_close_factor(results["k3"], out_dir),
        plot_fig5_h3_pga_comparison(results["k4_standalone"], results["k4_cascade"], out_dir),
        plot_fig6_k5_designs(results["k5"], out_dir),
    ]
    return paths
