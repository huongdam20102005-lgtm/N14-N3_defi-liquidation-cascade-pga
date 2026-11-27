// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title SimpleAaveLiquidation
 * @notice Hợp đồng thông minh minh họa cơ chế kiểm tra Health Factor kiểu Aave,
 *         giới hạn Close Factor và Fixed Liquidation Bonus ngay trên chuỗi.
 *
 * TUYÊN BỐ MIỄN TRỪ:
 *  1. CHỈ là hợp đồng minh họa cơ chế vay và thanh lý (phục vụ mục đích học thuật).
 *  2. Sử dụng giá WETH giả lập qua `setMockEthPrice()` thay cho Oracle Chainlink thực tế.
 *  3. KHÔNG phải bản sao hay triển khai trực tiếp của giao thức Aave V3.
 *  4. Chỉ dùng số dư hạch toán giả lập nội bộ — KHÔNG sử dụng tài sản thật hay ERC20.
 */
contract SimpleAaveLiquidation {
    uint256 public constant BPS_DIVISOR = 10_000;
    uint256 public constant WAD = 1e18;

    // Baseline reference parameters (Aave V3 WETH/USDC reference values)
    uint256 public constant LTV_BPS = 8_050;                   // 80.5%
    uint256 public constant LIQUIDATION_THRESHOLD_BPS = 8_300; // 83.0%
    uint256 public constant LIQUIDATION_BONUS_BPS = 500;       // 5.0%
    uint256 public constant CLOSE_FACTOR_NORMAL_BPS = 5_000;   // 50.0%
    uint256 public constant CLOSE_FACTOR_CRITICAL_BPS = 10_000;// 100.0%
    uint256 public constant HF_CRITICAL_WAD = 0.95e18;         // 0.95

    address public immutable owner;
    uint256 public mockEthPriceUsd; // Whole USD per WETH (e.g., 2000)

    struct Position {
        uint256 collateralEthWad; // Mock WETH collateral scaled by 1e18
        uint256 debtUsdWad;       // Mock USDC debt scaled by 1e18
    }

    mapping(address => Position) public positions;

    event MockPriceUpdated(uint256 oldPriceUsd, uint256 newPriceUsd);
    event PositionUpdated(address indexed borrower, uint256 collateralEthWad, uint256 debtUsdWad);
    event Liquidated(
        address indexed borrower,
        address indexed liquidator,
        uint256 debtRepaidUsdWad,
        uint256 collateralSeizedEthWad,
        uint256 postHealthFactorWad
    );

    constructor(uint256 initialMockEthPriceUsd) {
        require(initialMockEthPriceUsd > 0, "Invalid initial price");
        owner = msg.sender;
        mockEthPriceUsd = initialMockEthPriceUsd;
    }

    /// @notice Cập nhật giá ETH giả lập (thay thế Oracle cho mục đích minh họa).
    function setMockEthPrice(uint256 newPriceUsd) external {
        require(msg.sender == owner, "Only owner");
        require(newPriceUsd > 0, "Price must be positive");
        emit MockPriceUpdated(mockEthPriceUsd, newPriceUsd);
        mockEthPriceUsd = newPriceUsd;
    }

    /// @notice Tạo hoặc chỉnh vị thế vay USDC thế chấp WETH giả lập (không dùng token thật).
    function setMockPosition(uint256 collateralEthWad, uint256 debtUsdWad) external {
        uint256 maxBorrowWad = (collateralEthWad * mockEthPriceUsd * LTV_BPS) / BPS_DIVISOR;
        require(debtUsdWad <= maxBorrowWad, "Exceeds max LTV");
        positions[msg.sender] = Position({
            collateralEthWad: collateralEthWad,
            debtUsdWad: debtUsdWad
        });
        emit PositionUpdated(msg.sender, collateralEthWad, debtUsdWad);
    }

    /// @notice Tính Health Factor chuẩn hóa 1e18 (HF < 1e18 thì đủ điều kiện thanh lý).
    function getHealthFactor(address borrower) public view returns (uint256) {
        Position memory pos = positions[borrower];
        if (pos.debtUsdWad == 0) return type(uint256).max;
        uint256 adjustedCollUsdWad =
            (pos.collateralEthWad * mockEthPriceUsd * LIQUIDATION_THRESHOLD_BPS) / BPS_DIVISOR;
        return (adjustedCollUsdWad * WAD) / pos.debtUsdWad;
    }

    /// @notice Thực thi thanh lý minh họa với phần thưởng cố định khi HF < 1.0.
    function liquidate(address borrower, uint256 debtToCoverUsdWad) external {
        require(debtToCoverUsdWad > 0, "Zero cover");
        uint256 hf = getHealthFactor(borrower);
        require(hf < WAD, "Position is healthy (HF >= 1)");

        Position storage pos = positions[borrower];
        uint256 closeBps = hf < HF_CRITICAL_WAD
            ? CLOSE_FACTOR_CRITICAL_BPS
            : CLOSE_FACTOR_NORMAL_BPS;
        uint256 maxRepayWad = (pos.debtUsdWad * closeBps) / BPS_DIVISOR;
        uint256 actualRepayWad = debtToCoverUsdWad > maxRepayWad ? maxRepayWad : debtToCoverUsdWad;

        uint256 seizedEthWad = (actualRepayWad * (BPS_DIVISOR + LIQUIDATION_BONUS_BPS))
            / (BPS_DIVISOR * mockEthPriceUsd);

        if (seizedEthWad > pos.collateralEthWad) {
            seizedEthWad = pos.collateralEthWad;
            actualRepayWad = (seizedEthWad * mockEthPriceUsd * BPS_DIVISOR)
                / (BPS_DIVISOR + LIQUIDATION_BONUS_BPS);
        }

        pos.collateralEthWad -= seizedEthWad;
        pos.debtUsdWad -= actualRepayWad;

        emit Liquidated(
            borrower,
            msg.sender,
            actualRepayWad,
            seizedEthWad,
            getHealthFactor(borrower)
        );
    }
}
