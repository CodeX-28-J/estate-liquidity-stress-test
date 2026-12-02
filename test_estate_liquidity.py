"""Checks that can fail.  Run:  python -m unittest -v"""

import unittest
from dataclasses import replace
from decimal import Decimal

from estate_liquidity import (
    SAMPLE_FAMILY,
    Estate,
    Property,
    assess,
    draw_shocks,
    forced_discount,
    liquidity_to_arrange,
    simulate,
    tax_due,
)

SHOCKS = draw_shocks(trials=4_000)


class TaxArithmetic(unittest.TestCase):
    def test_sample_family_by_hand_to_the_cent(self):
        # 64,000,000 property + 6,000,000 liquid = 70,000,000 gross
        # less 9,000,000 debt and 30,000,000 exclusion = 31,000,000 taxable
        # at 40% = 12,400,000; cash 6,000,000; gap 6,400,000
        r = assess(SAMPLE_FAMILY)
        self.assertEqual(r.gross_estate, Decimal("70000000"))
        self.assertEqual(r.taxable_estate, Decimal("31000000"))
        self.assertEqual(r.tax_due, Decimal("12400000.00"))
        self.assertEqual(r.gap, Decimal("6400000.00"))
        self.assertEqual(tax_due(SAMPLE_FAMILY), r.tax_due)

    def test_money_is_decimal_not_float(self):
        r = assess(SAMPLE_FAMILY, property_shock=0.1, liquid_shock=0.1)
        for amount in (r.tax_due, r.cash_available, r.gap, r.value_given_up, r.unfunded):
            self.assertIsInstance(amount, Decimal)

    def test_no_tax_below_the_exclusion(self):
        small = Estate(properties=(Property("House", 8_000_000),), liquid_assets=1_000_000)
        r = assess(small)
        self.assertEqual(r.tax_due, 0)
        self.assertEqual(r.properties_sold, ())
        self.assertEqual(r.value_given_up, 0)

    def test_a_fall_after_death_does_not_shrink_the_bill(self):
        calm = assess(SAMPLE_FAMILY)
        fallen = assess(SAMPLE_FAMILY, property_shock=0.30, liquid_shock=0.30)
        self.assertEqual(calm.tax_due, fallen.tax_due)
        self.assertEqual(fallen.gap, Decimal("8200000"))  # cash falls from 6.0M to 4.2M

    def test_a_shock_outside_zero_to_one_is_refused(self):
        with self.assertRaises(ValueError):
            assess(SAMPLE_FAMILY, liquid_shock=1.2)
        with self.assertRaises(ValueError):
            assess(SAMPLE_FAMILY, property_shock=-0.1)


class ForcedSales(unittest.TestCase):
    def test_discount_falls_as_time_allows(self):
        slow = Property("Slow", 10_000_000, months_to_sell_at_fair_value=18)
        quick = Property("Quick", 10_000_000, months_to_sell_at_fair_value=9)
        self.assertEqual(forced_discount(SAMPLE_FAMILY, slow), Decimal("0.125"))
        self.assertEqual(forced_discount(SAMPLE_FAMILY, quick), 0)

    def test_the_first_sale_by_hand(self):
        # Office building: 9,500,000, needs 20 months, has 9.
        # Discount 25% x (1 - 9/20) = 13.75%  ->  price 8,193,750
        # Selling costs 4% = 327,750.  Given up = 1,306,250 + 327,750 = 1,634,000
        r = assess(SAMPLE_FAMILY)
        self.assertEqual(r.properties_sold, ("Office building",))
        self.assertEqual(r.value_given_up, Decimal("1634000"))
        self.assertEqual(r.unfunded, 0)

    def test_enough_cash_means_nothing_is_sold(self):
        funded = replace(SAMPLE_FAMILY, insurance_outside_estate=7_000_000)
        r = assess(funded)
        self.assertEqual(r.gap, 0)
        self.assertEqual(r.properties_sold, ())

    def test_a_shortfall_is_reported_not_hidden(self):
        mortgaged = Estate(
            properties=(Property("Only", 40_000_000, debt=39_000_000),),
            liquid_assets=0,
            exclusion_available=Decimal(0),
        )
        r = assess(mortgaged)
        self.assertEqual(r.properties_sold, ())  # selling raises nothing after the debt
        self.assertEqual(r.unfunded, r.tax_due)

    def test_unknown_name_in_sale_order_is_refused(self):
        with self.assertRaises(ValueError):
            assess(replace(SAMPLE_FAMILY, sale_order=("Castle",)))


class Simulation(unittest.TestCase):
    def test_same_seed_same_shocks(self):
        self.assertEqual(draw_shocks(trials=500), draw_shocks(trials=500))

    def test_volatility_scales_with_the_square_root_of_time(self):
        nine = draw_shocks(months=9, trials=500)
        thirty_six = draw_shocks(months=36, trials=500)
        for (p9, l9), (p36, l36) in zip(nine, thirty_six):
            self.assertAlmostEqual(p36, min(0.60, 2 * p9))
            self.assertAlmostEqual(l36, min(0.60, 2 * l9))

    def test_more_cash_never_makes_it_worse(self):
        bare = simulate(SAMPLE_FAMILY, SHOCKS)
        funded = simulate(replace(SAMPLE_FAMILY, credit_line=5_000_000), SHOCKS)
        self.assertLessEqual(funded["chance_of_forced_sale"], bare["chance_of_forced_sale"])
        self.assertLessEqual(funded["p95_value_given_up"], bare["p95_value_given_up"])

    def test_the_amount_to_arrange_does_what_it_says(self):
        needed = liquidity_to_arrange(SAMPLE_FAMILY, SHOCKS, confidence=0.95)
        self.assertGreater(needed, assess(SAMPLE_FAMILY).gap)  # more than the calm-market gap
        covered = replace(SAMPLE_FAMILY, insurance_outside_estate=int(needed) + 1)
        short = replace(SAMPLE_FAMILY, insurance_outside_estate=int(needed) - 250_000)
        self.assertLessEqual(simulate(covered, SHOCKS)["chance_of_forced_sale"], Decimal("0.05"))
        self.assertGreater(simulate(short, SHOCKS)["chance_of_forced_sale"], Decimal("0.05"))


if __name__ == "__main__":
    unittest.main()
