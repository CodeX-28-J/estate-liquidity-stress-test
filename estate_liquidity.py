"""Estate liquidity stress test.

Question the model answers
--------------------------
A family's wealth is mostly property. When the second parent dies, the federal
estate tax is due nine months later. Will there be cash to pay it, and if not,
what does the shortfall cost when buildings have to be sold against a deadline?

Everything here is arithmetic on a balance sheet. There is one invented family
(see SAMPLE_FAMILY). No figure comes from any real family.

Standard library only:  python estate_liquidity.py

This is a teaching model, not tax or legal advice. The limits are listed in the
README under "What the model leaves out".
"""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass, field, replace

# --- Federal parameters (sources in the README) ------------------------------
BASIC_EXCLUSION_2026 = 15_000_000  # per person, year of death 2026
TOP_RATE = 0.40
MONTHS_UNTIL_DUE = 9


@dataclass(frozen=True)
class Property:
    """One building, valued at the date of death."""

    name: str
    value: float
    debt: float = 0.0
    months_to_sell_at_fair_value: float = 12.0  # an unhurried sale


@dataclass(frozen=True)
class Estate:
    """The balance sheet at the second death."""

    properties: tuple[Property, ...]
    liquid_assets: float
    exclusion_available: float = 2 * BASIC_EXCLUSION_2026  # assumes portability was elected
    tax_rate: float = TOP_RATE
    months_until_due: float = MONTHS_UNTIL_DUE
    max_forced_discount: float = 0.25  # price cut if a building had to sell on day one
    selling_cost_rate: float = 0.04  # brokers, transfer costs
    credit_line: float = 0.0  # committed before death, drawable by the estate
    insurance_outside_estate: float = 0.0  # e.g. held in a trust, not in the taxable estate
    sale_order: tuple[str, ...] = field(default_factory=tuple)  # agreed order; default = as listed


@dataclass(frozen=True)
class Result:
    gross_estate: float
    taxable_estate: float
    tax_due: float
    cash_available: float
    gap: float  # tax due minus cash available, floored at zero
    properties_sold: tuple[str, ...]
    value_given_up: float  # discount plus selling costs on what was sold
    unfunded: float  # tax still unpaid after every building is sold


def forced_discount(estate: Estate, prop: Property) -> float:
    """Price cut for selling inside the deadline.

    Linear: no time means the full discount, enough time means none.
    """
    time_share = min(1.0, estate.months_until_due / prop.months_to_sell_at_fair_value)
    return estate.max_forced_discount * (1.0 - time_share)


def assess(estate: Estate, property_shock: float = 0.0, liquid_shock: float = 0.0) -> Result:
    """Work out the tax, the cash, the gap, and what closing the gap costs.

    property_shock and liquid_shock are falls in value between the date of
    death and the day the tax is paid (0.20 means a 20% fall). The tax is
    computed on date-of-death values, so a fall after death shrinks the cash
    and the sale proceeds but not the bill.
    """
    for shock in (property_shock, liquid_shock):
        if not 0.0 <= shock < 1.0:
            raise ValueError("a shock is a fall between 0 and 1")

    gross = sum(p.value for p in estate.properties) + estate.liquid_assets
    debts = sum(p.debt for p in estate.properties)
    taxable = max(0.0, gross - debts - estate.exclusion_available)
    tax_due = estate.tax_rate * taxable

    cash = (
        estate.liquid_assets * (1.0 - liquid_shock)
        + estate.credit_line
        + estate.insurance_outside_estate
    )
    gap = max(0.0, tax_due - cash)

    by_name = {p.name: p for p in estate.properties}
    order = estate.sale_order or tuple(p.name for p in estate.properties)
    unknown = [name for name in order if name not in by_name]
    if unknown:
        raise ValueError(f"sale_order names a property that is not in the estate: {unknown}")

    still_needed = gap
    sold: list[str] = []
    given_up = 0.0
    for name in order:
        if still_needed <= 0.0:
            break
        prop = by_name[name]
        market_value = prop.value * (1.0 - property_shock)
        discount = forced_discount(estate, prop)
        price = market_value * (1.0 - discount)
        costs = price * estate.selling_cost_rate
        net_cash = price - costs - prop.debt
        if net_cash <= 0.0:
            continue  # selling it raises nothing; skip it
        sold.append(name)
        given_up += market_value * discount + costs
        still_needed -= net_cash

    return Result(
        gross_estate=gross,
        taxable_estate=taxable,
        tax_due=tax_due,
        cash_available=cash,
        gap=gap,
        properties_sold=tuple(sold),
        value_given_up=given_up,
        unfunded=max(0.0, still_needed),
    )


