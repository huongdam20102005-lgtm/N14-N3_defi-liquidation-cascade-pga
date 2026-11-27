# Mô hình hóa Sự lây nhiễm Rủi ro Thanh lý & Cạnh tranh Liquidator trong DeFi Lending

**Đề tài:** *Game-Theoretic Modeling of Liquidation Cascades and Systemic Contagion in DeFi Lending Protocols*  
**Trường hợp nghiên cứu:** Giao thức **Aave V3** (cặp tài sản **WETH / USDC**) kết nối thanh khoản **Uniswap V2 ($x \cdot y = k$)**

---

## 1. Giới thiệu bài toán
Trong các giao thức cho vay phi tập trung kiểu Aave V3 hoặc Compound, cơ chế **Fixed Liquidation Bonus (5%)** giúp tạo động lực cho các bot (**Liquidator**) xử lý các khoản vay mất an toàn (`Health Factor < 1`). Tuy nhiên, khi giá tài sản thế chấp (WETH) sụt giảm đột ngột và mạng lưới bị nghẽn, cơ chế này kích hoạt đồng thời hai rủi ro:
1. **Cạnh tranh đấu giá phí gas (`Priority Gas Auction - PGA`):** Nhiều bot cùng tranh giành quyền thực thi trước trong Mempool, đốt phần lớn phần thưởng thành phí gas và làm tăng tắc nghẽn mạng.
2. **Bán tháo dây chuyền (`Liquidation Cascade`) & Lây nhiễm hệ thống (`Systemic Contagion`):** Bot bán tháo WETH thu được lên sàn DEX (Uniswap) gây trượt giá, kéo thêm nhiều vị thế khác rơi xuống `HF < 1`, dẫn tới nợ không bảo đảm đe dọa người gửi tiền (Suppliers) và các giao thức dùng chung tài sản thế chấp.

---

## 2. Phương pháp mô hình hóa & Quy trình 7 bước nhân quả

Dự án kết hợp **Mô hình Trò chơi Bất hợp tác (Dynamic Non-cooperative Game Theory)** và **Mô phỏng Dựa trên Tác nhân Monte Carlo (Agent-Based Simulation)** qua 2 lớp:

1. **Lọc vị thế (`HF < 1`)** tại giá hiện hành với tham số tham chiếu Aave V3 (`LTV = 80.5%`, `LT = 83%`, `Close Factor = 50%` hoặc Dual Close `100%` khi `HF < 0.95`, `Fixed Bonus = 5%`).
2. **Ước tính lợi nhuận trước giao dịch (`V_ex_ante`):** Đọc báo giá độc lập trên Uniswap (`quote_individual_sells`, không đổi trạng thái pool) sau khi trừ phí gas nền theo mức độ nghẽn mạng `G_base(t)`.
3. **Chạy đấu giá PGA / SPE trong Mempool:** Giải mô hình đấu giá tuần tự 2 bot bằng *Backward Induction* (`g_A* = V - δ`) và tách bạch hai mô hình $N$ bot:
   - **Model 2A (Lý thuyết All-Pay đối xứng):** Tổng gas bid kỳ vọng nhảy bậc bằng đúng $V$ với mọi $N \ge 2$.
   - **Model 2B (PGA thực tế):** Bot có chi phí vận hành dị biệt $c_i$ và chịu `Revert Gas` (`G_fail`) khi giao dịch thua bị hủy ngang.
4. **Cập nhật trạng thái On-chain:** Chỉ trừ đồng thời $(C_i, D_i)$ cho các vị thế thắng đấu giá (`won_mask`); các vị thế bị bỏ qua ghi nhận vào `skipped_positions`.
5. **Gom tổng lượng WETH thực sự tịch thu ($\Delta X_t$).**
6. **Swap gộp 1 lần duy nhất** trên pool Uniswap V2 ($x \cdot y = k$, quy ước dự trữ USDC $y = 2L$, $\text{TVL} = 2y$) để xác định giá thực thi trung bình $\bar{P}_t$ và giá mới $P_{t+1}$.
7. **Chốt lợi nhuận thực nhận (`PnL_ex_post`)** từ $\bar{P}_t$ (không tính trùng trượt giá và không cộng trùng 3 loại gas $G_{\text{base}}, g_{\text{win}}, G_{\text{fail}}$), rồi lặp sang vòng tiếp theo.

Cuối mô phỏng, hệ thống tách bạch rõ 3 tầng nợ: `Unliquidated Debt` (`HF < 1` còn tồn), `Residual Unbacked Debt` ($\sum \max(0, D_i - C_i P_{\text{final}})$), và `Realized Zero-Collateral Deficit` ($C_i = 0, D_i > 0$).

---

## 3. Tóm tắt kết quả thực nghiệm (2,000 vị thế × 20 seeds)

