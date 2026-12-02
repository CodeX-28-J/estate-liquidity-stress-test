"""Checks that can fail.  Run:  python -m unittest -v"""

import contextlib
import io
import re
import statistics
import unittest
from dataclasses import replace
from decimal import Decimal

from estate_liquidity import (
    BASIC_EXCLUSION_2026,
    SAMPLE_FAMILY,
    Estate,
    Property,
    assess,
    chance_of_forced_sale,
    draw_shocks,
    due_at_deadline,
    forced_discount,
    installment_election,
    liquidity_to_arrange,
    liquidity_to_arrange_closed_form,
    main,
    simulate,
    tax_due,
    with_active,
)

SHOCKS = draw_shocks(trials=4_000)
CENT = Decimal("0.01")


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


class InstallmentElection(unittest.TestCase):
    def test_by_hand(self):
        # Adjusted gross estate: 70,000,000 - 9,000,000 = 61,000,000.
        # Warehouse (21.0M - 4.0M) + apartments (17.5M - 3.5M) = 31,000,000 of business.
        # Share 31/61 = 50.8%, over 35%, so 31/61 of the 12,400,000 may be spread:
        # 6,301,639.34 deferred, 6,098,360.66 due at nine months.
        estate = with_active(SAMPLE_FAMILY, ("Warehouse", "Apartment block"))
        e = installment_election(estate)
        self.assertEqual(e.adjusted_gross_estate, Decimal("61000000"))
        self.assertEqual(e.business_amount, Decimal("31000000"))
        self.assertTrue(e.qualifies)
        self.assertEqual(e.tax_deferred.quantize(CENT), Decimal("6301639.34"))
        self.assertEqual(e.tax_due_at_deadline.quantize(CENT), Decimal("6098360.66"))
        self.assertEqual(e.tax_deferred + e.tax_due_at_deadline, tax_due(estate))

    def test_exactly_35_percent_does_not_qualify(self):
        def estate(business_value):
            return Estate(
                properties=(
                    Property("Business", business_value, active_business=True),
                    Property("Investment", 100_000_000 - business_value),
                ),
                liquid_assets=0,
                exclusion_available=Decimal(0),
                elect_installments=True,
            )

        at_the_line = installment_election(estate(35_000_000))
        over_the_line = installment_election(estate(35_000_001))
        self.assertFalse(at_the_line.qualifies)  # the statute says "exceeds"
        self.assertEqual(at_the_line.tax_deferred, 0)
        self.assertTrue(over_the_line.qualifies)

    def test_passive_buildings_defer_nothing(self):
        estate = replace(SAMPLE_FAMILY, elect_installments=True)
        self.assertEqual(due_at_deadline(estate), tax_due(estate))

    def test_qualifying_without_electing_changes_nothing(self):
        qualifies = with_active(SAMPLE_FAMILY, ("Warehouse", "Apartment block"))
        not_elected = replace(qualifies, elect_installments=False)
        self.assertEqual(due_at_deadline(not_elected), tax_due(not_elected))

    def test_the_whole_bill_is_still_reported(self):
        r = assess(with_active(SAMPLE_FAMILY, ("Warehouse", "Apartment block")))
        self.assertEqual(r.tax_due, Decimal("12400000"))
        self.assertEqual(r.tax_deferred + r.due_at_deadline, r.tax_due)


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

    def test_the_two_ways_of_counting_forced_sales_agree(self):
        for cash in (0, 5_000_000, 7_000_000, 9_000_000):
            by_shortfall = chance_of_forced_sale(SAMPLE_FAMILY, SHOCKS, cash)
            by_running_it = simulate(
                replace(SAMPLE_FAMILY, insurance_outside_estate=cash), SHOCKS
            )["chance_of_forced_sale"]
            self.assertAlmostEqual(by_shortfall, float(by_running_it))


class TrustingTheSimulation(unittest.TestCase):
    def test_simulation_agrees_with_the_closed_form(self):
        simulated = liquidity_to_arrange(SAMPLE_FAMILY, draw_shocks())
        exact = liquidity_to_arrange_closed_form(SAMPLE_FAMILY)
        self.assertLess(abs(simulated - exact) / exact, Decimal("0.005"))  # within half a percent

    def test_the_answer_does_not_depend_on_the_seed(self):
        answers = [liquidity_to_arrange(SAMPLE_FAMILY, draw_shocks(seed=s)) for s in range(1, 6)]
        self.assertLess((max(answers) - min(answers)) / min(answers), Decimal("0.01"))

    def test_fat_tails_keep_the_volatility_and_move_the_extremes(self):
        normal = [z for _, z in draw_shocks(tails="normal", trials=40_000) if z > 0]
        fat = [z for _, z in draw_shocks(tails="fat", trials=40_000) if z > 0]
        # Same scale: root mean square of the falls within 5% of each other.
        rms = lambda xs: statistics.fmean(x * x for x in xs) ** 0.5  # noqa: E731
        self.assertAlmostEqual(rms(fat) / rms(normal), 1.0, delta=0.05)
        # Heavier far tail: the 99.5th percentile fall is larger.
        self.assertGreater(sorted(fat)[int(0.995 * len(fat))], sorted(normal)[int(0.995 * len(normal))])

    def test_an_unknown_tail_is_refused(self):
        with self.assertRaises(ValueError):
            draw_shocks(tails="lognormal")


class TheWriteUp(unittest.TestCase):
    def test_every_dollar_figure_in_the_readme_comes_from_the_model(self):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            main()
        figure = re.compile(r"\$\d{1,3}(?:,\d{3})+")
        from_the_model = set(figure.findall(printed.getvalue()))
        inputs = {
            sum(p.value for p in SAMPLE_FAMILY.properties),
            sum(p.debt for p in SAMPLE_FAMILY.properties),
            int(2 * BASIC_EXCLUSION_2026),
            int(BASIC_EXCLUSION_2026),
        }
        allowed = from_the_model | {f"${amount:,}" for amount in inputs}
        with open("README.md", encoding="utf-8") as handle:
            in_the_readme = set(figure.findall(handle.read()))
        self.assertEqual(in_the_readme - allowed, set())


if __name__ == "__main__":
    unittest.main()