def simulate(
    estate: Estate,
    trials: int = 20_000,
    property_vol: float = 0.12,
    liquid_vol: float = 0.18,
    correlation: float = 0.5,
    seed: int = 7,
) -> dict[str, float]:
    """Many nine-month periods with random, correlated falls and rises.

    Returns how often a building must be sold and how much value is given up.
    Shocks are normal draws, cut off so a value never rises or falls by more
    than 60%. A rise is treated as no shock: it does not reduce the bill.
    """
    rng = random.Random(seed)
    losses: list[float] = []
    forced = 0
    for _ in range(trials):
        z1 = rng.gauss(0.0, 1.0)
        z2 = correlation * z1 + (1.0 - correlation**2) ** 0.5 * rng.gauss(0.0, 1.0)
        property_shock = min(0.60, max(0.0, -property_vol * z1))
        liquid_shock = min(0.60, max(0.0, -liquid_vol * z2))
        result = assess(estate, property_shock, liquid_shock)
        losses.append(result.value_given_up)
        if result.properties_sold:
            forced += 1
    losses.sort()
    return {
        "chance_of_forced_sale": forced / trials,
        "median_value_given_up": statistics.median(losses),
        "p95_value_given_up": losses[int(0.95 * trials) - 1],
        "worst_value_given_up": losses[-1],
    }


# --- One invented family ------------------------------------------------------
SAMPLE_FAMILY = Estate(
    properties=(
        Property("Warehouse", 21_000_000, debt=4_000_000, months_to_sell_at_fair_value=14),
        Property("Apartment block", 17_500_000, debt=3_500_000, months_to_sell_at_fair_value=12),
        Property("Retail strip", 11_000_000, debt=1_500_000, months_to_sell_at_fair_value=18),
        Property("Office building", 9_500_000, months_to_sell_at_fair_value=20),
        Property("Family home", 5_000_000, months_to_sell_at_fair_value=10),
    ),
    liquid_assets=6_000_000,
    sale_order=("Office building", "Retail strip", "Apartment block", "Warehouse", "Family home"),
)

HEDGES = {
    "Nothing arranged": {},
    "Credit line, $5M": {"credit_line": 5_000_000},
    "Insurance outside the estate, $7M": {"insurance_outside_estate": 7_000_000},
    "Both": {"credit_line": 5_000_000, "insurance_outside_estate": 7_000_000},
}


def money(amount: float) -> str:
    return f"${amount:,.0f}"


def main() -> None:
    base = assess(SAMPLE_FAMILY)
    print("THE SAMPLE FAMILY AT THE SECOND DEATH")
    rows = (
        ("Gross estate", base.gross_estate),
        ("Taxable estate", base.taxable_estate),
        (f"Estate tax, due in {MONTHS_UNTIL_DUE} months", base.tax_due),
        ("Cash on hand", base.cash_available),
        ("Gap", base.gap),
    )
    for label, amount in rows:
        print(f"  {label:<30}{money(amount):>14}")
    print()
    print("WHAT EACH ARRANGEMENT DOES")
    header = f"  {'Arrangement':<36}{'Gap':>13}{'Sold':>6}{'Given up':>13}{'Forced sale':>13}{'95th pct':>13}"
    print(header)
    for label, changes in HEDGES.items():
        estate = replace(SAMPLE_FAMILY, **changes)
        calm = assess(estate)
        sim = simulate(estate)
        print(
            f"  {label:<36}{money(calm.gap):>13}{len(calm.properties_sold):>6}"
            f"{money(calm.value_given_up):>13}{sim['chance_of_forced_sale']:>12.0%} "
            f"{money(sim['p95_value_given_up']):>12}"
        )
    print()
    print("  Gap, Sold and Given up are with values unchanged after death.")
    print("  Forced sale and 95th pct come from 20,000 simulated nine-month periods.")


if __name__ == "__main__":
    main()
