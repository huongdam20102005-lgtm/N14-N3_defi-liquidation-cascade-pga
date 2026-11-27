"""Dashboard tương tác Streamlit cho mô phỏng Liquidation Cascade & Cạnh tranh PGA.

Gọi trực tiếp các module trong `src/` mà không lặp lại công thức toán.
Khởi chạy bằng lệnh: `python -m streamlit run app.py`
"""

from __future__ import annotations

import os
import tempfile

os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "mpl_cache"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from src.cascade_simulator import run_cascade_simulation
from src.config import (
    AAVE_PARAM_SOURCE,
    BONUS,
    CLOSE_FACTOR_NORMAL,
    DEFAULT_BASE_GAS_USD,
    DEFAULT_CONGESTION_ALPHA,
    DEFAULT_M,
    FIGURES_DIR,
    LT,
    MONTE_CARLO_SEEDS,
    P0,
    TABLES_DIR,
    usdc_reserve_to_depth_L,
    usdc_reserve_to_tvl,
)
from src.experiments import run_all_experiments
from src.lending_pool import generate_positions
from src.pga_game import compare_pga_models_across_n, solve_sequential_two_bot_spe
from src.visualize import generate_all_figures

st.set_page_config(
    page_title="DeFi Liquidation Cascade & PGA Simulator",
    page_icon="📉",
    layout="wide",
)

st.title("📉 Mô hình hóa Liquidation Cascade & Cạnh tranh PGA (Aave V3 – WETH/USDC)")
st.caption(f"Nguồn tham số cơ sở: {AAVE_PARAM_SOURCE}")

# ---------------------------------------------------------------------------
# Thanh điều khiển bên trái (Sidebar)
# ---------------------------------------------------------------------------
st.sidebar.header("⚙️ Tham số Mô phỏng")

shock_pct = st.sidebar.slider("Cú sốc giá WETH ban đầu (%)", min_value=-50, max_value=-5, value=-12, step=1)
usdc_reserve_musd = st.sidebar.slider(
    "Dự trữ USDC trong Pool Uniswap y (Triệu USD)", min_value=30, max_value=400, value=120, step=10
)
depth_L_usd = usdc_reserve_to_depth_L(usdc_reserve_musd * 1e6)
tvl_usd = usdc_reserve_to_tvl(usdc_reserve_musd * 1e6)
st.sidebar.info(
    "Quy ước thanh khoản:\n\n"
    f"- Dự trữ USDC ($y$) = **{usdc_reserve_musd:,.0f}M USD**\n"
    f"- TVL Pool ($2y$) = **{tvl_usd/1e6:,.0f}M USD**\n"
    f"- Độ sâu tuyến tính ($L = y/2$) = **{depth_L_usd/1e6:,.0f}M USD**"
)

bonus_pct = st.sidebar.slider("Liquidation Bonus β (%)", min_value=0.5, max_value=15.0, value=BONUS * 100, step=0.5)
close_factor_pct = st.sidebar.slider("Close Factor φ (%)", min_value=25, max_value=100, value=int(CLOSE_FACTOR_NORMAL * 100), step=5)
use_v3_dual = st.sidebar.checkbox("Bật Aave V3 Dual Close (100% khi HF < 0.95)", value=False)
use_dynamic_bonus = st.sidebar.checkbox("Bật Dynamic Bonus (tăng theo nghẽn)", value=False)

base_gas_usd = st.sidebar.slider("Phí Gas nền G_base (USD)", min_value=5.0, max_value=250.0, value=DEFAULT_BASE_GAS_USD, step=5.0)
congestion_alpha = st.sidebar.slider("Hệ số nghẽn mạng α", min_value=0.0, max_value=2.0, value=DEFAULT_CONGESTION_ALPHA, step=0.1)
n_bots = st.sidebar.slider("Số lượng Liquidator cạnh tranh (N)", min_value=1, max_value=10, value=5, step=1)
pga_mode = st.sidebar.selectbox(
    "Cơ chế đấu giá Liquidator",
    options=["realistic", "all_pay", "dutch_auction"],
    format_func=lambda x: {
        "realistic": "Mô hình 2B: PGA thực tế (chi phí dị biệt + revert gas)",
        "all_pay": "Mô hình 2A: All-Pay PGA lý thuyết đối xứng",
        "dutch_auction": "Cải tiến: Reverse Dutch Auction (triệt tiêu PGA)",
    }[x],
)
seed = st.sidebar.number_input("Random Seed", min_value=1, max_value=999, value=42, step=1)


