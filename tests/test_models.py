"""Kiểm thử đơn vị xác minh các bất biến toán học cốt lõi, kế toán gas và thứ tự nhân quả."""

from __future__ import annotations

import unittest

import numpy as np

from src.amm_market import UniswapV2Pool
from src.cascade_simulator import run_cascade_simulation
from src.lending_pool import (
    apply_liquidation_update,
    compute_health_factor,
    compute_liquidation_proposal,
    evaluate_terminal_debt_states,
    generate_positions,
)
from src.pga_game import (
    simulate_realistic_n_bot_pga,
    simulate_theoretical_all_pay_pga,
    solve_sequential_two_bot_spe,
)


class TestModels(unittest.TestCase):
    def test_hand_worked_lending_example_and_collateral_cap(self) -> None:
        c = np.array([10.0])
        d = np.array([12000.0])
        part = np.array([False])
        lt = 0.825

        self.assertAlmostEqual(compute_health_factor(c, d, 2000.0, lt)[0], 1.375, places=6)

        prop = compute_liquidation_proposal(c, d, price=1400.0, lt=lt, bonus=0.05, close_factor=0.50)
        self.assertAlmostEqual(prop["hf"][0], 0.9625, places=6)
        self.assertTrue(prop["eligible_mask"][0])
        self.assertAlmostEqual(prop["repay_usd"][0], 6000.0, places=6)
        self.assertAlmostEqual(prop["seized_eth"][0], 4.5, places=6)

        c2, d2, part2 = apply_liquidation_update(
            c, d, part, prop["eligible_mask"], prop["repay_usd"], prop["seized_eth"]
        )
        self.assertAlmostEqual(c2[0], 5.5, places=6)
        self.assertAlmostEqual(d2[0], 6000.0, places=6)
        self.assertTrue(part2[0])
        self.assertAlmostEqual(compute_health_factor(c2, d2, 1400.0, lt)[0], 1.05875, places=5)

        # Chặn trần thế chấp: khoản vay âm sâu phải giới hạn ETH tịch thu ở mức C và quy đổi lại nợ trả tương ứng
        prop_cap = compute_liquidation_proposal(
            np.array([1.0]), np.array([5000.0]), price=1000.0, lt=0.83, bonus=0.05, close_factor=1.0
        )
        self.assertAlmostEqual(prop_cap["seized_eth"][0], 1.0, places=9)
        self.assertAlmostEqual(prop_cap["repay_usd"][0], 1000.0 / 1.05, places=6)

    def test_uniswap_v2_invariant_and_read_only_quotes(self) -> None:
        pool = UniswapV2Pool(usdc_reserve=2_000_000.0, initial_price=2000.0, fee=0.0)
        k_init = pool.k

        q_batch = pool.quote_batch_sell(10.0)
        q_ind = pool.quote_individual_sells(np.array([10.0, 0.0]))
        # Hàm quote KHÔNG được làm thay đổi dự trữ pool
        self.assertEqual(pool.x, 1000.0)
        self.assertEqual(pool.y, 2_000_000.0)
        self.assertAlmostEqual(q_ind[0], q_batch["avg_exec_price"], places=6)
        self.assertAlmostEqual(q_ind[1], 2000.0, places=6)

        res = pool.execute_batch_sell(10.0)
        self.assertAlmostEqual(res["usdc_out"], 2_000_000.0 - 2e9 / 1010.0, places=4)
        self.assertAlmostEqual(res["new_spot_price"], 2000.0 * (1000.0 / 1010.0) ** 2, places=4)
        self.assertAlmostEqual(pool.k, k_init, places=2)

    def test_two_bot_sequential_spe(self) -> None:
        spe = solve_sequential_two_bot_spe(V=100.0, delta=5.0)
        self.assertAlmostEqual(spe["g_a_star"], 95.0, places=6)
        self.assertFalse(spe["b_enters"])
        self.assertAlmostEqual(spe["payoff_a"], 5.0, places=6)
        self.assertAlmostEqual(spe["payoff_b"], 0.0, places=6)

    def test_theoretical_all_pay_expected_burn_invariant(self) -> None:
        rng = np.random.default_rng(123)
        V = 200.0
        for n in (2, 8):
            burns = [simulate_theoretical_all_pay_pga(V, n, rng)["total_pga_excess_gas_usd"] for _ in range(4000)]
            self.assertAlmostEqual(float(np.mean(burns)), V, delta=12.0)

    def test_realistic_pga_skip_and_non_overlapping_gas(self) -> None:
        rng = np.random.default_rng(7)
        # Nếu chi phí riêng tối thiểu vượt quá V_ex_ante, không bot nào tham gia -> bỏ qua (skipped)
        res_skip = simulate_realistic_n_bot_pga(
            V_ex_ante=10.0, n_bots=5, rng=rng, cost_low=20.0, cost_high=50.0, revert_gas_usd=10.0
        )
        self.assertFalse(res_skip["executed"])
        self.assertEqual(res_skip["total_pga_excess_gas_usd"], 0.0)

        # Khi có m >= 2 bot vào lệnh, excess gas == winner_priority_bid + loser_revert_gas (không gồm G_base)
        res_win = simulate_realistic_n_bot_pga(
            V_ex_ante=500.0, n_bots=4, rng=rng, cost_low=5.0, cost_high=20.0, revert_gas_usd=10.0
        )
        self.assertTrue(res_win["executed"])
        self.assertEqual(res_win["n_entrants"], 4)
        self.assertAlmostEqual(
            res_win["total_pga_excess_gas_usd"],
            res_win["winner_priority_bid"] + res_win["loser_revert_gas_usd"],
            places=8,
        )
        self.assertAlmostEqual(res_win["loser_revert_gas_usd"], 30.0, places=8)

    def test_cascade_causality_and_terminal_debt_separation(self) -> None:
        pos = generate_positions(n_positions=500, p0=2000.0, lt=0.83, seed=42)

        # Phí gas nền cực cao buộc toàn bộ vị thế bị bỏ qua -> KHÔNG cập nhật C/D và KHÔNG swap AMM
        s_halt, log_halt = run_cascade_simulation(
            pos, shock=-0.15, depth_L=60e6, base_gas_usd=1e6, n_bots=5, seed=42
        )
        self.assertEqual(s_halt["rounds"], 0)
        self.assertEqual(s_halt["total_liquidations"], 0)
        self.assertEqual(s_halt["partially_liquidated_count"], 0)
        self.assertGreater(s_halt["unliquidated_debt_musd"], 0.0)
        self.assertAlmostEqual(s_halt["final_price"], 2000.0 * 0.85, places=6)
        self.assertEqual(len(log_halt), 2)  # round 0 + halted round 1

        # Deterministic reproducibility & exact gas accounting identity
        s1, _ = run_cascade_simulation(pos, shock=-0.12, depth_L=50e6, base_gas_usd=25.0, n_bots=5, seed=99)
        s2, _ = run_cascade_simulation(pos, shock=-0.12, depth_L=50e6, base_gas_usd=25.0, n_bots=5, seed=99)
        self.assertEqual(s1["final_price"], s2["final_price"])
        self.assertEqual(s1["total_liquidations"], s2["total_liquidations"])
        self.assertAlmostEqual(
            s1["total_pga_excess_gas_burned_usd"],
            s1["winner_priority_bids_usd"] + s1["loser_pga_or_revert_gas_usd"],
            places=6,
        )

    def test_terminal_debt_evaluation_distinguishes_zero_coll_vs_unbacked(self) -> None:
        c = np.array([0.0, 2.0, 10.0])
        d = np.array([500.0, 3000.0, 5000.0])
        part = np.array([True, False, False])
        term = evaluate_terminal_debt_states(c, d, final_price=1000.0, lt=0.83, partially_liquidated_mask=part)
        # Pos 0: C=0, D=500 -> zero-collateral deficit = 500, residual unbacked = 500, HF = 0 < 1
        # Pos 1: C*P=2000, D=3000 -> residual unbacked = 1000, HF = 2000*0.83/3000 < 1
        # Pos 2: C*P=10000, D=5000 -> healthy
        self.assertAlmostEqual(term["realized_zero_collateral_deficit_usd"], 500.0, places=6)
        self.assertAlmostEqual(term["residual_unbacked_debt_usd"], 1500.0, places=6)
        self.assertAlmostEqual(term["unliquidated_debt_usd"], 3500.0, places=6)
        self.assertEqual(term["partially_liquidated_count"], 1)


if __name__ == "__main__":
    unittest.main()
