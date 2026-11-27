# Đánh giá Triển khai trên Blockchain (Yêu cầu 5) & Hướng dẫn Demo Solidity

## 1. Giải thích vì sao KHÔNG triển khai toàn bộ mô hình nghiên cứu lên Blockchain

Theo Yêu cầu 5 của đề tài (*"Triển khai trên Blockchain — Giải thích nếu không phù hợp"*), nhóm lựa chọn **mô phỏng Off-chain bằng Python + Streamlit** làm công cụ nghiên cứu chính và **chỉ triển khai một Smart Contract minh họa nhỏ** trên Testnet vì 3 lý do kỹ thuật sau:

1. **Cuộc đua Priority Gas Auction (PGA) diễn ra ngoài chuỗi (Off-chain trong Mempool):**
   Hành vi chiến lược của các Liquidator khi gửi và thay thế giao dịch với phí ưu tiên cao hơn diễn ra ở tầng mạng P2P/Mempool *trước* khi validator đóng gói block. Hợp đồng thông minh (Smart Contract) trên EVM chỉ quan sát được trạng thái sau khi block đã xác nhận, nên không thể tự mô phỏng động lực học đấu giá PGA hay nghiệm cân bằng SPE ở tầng on-chain.
2. **Giới hạn tính toán & Gas của EVM:**
   Thực nghiệm K1–K6 yêu cầu khởi tạo 2,000 vị thế vay, chạy hàng chục vòng lặp Cascade kết hợp hoán đổi AMM và giải Monte Carlo qua 20 random seeds (~840 lượt mô phỏng). Thực thi khối lượng tính toán này trên EVM sẽ vượt trần *block gas limit* và tốn chi phí bất khả thi.
3. **Tính tái lập và kiểm soát biến ngoại sinh (Reproducibility):**
   Trên mạng Blockchain thật (kể cả Testnet như Sepolia), độ nghẽn mạng và lưu lượng Mempool biến động liên tục theo thời gian thực; không thể giữ cố định môi trường để so sánh công bằng các kịch bản K1–K6 hay kiểm chứng độ nhạy theo từng tham số.

---

## 2. Tuyên bố miễn trừ bắt buộc cho `SimpleAaveLiquidation.sol`

Khi sử dụng hợp đồng `SimpleAaveLiquidation.sol` cho phần minh họa cơ chế on-chain, cần ghi rõ **4 điểm lưu ý sau**:

1. **Đây là Smart Contract minh họa cơ chế cho vay và thanh lý cơ bản** (phục vụ mục đích học thuật).
2. **Giá WETH được giả lập thông qua hàm `setMockEthPrice()`** bởi chủ hợp đồng (không kết nối Oracle Chainlink thực tế).
3. **Không phải bản sao hay triển khai trực tiếp của giao thức Aave V3** (đã lược bỏ Pool lãi suất, aToken, Flash Loan, E-Mode và cơ chế quản trị).
4. **Không sử dụng tài sản thật hay token ERC-20 có giá trị trong giao dịch demo** (mọi số dư `collateralEthWad` và `debtUsdWad` là số liệu hạch toán giả lập).

---

## 3. Hướng dẫn biên dịch & Demo nhanh trên Remix IDE / Sepolia Testnet

1. Mở [Remix IDE](https://remix.ethereum.org), tạo file `SimpleAaveLiquidation.sol` và dán mã nguồn trong thư mục `contracts/`.
2. Chọn trình biên dịch **Solidity `0.8.20+`**, bấm **Compile**.
3. Chuyển sang tab **Deploy & Run Transactions**:
   - Chọn môi trường **Remix VM** (để chạy cục bộ tức thì) hoặc **Injected Provider - MetaMask (Sepolia Testnet)**.
   - Nhập tham số constructor `initialMockEthPriceUsd = 2000` và bấm **Deploy**.
4. Tái hiện ví dụ tính tay trong báo cáo (`10 WETH`, `12,000 USDC`):
   - Gọi `setMockPosition`:
     - `collateralEthWad = 10000000000000000000` ($10 \times 10^{18}$)
     - `debtUsdWad = 12000000000000000000000` ($12000 \times 10^{18}$)
   - Gọi `getHealthFactor(borrower)` $\rightarrow$ trả về `1383333333333333333` ($\text{HF} \approx 1.383$ với $LT = 83\%$).
   - Gọi `setMockEthPrice(1400)` để giả lập cú sốc giá giảm $30\%$.
   - Gọi `getHealthFactor(borrower)` $\rightarrow$ trả về `968333333333333333` ($\text{HF} \approx 0.968 < 1.0$).
   - Đổi sang tài khoản thứ 2 (đóng vai Liquidator), gọi `liquidate(borrower, 6000000000000000000000)` ($6000 \times 10^{18}$) $\rightarrow$ quan sát sự kiện `Liquidated` thu về `4.5 ETH` (tương ứng Bonus 5%) và $\text{HF}$ sau thanh lý hồi phục lên `1.065`.