- **K1 (Độ nhạy thanh khoản – H1):** Dưới ngưỡng $L = 100\text{M USD}$ ($y = 200\text{M}$), mức khuếch đại tăng phi tuyến từ `1.96x` lên tới **`6.08x`** tại $L = 20\text{M USD}$ (giá sập `60.78%` từ cú sốc `-10%`), tạo **`7.26M USD` Residual Unbacked Debt**.
- **K2 (Độ nhạy Bonus – H2):** Tăng Bonus quá cao (`15%`) không giải quyết được nợ tồn mà kích hoạt xả hàng ồ ạt (`1,029` vụ), đẩy `Residual Unbacked Debt` lên **`1.246M USD`** (gấp **83 lần** so với mức chuẩn `5%`).
- **K3 & K5 (Giải pháp thiết kế & Đánh đổi):**
  - **Giảm Close Factor xuống `25%`:** Kìm sụt giá tốt nhất (`27.08%` vs `39.64%` Baseline ở cú sốc `-15%`) và giảm **77.4%** `Residual Unbacked Debt` (`0.278M` vs `1.231M USD`).
  - **Reverse Dutch Auction:** Triệt tiêu **100% Excess Gas PGA về `0 USD`** và dọn `Unliquidated Debt` thấp nhất (`10.75M USD`), nhưng vẫn cần kết hợp với Close Factor thấp để hạn chế trượt giá trên bể mỏng.
- **K4 (Cạnh tranh PGA – H3):** Trong Model 2B, tổng gas đốt tăng đơn điệu theo $N$ (đạt **`459.3k USD`** tại $N = 10$) và xuất hiện hiệu ứng *Winner's Curse* khiến `PnL` thực tế trung bình của bot bị âm khi nhiều bot xả cùng block.
- **K6 (Stress Test cực đoan giả định `-40%`, Gas `10x`):** Thanh lý đóng băng gần như ngay lập tức (`3.54M – 3.81M USD` Residual Unbacked Debt), khẳng định sự cần thiết của **Quỹ bảo hiểm dự trữ (Safety Module)**.

---

## 4. Triển khai trên Blockchain
- **Không triển khai toàn bộ mô phỏng lên Blockchain** vì: *(1)* Cuộc đua PGA diễn ra off-chain tại Mempool nên Smart Contract không quan sát được; *(2)* Giới hạn gas/vòng lặp của EVM cho 2,000 vị thế × 20 seeds; *(3)* Không kiểm soát được biến ngoại sinh trên mạng thật để so sánh kịch bản.
- Nhóm triển khai **1 Smart Contract minh họa** ([contracts/SimpleAaveLiquidation.sol](contracts/SimpleAaveLiquidation.sol)) trên Remix / Sepolia Testnet sử dụng giá giả lập `setMockEthPrice()` (không dùng tài sản thật, không phải bản sao Aave V3) để trình diễn cơ chế `HF < 1` và thanh lý on-chain. Xem chi tiết tại [contracts/DEPLOY_AND_RATIONALE.md](contracts/DEPLOY_AND_RATIONALE.md).

---

## 5. Cấu trúc thư mục & Hướng dẫn chạy

```text
defi-liquidation-cascade-pga/
├── README.md
├── requirements.txt
├── main.py                         # Chạy trọn bộ kịch bản K1–K6 (20 seeds) & xuất CSV/PNG
├── app.py                          # Dashboard tương tác Streamlit (4 Tab)
├── src/
│   ├── config.py                   # Tham số tham chiếu Aave V3, quy ước L = y/2, TVL = 2y
│   ├── lending_pool.py             # Sinh vị thế, HF, Close Factor, cập nhật C/D & 3 tầng nợ
│   ├── amm_market.py               # Pool Uniswap V2 (x·y = k): quote đọc & swap gộp 1 lần
│   ├── pga_game.py                 # SPE 2 bot, All-Pay (2A), PGA thực tế (2B), Dutch Auction
│   ├── cascade_simulator.py        # Bộ máy mô phỏng 7 bước ghép Lớp 1 + Lớp 2
│   ├── experiments.py              # Chạy Monte Carlo 20 seeds (K1–K6)
│   ├── visualize.py                # Xuất 6 biểu đồ PNG chuẩn (300 DPI)
│   └── draw_mechanism_diagram.py   # Vẽ sơ đồ cơ chế 7 bước (fig0)
├── contracts/
│   ├── SimpleAaveLiquidation.sol   # Smart contract Solidity minh họa cơ chế on-chain
│   └── DEPLOY_AND_RATIONALE.md     # Giải thích triển khai Blockchain & hướng dẫn Remix/Sepolia
├── tests/
│   └── test_models.py              # Kiểm thử đơn vị bất biến toán học & nhân quả
└── results/
    ├── tables/                     # 7 bảng CSV (Mean ± Std qua 20 seeds)
    └── figures/                    # Sơ đồ fig0, 6 biểu đồ gốc & thư mục annotated/
```

```bash
# 1. Cài đặt thư viện
pip install -r requirements.txt

# 2. Chạy kiểm thử đơn vị (7/7 test bất biến toán học & nhân quả)
python -m unittest discover -s tests -v

# 3. Chạy toàn bộ thí nghiệm Monte Carlo K1–K6 (xuất CSV & PNG)
python main.py

# 4. Vẽ sơ đồ cơ chế 7 bước (tùy chọn)
python -m src.draw_mechanism_diagram

# 5. Khởi chạy Dashboard Demo tương tác Streamlit
python -m streamlit run app.py
```
