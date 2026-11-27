"""Tạo ảnh sơ đồ kiến trúc & luồng hoạt động (300 DPI) minh họa đúng quy trình
7 bước nhân quả của Liquidation Cascade + PGA/SPE.

Đầu ra: results/figures/fig0_mechanism_diagram.png
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", os.path.join(tempfile.gettempdir(), "mpl_cache"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt

from src.config import FIGURES_DIR


def _draw_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    lines: list[str],
    facecolor: str,
    edgecolor: str,
    header_color: str,
    badge_text: str | None = None,
    title_size: float = 10.2,
    body_size: float = 8.6,
) -> None:
    """Draw a modern rounded card with colored header strip and crisp body text."""
    card = patches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.35,rounding_size=1.1",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=1.8,
        zorder=2,
    )
    ax.add_patch(card)

    hdr_h = 3.1
    hdr = patches.FancyBboxPatch(
        (x, y + h - hdr_h),
        w,
        hdr_h,
        boxstyle="round,pad=0.35,rounding_size=1.1",
        facecolor=header_color,
        edgecolor=edgecolor,
        linewidth=1.2,
        zorder=3,
    )
    ax.add_patch(hdr)

    if badge_text:
        ax.text(
            x + 0.9,
            y + h - hdr_h / 2.0,
            badge_text,
            color="white",
            fontsize=8.5,
            fontweight="bold",
            va="center",
            ha="left",
            bbox=dict(
                boxstyle="round,pad=0.25",
                facecolor="#0F172A",
                edgecolor="none",
                alpha=0.85,
            ),
            zorder=4,
        )
        title_x = x + 4.3
    else:
        title_x = x + 1.0

    ax.text(
        title_x,
        y + h - hdr_h / 2.0,
        title,
        color="white",
        fontsize=title_size,
        fontweight="bold",
        va="center",
        ha="left",
        zorder=4,
    )

    n_lines = len(lines)
    if n_lines > 0:
        body_top = y + h - hdr_h - 1.15
        body_bottom = y + 0.85
        span = max(body_top - body_bottom, 1.0)
        step = span / max(n_lines, 1)
        for idx, line in enumerate(lines):
            ly = body_top - idx * step - step * 0.32
            ax.text(
                x + 0.95,
                ly,
                line,
                color="#1E293B",
                fontsize=body_size,
                va="center",
                ha="left",
                zorder=4,
            )


def _draw_arrow(
    ax: plt.Axes,
    start: tuple[float, float],
    end: tuple[float, float],
    color: str = "#334155",
    lw: float = 2.2,
    style: str = "-",
    rad: float = 0.0,
) -> None:
    arrow = patches.FancyArrowPatch(
        start,
        end,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>,head_length=8,head_width=5",
        color=color,
        linewidth=lw,
        linestyle=style,
        zorder=5,
    )
    ax.add_patch(arrow)


def generate_mechanism_diagram(out_path: Path | None = None) -> Path:
    if out_path is None:
        out_path = FIGURES_DIR / "fig0_mechanism_diagram.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Segoe UI", "Arial"]

    fig, ax = plt.subplots(figsize=(16.5, 10.2), dpi=300)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 66)
    ax.axis("off")

    # -----------------------------------------------------------------------
    # Header Banner
    # -----------------------------------------------------------------------
    banner = patches.FancyBboxPatch(
        (2.0, 58.6),
        96.0,
        6.0,
        boxstyle="round,pad=0.3,rounding_size=1.2",
        facecolor="#0F172A",
        edgecolor="#1E293B",
        linewidth=1.5,
        zorder=2,
    )
    ax.add_patch(banner)
    ax.text(
        50.0,
        62.45,
        "SƠ ĐỒ HOẠT ĐỘNG: CHUỖI THANH LÝ (LIQUIDATION CASCADE) & CẠNH TRANH PGA TRONG DEFI",
        color="#FFFFFF",
        fontsize=13.5,
        fontweight="bold",
        ha="center",
        va="center",
        zorder=3,
    )
    ax.text(
        50.0,
        60.05,
        "Mô hình 2 lớp: Aave V3 (WETH/USDC, LT = 83%, Fixed Bonus = 5%) + Uniswap V2 (x·y = k) + Lý thuyết trò chơi (SPE / PGA) — Quy trình 7 bước nhân quả",
        color="#CBD5E1",
        fontsize=9.2,
        ha="center",
        va="center",
        zorder=3,
    )

    legend_items = [
        (3.0, "#1D4ED8", "#EFF6FF", "Lớp 1A: Giao thức cho vay Aave V3"),
        (34.5, "#6D28D9", "#F5F3FF", "Lớp 2: Trò chơi PGA / SPE (Mempool Off-chain)"),
        (70.0, "#B91C1C", "#FEF2F2", "Lớp 1B: Thị trường AMM Uniswap V2 & Cascade"),
    ]
    for lx, ec, fc, txt in legend_items:
        ax.text(
            lx,
            56.7,
            f" ● {txt} ",
            color=ec,
            fontsize=8.4,
            fontweight="bold",
            va="center",
            ha="left",
            bbox=dict(boxstyle="round,pad=0.28", facecolor=fc, edgecolor=ec, linewidth=1.0),
            zorder=3,
        )

    # -----------------------------------------------------------------------
    # TOP ROW (Left -> Right): Steps 1 -> 2 -> 3
    # -----------------------------------------------------------------------
    _draw_box(
        ax,
        x=2.5,
        y=42.2,
        w=27.5,
        h=12.6,
        badge_text="B1",
        title="Cú sốc giá & Lọc HF < 1",
        lines=[
            "• Giá WETH giảm sốc: P0 → Pt (ví dụ -10% đến -40%)",
            "• Tính hệ số an toàn:  HFi = (Ci · Pt · θ) / Di  (θ = 83%)",
            "• Lọc các khoản vay mất an toàn:  HFi < 1",
            "• Đề xuất thanh lý theo Close Factor φ (50% / 100%)",
            "  và Fixed Liquidation Bonus β = 5% (có trần Ci)",
        ],
        facecolor="#EFF6FF",
        edgecolor="#2563EB",
        header_color="#1D4ED8",
    )

    _draw_box(
        ax,
        x=35.5,
        y=42.2,
        w=28.5,
        h=12.6,
        badge_text="B2",
        title="Ước tính V_ex_ante (Đọc AMM)",
        lines=[
            "• Phí gas nền tăng theo nghẽn mạng: G_base(t)",
            "• Đọc báo giá độc lập trên Uniswap (read-only,",
            "  chưa làm thay đổi dự trữ pool x, y) → giá P_hat",
            "• Lợi nhuận cơ hội ước tính trước giao dịch:",
            "     Vi(ex-ante) = Si · P_hat − Ri − G_base(t)",
        ],
        facecolor="#F5F3FF",
        edgecolor="#7C3AED",
        header_color="#6D28D9",
    )

    _draw_box(
        ax,
        x=69.5,
        y=42.2,
        w=28.0,
        h=12.6,
        badge_text="B3",
        title="Đấu giá PGA / SPE (Mempool)",
        lines=[
            "• N bot bất hợp tác đấu giá Gas ưu tiên trước block",
            "• SPE 2 bot (Backward Induction): g_A* = V − δ",
            "• Model 2A (All-Pay): E[Σg] = V với mọi N ≥ 2",
            "• Model 2B (Thực tế): chi phí ci + g_win + G_fail",
            "• Giải pháp K5: Reverse Dutch Auction → Gas PGA = 0",
        ],
        facecolor="#F5F3FF",
        edgecolor="#7C3AED",
        header_color="#6D28D9",
    )

    _draw_arrow(ax, (30.4, 48.5), (35.0, 48.5), color="#1D4ED8", lw=2.5)
    ax.text(32.7, 50.1, "HF < 1", color="#1D4ED8", fontsize=8.0, fontweight="bold", ha="center")

    _draw_arrow(ax, (64.4, 48.5), (69.0, 48.5), color="#6D28D9", lw=2.5)
    ax.text(66.7, 50.1, "V_ex_ante", color="#6D28D9", fontsize=8.0, fontweight="bold", ha="center")

    # -----------------------------------------------------------------------
    # MIDDLE BAND
    # -----------------------------------------------------------------------
    skip_box = patches.FancyBboxPatch(
        (38.0, 32.8),
        29.0,
        6.2,
        boxstyle="round,pad=0.3,rounding_size=1.0",
        facecolor="#FFFBEB",
        edgecolor="#D97706",
        linewidth=1.6,
        linestyle="--",
        zorder=2,
    )
    ax.add_patch(skip_box)
    ax.text(
        52.5,
        37.6,
        "Nhánh Bỏ qua (Skipped Positions)",
        color="#B45309",
        fontsize=9.3,
        fontweight="bold",
        ha="center",
        va="center",
        zorder=3,
    )
    ax.text(
        52.5,
        35.0,
        "Khi V_ex_ante ≤ 0 (nghẽn Gas cao) hoặc ci ≥ V:\nBot không vào lệnh → KHÔNG sửa Ci, Di → tồn vào Unliquidated Debt",
        color="#78350F",
        fontsize=7.9,
        ha="center",
        va="center",
        zorder=3,
    )

    _draw_arrow(ax, (74.5, 41.8), (67.5, 36.2), color="#D97706", lw=2.0, style="--", rad=-0.12)
    ax.text(
        75.3,
        37.6,
        "Không có\nbot thắng",
        color="#B45309",
        fontsize=7.8,
        fontweight="bold",
        ha="left",
        va="center",
        bbox=dict(boxstyle="round,pad=0.18", facecolor="#FFFFFF", edgecolor="none", alpha=0.85),
        zorder=6,
    )

    _draw_arrow(ax, (84.0, 41.8), (84.0, 30.2), color="#15803D", lw=2.6)
    ax.text(
        85.2,
        36.0,
        "Có bot thắng\n(won_mask)",
        color="#15803D",
        fontsize=8.3,
        fontweight="bold",
        ha="left",
        va="center",
    )

    # -----------------------------------------------------------------------
    # BOTTOM ROW (Right -> Left): Steps 4-5 -> 6 -> 7
    # -----------------------------------------------------------------------
    _draw_box(
        ax,
        x=69.5,
        y=17.0,
        w=28.0,
        h=12.6,
        badge_text="B4-5",
        title="Cập nhật On-chain & Gom WETH",
        lines=[
            "• B4: CHỈ cập nhật các vị thế thắng PGA (won_mask)",
            "• Trừ đồng thời thế chấp & nợ:",
            "     Ci ← Ci − Si   và   Di ← Di − Ri",
            "• Đánh dấu vị thế đã thanh lý (partially_liquidated)",
            "• B5: Gom tổng WETH thực sự thu được: ΔXt = Σ Si",
        ],
        facecolor="#ECFDF5",
        edgecolor="#16A34A",
        header_color="#15803D",
    )

    _draw_box(
        ax,
        x=35.5,
        y=17.0,
        w=28.5,
        h=12.6,
        badge_text="B6",
        title="Swap gộp 1 lần (Uniswap V2)",
        lines=[
            "• Bán toàn bộ ΔXt trong 1 lần swap vào pool (x, y)",
            "• Luật AMM:  x · y = k  (phí swap 0.3%)",
            "• Quy ước thanh khoản: Dự trữ y USDC, TVL = 2y,",
            "  độ sâu tuyến tính tương đương L = y / 2",
            "• Xuất giá bán TB P_bar = ΔYt / ΔXt & giá mới P(t+1) < Pt",
        ],
        facecolor="#FEF2F2",
        edgecolor="#DC2626",
        header_color="#B91C1C",
    )

    _draw_box(
        ax,
        x=2.5,
        y=17.0,
        w=27.5,
        h=12.6,
        badge_text="B7",
        title="Chốt PnL_ex_post & Lặp Cascade",
        lines=[
            "• Chốt lợi nhuận thực tế của bot thắng từ đúng P_bar:",
            "   PnL = (Si·P_bar − Ri) − G_base − g_win − ci",
            "• Trượt giá & 3 loại Gas chỉ tính 1 lần (không trùng)",
            "• Phản ánh Winner's Curse khi nhiều bot xả cùng vòng",
            "• Cập nhật P ← P(t+1) quay lại B1 cho vòng kế tiếp!",
        ],
        facecolor="#FFF1F2",
        edgecolor="#E11D48",
        header_color="#BE123C",
    )

    _draw_arrow(ax, (69.1, 23.3), (64.4, 23.3), color="#15803D", lw=2.5)
    ax.text(66.75, 24.9, "Tổng ΔXt", color="#15803D", fontsize=8.0, fontweight="bold", ha="center")

    _draw_arrow(ax, (35.1, 23.3), (30.4, 23.3), color="#B91C1C", lw=2.5)
    ax.text(32.75, 25.3, "P_bar &\nP(t+1)", color="#B91C1C", fontsize=7.6, fontweight="bold", ha="center", va="center")

    _draw_arrow(ax, (12.0, 30.0), (12.0, 41.8), color="#DC2626", lw=3.2)
    ax.text(
        13.3,
        35.9,
        "VÒNG LẶP DOMINO (LIQUIDATION CASCADE)\nGiá P(t+1) rơi sâu hơn → Kéo thêm vị thế HF < 1",
        color="#991B1B",
        fontsize=8.0,
        fontweight="bold",
        ha="left",
        va="center",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FEE2E2", edgecolor="#DC2626", linewidth=1.2),
        zorder=6,
    )

    # -----------------------------------------------------------------------
    # FOOTER OUTCOME ROW
    # -----------------------------------------------------------------------
    _draw_box(
        ax,
        x=2.5,
        y=1.6,
        w=46.5,
        h=11.4,
        title="KHI VÒNG LẶP DỪNG — ĐÁNH GIÁ 3 TẦNG NỢ CUỐI KỲ",
        lines=[
            "1. Unliquidated Debt: Tổng dư nợ của vị thế HF < 1 còn tồn đọng chưa thanh lý.",
            "2. Residual Unbacked Debt (Est. Bad Debt): Σ max(0, Di − Ci·P_final) định giá cuối kỳ.",
            "3. Realized Zero-Collateral Deficit: Nợ xấu kế toán khi thế chấp về 0 (Ci = 0, Di > 0).",
        ],
        facecolor="#F8FAFC",
        edgecolor="#475569",
        header_color="#334155",
        title_size=9.5,
        body_size=8.0,
    )

    _draw_box(
        ax,
        x=51.5,
        y=1.6,
        w=46.0,
        h=11.4,
        title="LÂY NHIỄM RỦI RO HỆ THỐNG (SYSTEMIC CONTAGION)",
        lines=[
            "• Lan sang Người gửi tiền (Suppliers): Phát sinh nợ xấu → người không vay chịu mất vốn.",
            "• Lan sang giao thức khác (Compound, Maker, Morpho): Chung WETH & thanh khoản DEX.",
            "• Kênh hạ tầng chung: Cuộc đua PGA gây nghẽn blockspace & tăng Gas toàn mạng.",
        ],
        facecolor="#FFF1F2",
        edgecolor="#E11D48",
        header_color="#9F1239",
        title_size=9.5,
        body_size=8.0,
    )

    _draw_arrow(ax, (12.0, 16.6), (12.0, 13.4), color="#334155", lw=2.2)
    ax.text(13.1, 15.0, "Kết thúc Cascade\n(hết HF<1 hoặc won=0)", color="#334155", fontsize=7.7, fontweight="bold", va="center")

    _draw_arrow(ax, (49.3, 7.3), (51.2, 7.3), color="#9F1239", lw=2.5)

    fig.tight_layout(pad=0.25)
    fig.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    return out_path


if __name__ == "__main__":
    p = generate_mechanism_diagram()
    print(f"Saved mechanism diagram to: {p} ({p.stat().st_size:,} bytes)")