@st.cache_data
def get_cached_positions(seed_val: int) -> dict:
    return generate_positions(n_positions=DEFAULT_M, p0=P0, lt=LT, seed=int(seed_val))


positions = get_cached_positions(int(seed))

tab1, tab2, tab3, tab4 = st.tabs([
    "1️⃣ Mô phỏng Cascade Trực tiếp",
    "2️⃣ Lý thuyết Trò chơi (SPE & PGA)",
    "3️⃣ So sánh Giải pháp Thiết kế (K5)",
    "4️⃣ Kết quả Monte Carlo K1–K6 (20 seeds)",
])

# ---------------------------------------------------------------------------
# Tab 1: Mô phỏng Cascade trực tiếp (1 seed)
# ---------------------------------------------------------------------------
with tab1:
    summary, df_log = run_cascade_simulation(
        positions=positions,
        shock=shock_pct / 100.0,
        usdc_reserve=usdc_reserve_musd * 1e6,
        bonus=bonus_pct / 100.0,
        close_factor=close_factor_pct / 100.0,
        use_v3_dual_close=use_v3_dual,
        dynamic_bonus=use_dynamic_bonus,
        n_bots=n_bots,
        base_gas_usd=base_gas_usd,
        congestion_alpha=congestion_alpha,
        pga_mode=pga_mode,
        seed=int(seed),
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Giá WETH cuối kỳ", f"${summary['final_price']:,.2f}", f"-{summary['price_drop_pct']:.2f}%")
    c2.metric("Hệ số khuếch đại", f"{summary['amplification']:.2f}x", f"{summary['rounds']} vòng", delta_color="off", delta_arrow="off")
    c3.metric("Tổng vụ thanh lý", f"{summary['total_liquidations']:,}", f"Bán {summary['total_sold_eth']:,.1f} ETH", delta_color="off", delta_arrow="off")
    c4.metric("Skipped Positions (vòng cuối)", f"{summary['skipped_positions_final']:,}")

    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Unliquidated Debt (HF < 1)", f"${summary['unliquidated_debt_musd']:.3f}M")
    d2.metric("Zero-Collateral Deficit (C=0)", f"${summary['realized_zero_collateral_deficit_musd']:.4f}M")
    d3.metric("Residual Unbacked Debt (Mark-to-Market)", f"${summary['residual_unbacked_debt_musd']:.4f}M")
    d4.metric(
        "Excess Gas đốt cho PGA",
        f"${summary['total_pga_excess_gas_burned_usd']:,.0f}",
        f"PnL thắng: {summary['total_realized_winner_pnl_usd']:+,.0f} USD",
        delta_color="off",
        delta_arrow="off",
    )

    col_left, col_right = st.columns(2)
    with col_left:
        fig_p, ax_p = plt.subplots(figsize=(6.2, 3.6))
        ax_p.plot(df_log["round"], df_log["spot_price"], marker="o", color="#1f77b4", linewidth=2.0)
        ax_p.axhline(P0, color="gray", linestyle="--", linewidth=1.0, label="P0 = $2,000")
        ax_p.set_title("Diễn biến Giá giao ngay WETH qua từng vòng")
        ax_p.set_xlabel("Vòng Cascade")
        ax_p.set_ylabel("Giá WETH (USD)")
        ax_p.grid(alpha=0.25)
        ax_p.legend()
        st.pyplot(fig_p)
        plt.close(fig_p)

    with col_right:
        fig_v, ax_v = plt.subplots(figsize=(6.2, 3.6))
        ax_v.bar(df_log["round"], df_log["won_count"], label="Vị thế được thanh lý", color="#2ca02c", alpha=0.85)
        ax_v.bar(
            df_log["round"],
            df_log["skipped_count"],
            bottom=df_log["won_count"],
            label="Vị thế bị bỏ qua (Skipped)",
            color="#ff7f0e",
            alpha=0.7,
        )
        ax_v.set_title("Số vị thế được thanh lý vs bị bỏ qua mỗi vòng")
        ax_v.set_xlabel("Vòng Cascade")
        ax_v.set_ylabel("Số vị thế")
        ax_v.grid(alpha=0.25)
        ax_v.legend()
        st.pyplot(fig_v)
        plt.close(fig_v)

    st.subheader("Bảng log chi tiết từng vòng (7 bước nhân quả)")
    st.dataframe(df_log.round(3), use_container_width=True)

# ---------------------------------------------------------------------------
# Tab 2: Khám phá Lý thuyết Trò chơi (SPE & PGA)
# ---------------------------------------------------------------------------
with tab2:
    st.subheader("A. Mô hình Đấu giá Tuần tự 2 Bot minh họa SPE (Backward Induction)")
    gcol1, gcol2 = st.columns(2)
    v_val = gcol1.slider("Giá trị cơ hội thanh lý ròng V (USD)", 20.0, 500.0, 100.0, 10.0)
    delta_val = gcol2.slider("Bước tăng tối thiểu Mempool δ (USD)", 1.0, 50.0, 5.0, 1.0)
    spe_res = solve_sequential_two_bot_spe(V=v_val, delta=delta_val)

    st.write(f"**Trạng thái cân bằng:** `{spe_res['equilibrium_type']}`")
    s1, s2, s3 = st.columns(3)
    s1.metric("Gas bid tối ưu g_A*", f"${spe_res['g_a_star']:.2f}")
    s2.metric("Payoff Bot A", f"${spe_res['payoff_a']:.2f}")
    s3.metric("Payoff Bot B", f"${spe_res['payoff_b']:.2f}")
    if not spe_res["response_table"].empty:
        st.dataframe(spe_res["response_table"], use_container_width=True)

    st.divider()
    st.subheader("B. Tách bạch Model 2A (All-Pay Lý thuyết) vs Model 2B (PGA Thực tế)")
    df_cmp = compare_pga_models_across_n(V=300.0, n_trials=400, seed=int(seed))
    f2, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(11.5, 4.0))
    ax_a.plot(df_cmp["n_bots"], df_cmp["allpay_mean_total_gas_usd"], marker="o", color="#9467bd", label="Tổng Bid mô phỏng")
    ax_a.axhline(300.0, color="gray", linestyle="--", label="Lý thuyết E[Σg] = V (N ≥ 2)")
    ax_a.set_title("Model 2A: All-Pay Đối xứng (V=$300)")
    ax_a.set_xlabel("Số bot N")
    ax_a.set_ylabel("USD")
    ax_a.grid(alpha=0.25)
    ax_a.legend()

    ax_b.plot(df_cmp["n_bots"], df_cmp["realistic_mean_total_excess_gas_usd"], marker="o", color="#1f77b4", label="Tổng Excess Gas (Bid + Revert)")
    ax_b.plot(df_cmp["n_bots"], df_cmp["realistic_mean_winner_net_profit_usd"], marker="^", color="#d62728", label="Lợi nhuận ròng người thắng")
    ax_b.set_title("Model 2B: PGA Thực tế (Chi phí dị biệt + Revert Gas)")
    ax_b.set_xlabel("Số bot N")
    ax_b.set_ylabel("USD")
    ax_b.grid(alpha=0.25)
    ax_b.legend()
    st.pyplot(f2)
    plt.close(f2)
    st.dataframe(df_cmp.round(2), use_container_width=True)

