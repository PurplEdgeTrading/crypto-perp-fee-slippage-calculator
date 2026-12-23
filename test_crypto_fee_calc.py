import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import crypto_fee_calc as cfc  # noqa: E402


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cfc.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestPresets(unittest.TestCase):
    def test_illustrative_presets(self):
        self.assertEqual(cfc.PRESET_FEE_RATES["maker"], Decimal("0.02"))
        self.assertEqual(cfc.PRESET_FEE_RATES["taker"], Decimal("0.05"))

    def test_preset_names_resolve(self):
        r = cfc.round_trip_costs(10000, 60000, "Maker", " taker ")
        self.assertEqual(r["entry_fee_pct"], 0.02)
        self.assertEqual(r["exit_fee_pct"], 0.05)


class TestRoundTripFees(unittest.TestCase):
    def test_taker_taker(self):
        r = cfc.round_trip_costs(10000, 60000, 0.05, 0.05)
        self.assertEqual(r["entry_fee"], 5.0)
        self.assertEqual(r["exit_fee"], 5.0)
        self.assertEqual(r["total_fees"], 10.0)
        self.assertEqual(r["total_friction"], 10.0)

    def test_maker_maker(self):
        r = cfc.round_trip_costs(10000, 60000, 0.02, 0.02)
        self.assertEqual(r["total_fees"], 4.0)

    def test_maker_entry_taker_exit(self):
        r = cfc.round_trip_costs(10000, 60000, 0.02, 0.05)
        self.assertEqual((r["entry_fee"], r["exit_fee"], r["total_fees"]), (2.0, 5.0, 7.0))

    def test_taker_entry_maker_exit(self):
        r = cfc.round_trip_costs(10000, 60000, 0.05, 0.02)
        self.assertEqual((r["entry_fee"], r["exit_fee"], r["total_fees"]), (5.0, 2.0, 7.0))

    def test_zero_fees_zero_slippage_break_even_is_entry(self):
        r = cfc.round_trip_costs(10000, 60000, 0, 0, 0, side="short")
        self.assertEqual(r["break_even_price"], 60000.0)
        self.assertEqual(r["required_move_usd"], 0.0)
        self.assertEqual(r["required_move_pct"], 0.0)

    def test_quantity(self):
        r = cfc.round_trip_costs(3000, 3000, 0.05, 0.05)
        self.assertEqual(r["quantity"], 1.0)


class TestSlippage(unittest.TestCase):
    def test_slippage_bps(self):
        r = cfc.round_trip_costs(10000, 60000, 0.05, 0.05, 2, "bps")
        self.assertEqual(r["slippage_cost"], 2.0)
        self.assertEqual(r["slippage_pct"], 0.02)
        self.assertEqual(r["total_friction"], 12.0)
        self.assertEqual(r["friction_pct_of_notional"], 0.12)

    def test_slippage_pct_equals_bps(self):
        a = cfc.round_trip_costs(25000, 2500, 0.04, 0.04, 5, "bps")
        b = cfc.round_trip_costs(25000, 2500, 0.04, 0.04, "0.05", "pct")
        self.assertEqual(a, b)

    def test_bad_slippage_unit(self):
        with self.assertRaises(ValueError):
            cfc.round_trip_costs(10000, 60000, 0.05, 0.05, 2, "ticks")


class TestBreakEven(unittest.TestCase):
    def test_long_break_even_exact(self):
        r = cfc.round_trip_costs(10000, 60000, 0.05, 0.05, 2, "bps", "long")
        expected = Decimal(60000) * Decimal("1.0007") / Decimal("0.9995")
        self.assertEqual(r["break_even_price"], float(expected.quantize(Decimal("0.00000001"))))
        self.assertEqual(r["break_even_price"], 60072.03601801)
        self.assertEqual(r["required_move_pct"], 0.12006)

    def test_short_break_even_exact(self):
        r = cfc.round_trip_costs(10000, 60000, 0.05, 0.05, 2, "bps", "short")
        self.assertEqual(r["break_even_price"], 59928.03598201)
        self.assertLess(r["break_even_price"], 60000)
        self.assertEqual(r["required_move_pct"], 0.11994)

    def test_break_even_nets_to_zero_long(self):
        # PnL at break-even must equal entry fee + exit fee on exit notional + slippage.
        n, p, fe, fx, sl = Decimal(10000), Decimal(60000), Decimal("0.0005"), Decimal("0.0005"), Decimal("0.0002")
        q = n / p
        x = p * (1 + fe + sl) / (1 - fx)
        pnl = q * (x - p) - (n * fe + q * x * fx + n * sl)
        self.assertLess(abs(pnl), Decimal("1e-20"))

    def test_break_even_nets_to_zero_short(self):
        n, p, fe, fx, sl = Decimal(5000), Decimal(2000), Decimal("0.0002"), Decimal("0.0005"), Decimal("0.0003")
        q = n / p
        x = p * (1 - fe - sl) / (1 + fx)
        pnl = q * (p - x) - (n * fe + q * x * fx + n * sl)
        self.assertLess(abs(pnl), Decimal("1e-20"))

    def test_side_aliases(self):
        self.assertEqual(cfc.round_trip_costs(1000, 10, 0, 0, side="BUY")["side"], "long")
        self.assertEqual(cfc.round_trip_costs(1000, 10, 0, 0, side=" s ")["side"], "short")


