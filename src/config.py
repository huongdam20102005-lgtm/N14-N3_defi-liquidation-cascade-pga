"""Hằng số cấu hình và quy ước độ sâu thanh khoản cho mô phỏng Aave V3 (WETH/USDC).

Toàn bộ tham số Aave V3 dưới đây là **Bộ tham số tham chiếu cơ sở (Baseline Reference Parameters)**
cho mạng Ethereum Mainnet (tài sản thế chấp WETH / nợ vay USDC), tham khảo từ tài liệu
quản trị rủi ro chính thức của Aave V3 (`docs.aave.com` / `app.aave.com`, ngày tra cứu: 20/11/2026).
Do Aave DAO định kỳ cập nhật tham số qua các đề xuất quản trị (AIP), các giá trị này được
dùng làm đầu vào tham chiếu mô phỏng chứ không mặc định cố định vĩnh viễn trên thị trường thực.
"""

from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------------------
# Đường dẫn thư mục
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "results"
TABLES_DIR = RESULTS_DIR / "tables"
FIGURES_DIR = RESULTS_DIR / "figures"

# ---------------------------------------------------------------------------
# Aave V3 Ethereum Mainnet WETH/USDC — Tham số tham chiếu cơ sở
# Nguồn: Aave V3 Risk Parameters (docs.aave.com / app.aave.com, tra cứu: 20/11/2026)
# ---------------------------------------------------------------------------
AAVE_PARAM_SOURCE = (
    "Aave V3 Ethereum Mainnet WETH/USDC Baseline Reference "
    "(docs.aave.com / app.aave.com, ref date: 2026-11-20)"
)
P0 = 2000.0                  # Giá WETH tham chiếu ban đầu (USD)
LTV = 0.805                  # Tỷ lệ vay tối đa ban đầu của WETH (80.5%)
LT = 0.83                    # Ngưỡng thanh lý theta của WETH (83.0%)
BONUS = 0.05                 # Phần thưởng thanh lý cố định beta (5.0%)
CLOSE_FACTOR_NORMAL = 0.50   # Tỷ lệ nợ đóng tối đa khi 0.95 <= HF < 1.0
CLOSE_FACTOR_CRITICAL = 1.00 # Tỷ lệ nợ đóng tối đa trên Aave V3 khi HF < 0.95
HF_CRITICAL_THRESHOLD = 0.95 # Ngưỡng Aave V3 cho phép thanh lý tới 100% nợ

# ---------------------------------------------------------------------------
# Mặc định mô phỏng, phí Gas và Monte Carlo
# ---------------------------------------------------------------------------
DEFAULT_M = 2000                 # Số lượng vị thế vay khởi tạo
DEFAULT_BASE_GAS_USD = 25.0      # Phí gas nền thực thi thành công 1 giao dịch thanh lý (USD)
DEFAULT_CONGESTION_ALPHA = 0.50  # Hệ số tăng phí gas khi mạng nghẽn theo số vị thế HF < 1
DEFAULT_SWAP_FEE = 0.003         # Phí hoán đổi chuẩn 0.30% của pool Uniswap V2
MONTE_CARLO_SEEDS = list(range(42, 62))  # 20 seed cố định giúp tái lập kết quả


# ---------------------------------------------------------------------------
# Quy đổi thống nhất độ sâu thanh khoản (Uniswap V2: x * y = k)
#   Pool giữ x WETH và y USDC với x = y / P0.
#   TVL = x * P0 + y = 2 * y.
#   Xấp xỉ tác động giá bậc nhất:
#       dP / P ≈ 2 * dx / x = 2 * V / y = V / (y / 2) => L = y / 2 = TVL / 4.
# ---------------------------------------------------------------------------
def depth_L_to_usdc_reserve(depth_L: float) -> float:
    """Quy đổi độ sâu tuyến tính L (USD) sang lượng dự trữ USDC y = 2 * L."""
    if depth_L <= 0:
        raise ValueError("depth_L must be positive.")
    return 2.0 * float(depth_L)


def usdc_reserve_to_depth_L(usdc_reserve: float) -> float:
    """Quy đổi dự trữ USDC y (USD) sang độ sâu tuyến tính tương đương L = y / 2."""
    if usdc_reserve <= 0:
        raise ValueError("usdc_reserve must be positive.")
    return 0.5 * float(usdc_reserve)


def usdc_reserve_to_tvl(usdc_reserve: float) -> float:
    """Quy đổi dự trữ USDC y (USD) sang tổng giá trị khóa TVL = 2 * y."""
    if usdc_reserve <= 0:
        raise ValueError("usdc_reserve must be positive.")
    return 2.0 * float(usdc_reserve)