# ---------------------------------------------------------------------------
# Tab 3: So sánh trực tiếp 4 Giải pháp thiết kế (K5)
# ---------------------------------------------------------------------------
with tab3:
    st.subheader("So sánh trực tiếp 4 cơ chế trên bộ tham số hiện tại")
    designs = [
        ("Baseline (Fixed 5% + CF 50% + PGA)", 0.05, 0.50, False, "realistic"),
        ("Reduced Close Factor (CF 25%)", 0.05, 0.25, False, "realistic"),
        ("Dynamic Bonus (3% -> 8%)", 0.03, 0.50, True, "realistic"),
        ("Reverse Dutch Auction", 0.05, 0.50, False, "dutch_auction"),
    ]
    comp_rows = []
    for name, b, cf, dyn, mode in designs:
        s_out, _ = run_cascade_simulation(
            positions=positions,
            shock=shock_pct / 100.0,
            usdc_reserve=usdc_reserve_musd * 1e6,
            bonus=b,
            close_factor=cf,
            dynamic_bonus=dyn,
            n_bots=n_bots,
            base_gas_usd=base_gas_usd,
            congestion_alpha=congestion_alpha,
            pga_mode=mode,
            seed=int(seed),
        )
        comp_rows.append({
            "Thiết kế": name,
            "Số vòng": s_out["rounds"],
            "Giá cuối ($)": s_out["final_price"],
            "Giảm giá (%)": s_out["price_drop_pct"],
            "Hệ số khuếch đại": s_out["amplification"],
            "Unliquidated Debt ($M)": s_out["unliquidated_debt_musd"],
            "Residual Unbacked ($M)": s_out["residual_unbacked_debt_musd"],
            "PGA Excess Gas ($)": s_out["total_pga_excess_gas_burned_usd"],
        })
    df_k5_live = pd.DataFrame(comp_rows)
    st.dataframe(df_k5_live.round(3), use_container_width=True)

