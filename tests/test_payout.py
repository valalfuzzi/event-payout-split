import copy
import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import payout  # noqa: E402

try:
    import PIL  # noqa: F401
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


def example(name="workshop.json"):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def simple(**overrides):
    data = {
        "event": "Test",
        "currency": {"code": "USD", "symbol": "$", "decimals": 2},
        "hosts": [{"name": "Ana", "share": 50}, {"name": "Bea", "share": 50}],
        "tickets": [{"label": "Ticket", "price": "10.00", "quantity": 10}],
        "fees": [],
        "costs": [],
    }
    data.update(overrides)
    return data


class TestWorkshopExample(unittest.TestCase):
    def setUp(self):
        self.p = payout.calculate(example())

    def test_totals(self):
        self.assertEqual(self.p.gross, 70000)
        self.assertEqual(self.p.fees, 3100 + 2398)
        self.assertEqual(self.p.costs, 29955)
        self.assertEqual(self.p.profit, 34547)

    def test_payouts(self):
        self.assertEqual(self.p.payouts, {"Ana": 19584, "Bea": 28364, "Cleo": 16554})

    def test_every_cent_accounted_for(self):
        self.assertEqual(sum(self.p.payouts.values()) + self.p.fees, self.p.gross)
        self.assertEqual(sum(self.p.balances.values()), 0)

    def test_transfers(self):
        self.assertEqual(self.p.transfers, [("Ana", "Bea", 20364), ("Ana", "Cleo", 16554)])

    def test_cop_example_has_no_decimals(self):
        p = payout.calculate(example("workshop-cop.json"))
        self.assertEqual(p.gross, 665000)
        self.assertEqual(p.fees, 23275)
        self.assertEqual(sum(p.payouts.values()), p.gross - p.fees)
        self.assertEqual(p.currency.fmt(p.gross), "$665.000")


class TestRounding(unittest.TestCase):
    def test_split_adds_up_exactly(self):
        for total in (0, 1, 2, 99, 100, 101, 34547, 999999):
            for shares in ([50, 50], [33, 33, 34], ["33.33", "33.33", "33.34"], [100], [70, 30, 0]):
                parts = payout.split_by_shares(total, [Decimal(str(s)) for s in shares])
                self.assertEqual(sum(parts), total, (total, shares))

    def test_leftover_cent_goes_to_largest_remainder(self):
        self.assertEqual(payout.split_by_shares(34547, [Decimal(50), Decimal(30), Decimal(20)]),
                         [17274, 10364, 6909])

    def test_tie_goes_to_first_host(self):
        self.assertEqual(payout.split_by_shares(1, [Decimal(50), Decimal(50)]), [1, 0])

    def test_loss_is_split_too(self):
        parts = payout.split_by_shares(-101, [Decimal(50), Decimal(50)])
        self.assertEqual(parts, [-51, -50])

    def test_percent_fee_rounds_half_up(self):
        # 2.5% of $1.00 = 2.5 cents -> 3 cents
        p = payout.calculate(simple(
            tickets=[{"label": "T", "price": "1.00", "quantity": 1}],
            fees=[{"label": "Fee", "percent": "2.5"}]))
        self.assertEqual(p.fees, 3)

    def test_too_many_decimals_rejected(self):
        with self.assertRaises(payout.PayoutError):
            payout.calculate(simple(tickets=[{"label": "T", "price": "10.005", "quantity": 1}]))

    def test_zero_decimal_currency(self):
        cur = payout.Currency(code="COP", decimals=0, thousands_sep=".")
        self.assertEqual(cur.to_minor(144000), 144000)
        self.assertEqual(cur.fmt(-1234567, sign=True), "-$1.234.567")
        with self.assertRaises(payout.PayoutError):
            cur.to_minor("100.5")