class TestLeverage(unittest.TestCase):
    def test_notional_from_margin(self):
        self.assertEqual(cfc.notional_from_margin(1000, 10), 10000.0)
        self.assertEqual(cfc.notional_from_margin("250.5", "4"), 1002.0)

    def test_fees_scale_with_leverage_not_margin(self):
        low = cfc.round_trip_costs(cfc.notional_from_margin(1000, 2), 60000, 0.05, 0.05)
        high = cfc.round_trip_costs(cfc.notional_from_margin(1000, 20), 60000, 0.05, 0.05)
        self.assertEqual(low["total_fees"], 2.0)
        self.assertEqual(high["total_fees"], 20.0)
        # break-even move in % does not depend on size
        self.assertEqual(low["required_move_pct"], high["required_move_pct"])

    def test_bad_leverage(self):
        for bad in (0, -5, "x"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    cfc.notional_from_margin(1000, bad)


class TestFunding(unittest.TestCase):
    def test_positive_rate_long_pays(self):
        r = cfc.funding_cost(10000, 0.01, 8, 7, "days", "long")
        self.assertEqual(r["intervals"], 21)
        self.assertEqual(r["funding_per_interval"], 1.0)
        self.assertEqual(r["cumulative_funding"], 21.0)
        self.assertEqual(r["flow"], "pay")
        self.assertEqual(r["payer_side"], "long")

    def test_positive_rate_short_receives(self):
        r = cfc.funding_cost(10000, 0.01, 8, 7, "days", "short")
        self.assertEqual(r["funding_per_interval"], -1.0)
        self.assertEqual(r["cumulative_funding"], -21.0)
        self.assertEqual(r["flow"], "receive")

    def test_negative_rate_short_pays(self):
        r = cfc.funding_cost(20000, -0.02, 8, 1, "days", "short")
        self.assertEqual(r["funding_per_interval"], 4.0)
        self.assertEqual(r["cumulative_funding"], 12.0)
        self.assertEqual(r["flow"], "pay")
        self.assertEqual(r["payer_side"], "short")

    def test_negative_rate_long_receives(self):
        r = cfc.funding_cost(10000, -0.005, 4, 30, "hours", "long")
        self.assertEqual(r["intervals"], 7)
        self.assertEqual(r["cumulative_funding"], -3.5)
        self.assertEqual(r["flow"], "receive")

    def test_zero_rate(self):
        r = cfc.funding_cost(10000, 0, 8, 3)
        self.assertEqual(r["cumulative_funding"], 0.0)
        self.assertEqual(r["flow"], "none")
        self.assertEqual(r["payer_side"], "none")

    def test_custom_intervals_1h_4h_8h(self):
        for hours, count in ((1, 24), (4, 6), (8, 3)):
            with self.subTest(hours=hours):
                r = cfc.funding_cost(10000, 0.01, hours, 1, "days")
                self.assertEqual(r["intervals"], count)
                self.assertEqual(r["cumulative_funding"], float(count))

    def test_partial_interval_floored(self):
        self.assertEqual(cfc.funding_cost(10000, 0.01, 8, 15, "hours")["intervals"], 1)
        self.assertEqual(cfc.funding_cost(10000, 0.01, 8, 7.99, "hours")["intervals"], 0)

    def test_annualized_equivalent(self):
        self.assertEqual(cfc.funding_cost(10000, 0.01, 8)["annualized_equivalent_pct"], 10.95)
        self.assertEqual(cfc.funding_cost(10000, 0.01, 4)["annualized_equivalent_pct"], 21.9)
        self.assertEqual(cfc.funding_cost(10000, 0.01, 1)["annualized_equivalent_pct"], 87.6)
        self.assertEqual(cfc.funding_cost(10000, -0.01, 8)["annualized_equivalent_pct"], -10.95)


class TestInvalidInputs(unittest.TestCase):
    def test_round_trip_invalid(self):
        cases = [
            dict(notional=0, entry_price=60000, entry_fee_pct=0.05, exit_fee_pct=0.05),
            dict(notional=-1, entry_price=60000, entry_fee_pct=0.05, exit_fee_pct=0.05),
            dict(notional=10000, entry_price=0, entry_fee_pct=0.05, exit_fee_pct=0.05),
            dict(notional=10000, entry_price=60000, entry_fee_pct=-0.01, exit_fee_pct=0.05),
            dict(notional=10000, entry_price=60000, entry_fee_pct=0.05, exit_fee_pct=100),
            dict(notional="abc", entry_price=60000, entry_fee_pct=0.05, exit_fee_pct=0.05),
            dict(notional="nan", entry_price=60000, entry_fee_pct=0.05, exit_fee_pct=0.05),
            dict(notional="inf", entry_price=60000, entry_fee_pct=0.05, exit_fee_pct=0.05),
            dict(notional=True, entry_price=60000, entry_fee_pct=0.05, exit_fee_pct=0.05),
            dict(notional=10000, entry_price=60000, entry_fee_pct=0.05, exit_fee_pct=0.05, slippage=-1),
            dict(notional=10000, entry_price=60000, entry_fee_pct=0.05, exit_fee_pct=0.05, side="flat"),
            dict(notional=10000, entry_price=60000, entry_fee_pct=0.05, exit_fee_pct=0.05,
                 slippage=100, slippage_unit="pct"),
            dict(notional=10000, entry_price=60000, entry_fee_pct=60, exit_fee_pct=0.05,
                 slippage=50, slippage_unit="pct", side="short"),
        ]
        for kw in cases:
            with self.subTest(kw=kw):
                with self.assertRaises(ValueError):
                    cfc.round_trip_costs(**kw)

    def test_funding_invalid(self):
        cases = [
            dict(notional=0, funding_rate_pct=0.01),
            dict(notional=10000, funding_rate_pct="x"),
            dict(notional=10000, funding_rate_pct=100),
            dict(notional=10000, funding_rate_pct=-100),
            dict(notional=10000, funding_rate_pct=0.01, interval_hours=0),
            dict(notional=10000, funding_rate_pct=0.01, interval_hours=25),
            dict(notional=10000, funding_rate_pct=0.01, duration=-1),
            dict(notional=10000, funding_rate_pct=0.01, duration_unit="weeks"),
            dict(notional=10000, funding_rate_pct=0.01, side="up"),
        ]
        for kw in cases:
            with self.subTest(kw=kw):
                with self.assertRaises(ValueError):
                    cfc.funding_cost(**kw)


class TestCli(unittest.TestCase):
    def test_cli_fees_json(self):
        code, out, _ = run_cli(["fees", "--notional", "10000", "--price", "60000",
                                "--slippage", "2", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["total_friction"], 12.0)
        self.assertEqual(data["break_even_price"], 60072.03601801)

    def test_cli_fees_margin_leverage_json(self):
        code, out, _ = run_cli(["fees", "--margin", "1000", "--leverage", "10", "--price", "60000",
                                "--entry-fee", "maker", "--exit-fee", "taker", "--side", "short", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["notional"], 10000.0)
        self.assertEqual(data["total_fees"], 7.0)
        self.assertEqual(data["side"], "short")

    def test_cli_funding_json(self):
        code, out, _ = run_cli(["funding", "--notional", "10000", "--rate", "-0.005",
                                "--interval", "4", "--duration", "30", "--unit", "hours", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["intervals"], 7)
        self.assertEqual(data["cumulative_funding"], -3.5)
        self.assertEqual(data["flow"], "receive")

    def test_cli_text_output(self):
        code, out, _ = run_cli(["funding", "--notional", "10000", "--rate", "0.01"])
        self.assertEqual(code, 0)
        self.assertIn("cumulative_funding", out)

    def test_cli_error_exit_code(self):
        code, out, err = run_cli(["fees", "--notional", "-5", "--price", "100", "--json"])
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("error:", err)

    def test_cli_margin_without_leverage(self):
        code, _, err = run_cli(["fees", "--margin", "1000", "--price", "100"])
        self.assertEqual(code, 1)
        self.assertIn("leverage", err)

    def test_cli_no_command(self):
        code, _, _ = run_cli([])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