# ---------------------------------------------------------------------------
# Tab 4: Kết quả thực nghiệm Monte Carlo K1–K6 (20 seeds)
# ---------------------------------------------------------------------------
SCENARIO_CATALOG = {
    "K1": {
        "label": "K1 (H1): Độ nhạy thanh khoản Uniswap (L = 20M – 500M USD, cú sốc -10%)",
        "description": (
            "Kiểm tra xem có tồn tại ngưỡng độ sâu thanh khoản khiến hệ số khuếch đại Cascade "
            "và các chỉ số nợ cuối kỳ tăng mạnh hay không."
        ),
        "figures": [
            ("Quỹ đạo giá WETH qua các vòng Cascade (seed=42)", "fig1_cascade_price_paths.png"),
            ("Độ nhạy hệ số khuếch đại & Nợ cuối kỳ theo L (20 seeds)", "fig2_h1_liquidity_sensitivity.png"),
        ],
        "tables": [
            ("Bảng tổng hợp K1 (Mean ± Std qua 20 seeds)", "k1_liquidity_sensitivity.csv"),
        ],
    },
    "K2": {
        "label": "K2 (H2): Độ nhạy Liquidation Bonus β (0.5% – 15%, có gas & nghẽn)",
        "description": (
            "Kiểm tra quan hệ giữa Liquidation Bonus β với Unliquidated Debt và Residual Unbacked Debt "
            "trong điều kiện có chi phí gas nền và nghẽn mạng."
        ),
        "figures": [
            ("Tác động của Bonus β lên Unliquidated Debt, Mức sụt giá & Residual Unbacked Debt", "fig3_h2_bonus_sensitivity.png"),
        ],
        "tables": [
            ("Bảng tổng hợp K2 (Mean ± Std qua 20 seeds)", "k2_bonus_sensitivity.csv"),
        ],
    },
    "K3": {
        "label": "K3: So sánh các cơ chế Close Factor (25%, 50%, 100%, Aave V3 Dual)",
        "description": (
            "Đối chiếu tác động của tỷ lệ đóng vị thế tối đa lên mức giảm giá cộng dồn, "
            "Unliquidated Debt và Residual Unbacked Debt."
        ),
        "figures": [
            ("So sánh 4 chế độ Close Factor (Cú sốc -12%, L = 50M USD)", "fig4_k3_close_factor.png"),
        ],
        "tables": [
            ("Bảng tổng hợp K3 (Mean ± Std qua 20 seeds)", "k3_close_factor.csv"),
        ],
    },
    "K4": {
        "label": "K4 (H3): Cạnh tranh PGA theo số lượng bot N (Tách bạch Model 2A vs 2B)",
        "description": (
            "Phân tách rõ kết quả lý thuyết All-Pay đối xứng (2A: tổng bid kỳ vọng = V với mọi N ≥ 2) "
            "và mô phỏng thực tế chi phí dị biệt + revert gas (2B)."
        ),
        "figures": [
            ("Đối chiếu Model 2A (Lý thuyết All-Pay) và Model 2B (PGA Thực tế)", "fig5_h3_pga_models_comparison.png"),
        ],
        "tables": [
            ("Bảng thực nghiệm PGA độc lập (600 trials, V = 300 USD)", "k4_pga_standalone_models.csv"),
            ("Bảng quét số bot N trong toàn Cascade (20 seeds)", "k4_pga_cascade_sweep.csv"),
        ],
    },
    "K5": {
        "label": "K5: So sánh 4 Giải pháp thiết kế giảm rủi ro",
        "description": (
            "Đánh giá sự đánh đổi giữa Baseline (Fixed 5% + CF 50% + PGA), Reduced Close Factor (25%), "
            "Dynamic Bonus (3% -> 8%) và Reverse Dutch Auction."
        ),
        "figures": [
            ("So sánh 4 giải pháp trên 4 chỉ tiêu đánh giá (Cú sốc -15%, L = 50M USD)", "fig6_k5_design_comparison.png"),
        ],
        "tables": [
            ("Bảng tổng hợp K5 (Mean ± Std qua 20 seeds)", "k5_design_comparison.csv"),
        ],
    },
    "K6": {
        "label": "K6: Kịch bản Stress Test cực đoan giả định (Cú sốc -40%, Gas tăng 10x)",
        "description": (
            "Lưu ý: Đây là kịch bản Stress Test cực đoan giả định (Synthetic Extreme Stress Test), "
            "KHÔNG phải tái hiện chính xác dữ liệu lịch sử Black Thursday (03/2020) hay Crash 05/2021."
        ),
        "figures": [],
        "tables": [
            ("Bảng Stress Test K6 (Mean ± Std qua 20 seeds)", "k6_synthetic_stress_test.csv"),
        ],
    },
}