class TestFees(unittest.TestCase):
    def test_percent_plus_per_ticket_plus_fixed(self):
        p = payout.calculate(simple(fees=[
            {"label": "Card", "percent": "2.9", "per_ticket": "0.30", "fixed": "1.00"}]))
        # 2.9% of $100 = $2.90, 10 x $0.30 = $3.00, fixed $1.00
        self.assertEqual(p.fees, 690)
        self.assertEqual(p.held["Ana"], 10000 - 690)

    def test_fee_only_on_tickets_that_person_collected(self):
        p = payout.calculate(simple(
            tickets=[{"label": "Online", "price": "10.00", "quantity": 10},
                     {"label": "Cash", "price": "10.00", "quantity": 5, "collected_by": "Bea"}],
            fees=[{"label": "Platform", "percent": 10}]))
        self.assertEqual(p.fees, 1000)
        self.assertEqual(p.held, {"Ana": 9000, "Bea": 5000})

    def test_applies_to_named_ticket_lines(self):
        p = payout.calculate(simple(
            tickets=[{"label": "A", "price": "10.00", "quantity": 1},
                     {"label": "B", "price": "20.00", "quantity": 1}],
            fees=[{"label": "Fee", "percent": 10, "applies_to": ["B"]}]))
        self.assertEqual(p.fees, 200)

    def test_unknown_ticket_line_in_applies_to(self):
        with self.assertRaises(payout.PayoutError):
            payout.calculate(simple(fees=[{"label": "Fee", "percent": 1, "applies_to": ["Nope"]}]))


class TestEdgeCases(unittest.TestCase):
    def test_zero_income(self):
        p = payout.calculate(simple(tickets=[]))
        self.assertEqual(p.gross, 0)
        self.assertEqual(p.payouts, {"Ana": 0, "Bea": 0})
        self.assertEqual(p.transfers, [])

    def test_zero_income_with_a_cost_shares_the_loss(self):
        p = payout.calculate(simple(tickets=[], costs=[
            {"label": "Venue", "amount": "50.00", "paid_by": "Bea"}]))
        self.assertEqual(p.profit, -5000)
        self.assertEqual(p.payouts, {"Ana": -2500, "Bea": 2500})
        self.assertEqual(p.transfers, [("Ana", "Bea", 2500)])

    def test_host_with_zero_percent_still_gets_costs_back(self):
        p = payout.calculate(simple(
            hosts=[{"name": "Ana", "share": 100}, {"name": "Bea", "share": 0}],
            costs=[{"label": "Snacks", "amount": "12.00", "paid_by": "Bea"}]))
        self.assertEqual(p.payouts, {"Ana": 10000 - 1200, "Bea": 1200})
        self.assertEqual(p.transfers, [("Ana", "Bea", 1200)])

    def test_single_host(self):
        p = payout.calculate(simple(hosts=[{"name": "Ana", "share": 100}]))
        self.assertEqual(p.payouts, {"Ana": 10000})
        self.assertEqual(p.transfers, [])

    def test_shares_must_add_up_to_100(self):
        with self.assertRaises(payout.PayoutError):
            payout.calculate(simple(hosts=[{"name": "Ana", "share": 50}, {"name": "Bea", "share": 40}]))

    def test_unknown_host(self):
        with self.assertRaises(payout.PayoutError):
            payout.calculate(simple(costs=[{"label": "X", "amount": "1.00", "paid_by": "Zoe"}]))

    def test_duplicate_hosts(self):
        with self.assertRaises(payout.PayoutError):
            payout.calculate(simple(hosts=[{"name": "Ana", "share": 50}, {"name": "Ana", "share": 50}]))

    def test_negative_cost_rejected(self):
        with self.assertRaises(payout.PayoutError):
            payout.calculate(simple(costs=[{"label": "X", "amount": "-1.00", "paid_by": "Ana"}]))

    def test_input_is_not_modified(self):
        data = example()
        before = copy.deepcopy(data)
        payout.calculate(data)
        self.assertEqual(data, before)


class TestOutput(unittest.TestCase):
    def test_text_report(self):
        text = payout.text_report(payout.calculate(example()))
        self.assertIn("Ana sends Bea $203.64", text)
        self.assertIn("OK", text)

    def test_cli_error_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps(simple(hosts=[{"name": "Ana", "share": 10}])))
            self.assertEqual(payout.main([str(bad)]), 1)

    @unittest.skipUnless(HAS_PIL, "Pillow not installed")
    def test_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = payout.draw_png(payout.calculate(example()), Path(tmp) / "t.png")
            from PIL import Image
            with Image.open(out) as img:
                self.assertEqual(img.width, 1400)
                self.assertGreater(img.height, 600)

    @unittest.skipIf(HAS_PIL, "Pillow is installed")
    def test_png_without_pillow_gives_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(payout.PayoutError) as ctx:
                payout.draw_png(payout.calculate(example()), Path(tmp) / "t.png")
            self.assertIn("pip install pillow", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
