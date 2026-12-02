"""Checks that can fail.  Run:  python -m unittest -v"""

import unittest
from dataclasses import replace

from estate_liquidity import SAMPLE_FAMILY, Estate, Property, assess, forced_discount, simulate


class TaxArithmetic(unittest.TestCase):
    def test_sample_family_by_hand(self):
        # 64,000,000 property + 6,000,000 liquid = 70,000,000 gross
        # less 9,000,000 debt and 30,000,000 exclusion = 31,000,000 taxable
        # at 40% = 12,400,000; cash 6,000,000; gap 6,400,000
        r = assess(SAMPLE_FAMILY)
        self.assertEqual(r.gross_estate, 70_000_000)
        self.assertEqual(r.taxable_estate, 31_000_000)
        self.assertAlmostEqual(r.tax_due, 12_400_000)
        self.assertAlmostEqual(r.gap, 6_400_000)

    def test_no_tax_below_the_exclusion(self):
        small = Estate(properties=(Property("House", 8_000_000),), liquid_assets=1_000_000)
        r = assess(small)
        self.assertEqual(r.tax_due, 0.0)
        self.assertEqual(r.properties_sold, ())
        self.assertEqual(r.value_given_up, 0.0)

    def test_a_fall_after_death_does_not_shrink_the_bill(self):
        calm = assess(SAMPLE_FAMILY)
        fallen = assess(SAMPLE_FAMILY, property_shock=0.30, liquid_shock=0.30)
        self.assertEqual(calm.tax_due, fallen.tax_due)
        self.assertGreater(fallen.gap, calm.gap)


class ForcedSales(unittest.TestCase):
    def test_discount_falls_as_time_allows(self):
        slow = Property("Slow", 10_000_000, months_to_sell_at_fair_value=18)
        quick = Property("Quick", 10_000_000, months_to_sell_at_fair_value=9)
        self.assertAlmostEqual(forced_discount(SAMPLE_FAMILY, slow), 0.125)
        self.assertEqual(forced_discount(SAMPLE_FAMILY, quick), 0.0)

    def test_the_agreed_order_is_followed(self):
        r = assess(SAMPLE_FAMILY)
        self.assertEqual(r.properties_sold[0], "Office building")

    def test_enough_cash_means_nothing_is_sold(self):
        funded = replace(SAMPLE_FAMILY, insurance_outside_estate=7_000_000)
        r = assess(funded)
        self.assertEqual(r.gap, 0.0)
        self.assertEqual(r.properties_sold, ())

    def test_sale_proceeds_cover_the_gap_or_the_shortfall_is_reported(self):
        r = assess(SAMPLE_FAMILY, property_shock=0.5, liquid_shock=0.5)
        self.assertGreaterEqual(r.unfunded, 0.0)
        tiny = Estate(
            properties=(Property("Only", 40_000_000, debt=39_000_000),),
            liquid_assets=0.0,
            exclusion_available=0.0,
        )
        self.assertGreater(assess(tiny).unfunded, 0.0)  # mortgaged to the roof: selling raises almost nothing

    def test_unknown_name_in_sale_order_is_refused(self):
        with self.assertRaises(ValueError):
            assess(replace(SAMPLE_FAMILY, sale_order=("Castle",)))


class Simulation(unittest.TestCase):
    def test_same_seed_same_answer(self):
        self.assertEqual(simulate(SAMPLE_FAMILY, trials=2_000), simulate(SAMPLE_FAMILY, trials=2_000))

    def test_more_cash_never_makes_it_worse(self):
        bare = simulate(SAMPLE_FAMILY, trials=4_000)
        funded = simulate(replace(SAMPLE_FAMILY, credit_line=5_000_000), trials=4_000)
        self.assertLessEqual(funded["chance_of_forced_sale"], bare["chance_of_forced_sale"])
        self.assertLessEqual(funded["p95_value_given_up"], bare["p95_value_given_up"])


if __name__ == "__main__":
    unittest.main()
