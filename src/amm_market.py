"""Mô hình thị trường AMM Uniswap V2 tích không đổi (x * y = k).

Cung cấp các hàm đọc báo giá không đổi trạng thái (`quote_batch_sell`, `quote_individual_sells`)
để Liquidator ước tính lợi nhuận trước giao dịch, và hàm `execute_batch_sell` gọi ĐÚNG 1 LẦN
mỗi vòng Cascade nhằm đảm bảo không bao giờ tính trùng trượt giá.
"""

from __future__ import annotations

import math

import numpy as np

from src.config import (
    DEFAULT_SWAP_FEE,
    P0,
    depth_L_to_usdc_reserve,
    usdc_reserve_to_depth_L,
    usdc_reserve_to_tvl,
)


class UniswapV2Pool:
    """Pool AMM tích không đổi nắm giữ lượng dự trữ `x` WETH và `y` USDC."""

    def __init__(
        self,
        usdc_reserve: float,
        initial_price: float = P0,
        fee: float = DEFAULT_SWAP_FEE,
    ) -> None:
        if usdc_reserve <= 0:
            raise ValueError("usdc_reserve must be positive.")
        if initial_price <= 0:
            raise ValueError("initial_price must be positive.")
        if not (0.0 <= fee < 1.0):
            raise ValueError("fee must be in [0, 1).")

        self.y = float(usdc_reserve)
        self.x = float(usdc_reserve) / float(initial_price)
        self.fee = float(fee)

    @classmethod
    def from_linear_depth(
        cls,
        depth_L: float,
        initial_price: float = P0,
        fee: float = DEFAULT_SWAP_FEE,
    ) -> "UniswapV2Pool":
        """Khởi tạo pool từ độ sâu tuyến tính tương đương L (y = 2 * L, TVL = 4 * L)."""
        return cls(
            usdc_reserve=depth_L_to_usdc_reserve(depth_L),
            initial_price=initial_price,
            fee=fee,
        )

    @property
    def spot_price(self) -> float:
        """Giá giao ngay WETH tính theo USDC hiện tại (y / x)."""
        return self.y / self.x

    @property
    def k(self) -> float:
        """Hằng số tích bất biến k = x * y."""
        return self.x * self.y

    @property
    def tvl_usd(self) -> float:
        """Tổng giá trị khóa (TVL) của pool tính theo USD (2 * y)."""
        return usdc_reserve_to_tvl(self.y)

    @property
    def equivalent_linear_depth_L(self) -> float:
        """Tham số độ sâu tuyến tính tương đương L = y / 2."""
        return usdc_reserve_to_depth_L(self.y)

    def apply_exogenous_price_shock(self, new_price: float) -> float:
        """Dịch chuyển dự trữ pool dọc theo đường cong x * y = k để khớp cú sốc giá ngoại sinh."""
        if new_price <= 0:
            raise ValueError("new_price must be positive.")
        k_val = self.k
        self.x = math.sqrt(k_val / float(new_price))
        self.y = math.sqrt(k_val * float(new_price))
        return self.spot_price

    def _compute_sell_eth(self, total_delta_eth: float) -> dict[str, float]:
        if total_delta_eth < 0:
            raise ValueError("total_delta_eth must be non-negative.")

        old_spot = self.spot_price
        if total_delta_eth <= 1e-12:
            return {
                "delta_eth": 0.0,
                "usdc_out": 0.0,
                "avg_exec_price": old_spot,
                "new_spot_price": old_spot,
                "price_impact_pct": 0.0,
                "slippage_pct": 0.0,
                "new_x": self.x,
                "new_y": self.y,
            }

        dx = float(total_delta_eth)
        dx_eff = dx * (1.0 - self.fee)
        k_val = self.k

        new_y = k_val / (self.x + dx_eff)
        usdc_out = self.y - new_y
        new_x = self.x + dx
        new_spot = new_y / new_x

        avg_exec_price = usdc_out / dx
        price_impact_pct = 100.0 * (1.0 - new_spot / old_spot)
        slippage_pct = 100.0 * (1.0 - avg_exec_price / old_spot)

        return {
            "delta_eth": dx,
            "usdc_out": usdc_out,
            "avg_exec_price": avg_exec_price,
            "new_spot_price": new_spot,
            "price_impact_pct": price_impact_pct,
            "slippage_pct": slippage_pct,
            "new_x": new_x,
            "new_y": new_y,
        }

    def quote_batch_sell(self, total_delta_eth: float) -> dict[str, float]:
        """Hàm đọc báo giá bán `total_delta_eth` WETH (KHÔNG làm thay đổi dự trữ pool)."""
        return self._compute_sell_eth(total_delta_eth)

    def quote_individual_sells(self, delta_eth_vec: np.ndarray) -> np.ndarray:
        """Hàm đọc vector hóa tính giá thực thi dự kiến độc lập cho từng vị thế.

        Tính avg_exec_price nếu bán riêng lẻ `delta_eth_vec[i]` vào dự trữ hiện tại
        (self.x, self.y) mà KHÔNG làm thay đổi trạng thái pool.
        """
        dx = np.asarray(delta_eth_vec, dtype=float)
        spot = self.spot_price
        dx_eff = dx * (1.0 - self.fee)
        k_val = self.k
        new_y = k_val / np.maximum(self.x + dx_eff, 1e-12)
        usdc_out = self.y - new_y
        avg_prices = np.where(dx > 1e-12, usdc_out / np.maximum(dx, 1e-12), spot)
        return avg_prices

    def execute_batch_sell(self, total_delta_eth: float) -> dict[str, float]:
        """Thực thi ĐÚNG 1 LẦN swap gộp trên pool và cập nhật dự trữ cùng giá spot mới."""
        result = self._compute_sell_eth(total_delta_eth)
        self.x = result["new_x"]
        self.y = result["new_y"]
        return result


if __name__ == "__main__":
    print("=== Hand-worked PDF Uniswap Example (x=1000 ETH, y=2,000,000 USDC, fee=0) ===")
    pool = UniswapV2Pool(usdc_reserve=2_000_000.0, initial_price=2000.0, fee=0.0)
    print(
        f"Initial: x={pool.x:.1f} ETH, y={pool.y:,.0f} USDC, TVL=${pool.tvl_usd:,.0f}, "
        f"L=${pool.equivalent_linear_depth_L:,.0f}, spot=${pool.spot_price:,.2f}"
    )
    q = pool.quote_batch_sell(10.0)
    print(
        f"Quote sell 10 ETH (no state change): usdc_out=${q['usdc_out']:,.2f}, "
        f"avg_price=${q['avg_exec_price']:,.2f}, new_spot=${q['new_spot_price']:,.2f}, "
        f"price_impact={q['price_impact_pct']:.2f}%"
    )
    res = pool.execute_batch_sell(10.0)
    print(
        f"Executed: x'={pool.x:.1f}, y'={pool.y:,.2f}, spot=${pool.spot_price:,.2f}, "
        f"k_preserved={abs(pool.k - 2e9) < 1e-3}"
    )