with tab4:
    st.subheader("Kết quả Thực nghiệm Monte Carlo K1–K6 (20 seeds)")

    scenario_key = st.selectbox(
        "Chọn kịch bản thực nghiệm (20 seeds):",
        options=list(SCENARIO_CATALOG.keys()),
        format_func=lambda k: SCENARIO_CATALOG[k]["label"],
    )
    meta = SCENARIO_CATALOG[scenario_key]
    st.info(meta["description"])

    required_paths = [FIGURES_DIR / fn for _, fn in meta["figures"]] + [
        TABLES_DIR / fn for _, fn in meta["tables"]
    ]
    missing_paths = [p for p in required_paths if not p.exists()]

    if missing_paths:
        st.warning(
            "Chưa có dữ liệu kết quả cho kịch bản này. "
            "Vui lòng chạy `python main.py` trước hoặc bấm nút bên dưới để tạo trực tiếp."
        )
        if st.button("▶️ Chạy ngay K1–K6 để tạo dữ liệu (~20s)", key="run_k1_k6_now"):
            with st.spinner("Đang chạy 20 seeds Monte Carlo cho toàn bộ kịch bản K1–K6..."):
                res = run_all_experiments(seeds=MONTE_CARLO_SEEDS, output_dir=TABLES_DIR)
                generate_all_figures(res, out_dir=FIGURES_DIR)
            st.success("Đã tạo xong toàn bộ bảng CSV và 6 biểu đồ PNG!")
            st.rerun()
    else:
        n_figs = len(meta["figures"])
        if n_figs == 2:
            fcol1, fcol2 = st.columns(2)
            for col, (cap, fn) in zip((fcol1, fcol2), meta["figures"]):
                with col:
                    st.image(str(FIGURES_DIR / fn), caption=cap, width="stretch")
        elif n_figs == 1:
            cap, fn = meta["figures"][0]
            st.image(str(FIGURES_DIR / fn), caption=cap, width="stretch")

        for tbl_label, csv_name in meta["tables"]:
            csv_path = TABLES_DIR / csv_name
            with st.expander(f"📊 Xem bảng số liệu chi tiết ({csv_name})", expanded=(scenario_key == "K6")):
                df_tbl = pd.read_csv(csv_path)
                st.caption(tbl_label)
                st.dataframe(df_tbl.round(4), use_container_width=True)
                st.download_button(
                    label=f"⬇️ Tải {csv_name}",
                    data=csv_path.read_bytes(),
                    file_name=csv_name,
                    mime="text/csv",
                    key=f"dl_{scenario_key}_{csv_name}",
                )
