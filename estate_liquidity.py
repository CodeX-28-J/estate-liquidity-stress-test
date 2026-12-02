"""Estate liquidity stress test.

Question the model answers
--------------------------
A family's wealth is mostly property. When the second parent dies, the federal
estate tax is due nine months later. Will there be cash to pay it, and if not,
what does the shortfall cost when buildings have to be sold against a deadline?

Everything here is arithmetic on a balance sheet. There is one invented family
(see SAMPLE_FAMILY). No figure comes from any real family.

Money is decimal, not floating point: the tax bill and the gap are exact to the
cent. Only the random market moves in the simulation start life as floats.

Python 3.11 or later, standard library only:  python estate_liquidity.py

This is a teaching model, not tax or legal advice. The limits are listed in the
README under "What the model leaves out".
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace
from decimal import Decimal

ZERO = Decimal(0)
ONE = Decimal(1)

# --- Federal parameters (sources in the README) ------------------------------
BASIC_EXCLUSION_2026 = Decimal(15_000_000)  # per person, year of death 2026
TOP_RATE = Decimal("0.40")
MONTHS_UNTIL_DUE = Decimal(9)

# --- Illustrative assumptions, not market data --------------------------------
MAX_FORCED_DISCOUNT = Decimal("0.25")  # price cut if a building had to sell on day one
SELLING_COST_RATE = Decimal("0.04")  # brokers and transfer costs, as a share of the price
PROPERTY_VOL_PER_YEAR = 0.10
LIQUID_VOL_PER_YEAR = 0.15
CORRELATION = 0.5
LARGEST_MOVE = 0.60  # no value falls by more than this in one period


@dataclass(frozen=True)
class Property:
    """One building, valued at the date of death. Amounts in whole dollars."""

    name: str
    value: int
    debt: int = 0
    months_to_sell_at_fair_value: int = 12  # an unhurried sale


@dataclass(frozen=True)
class Estate:
    """The balance sheet at the second death. Amounts in whole dollars."""

    properties: tuple[Property, ...]
    liquid_assets: int
    # Two exclusions: assumes the first spouse's unused amount was carried over.
    exclusion_available: Decimal = 2 * BASIC_EXCLUSION_2026
    tax_rate: Decimal = TOP_RATE
    months_until_due: Decimal = MONTHS_UNTIL_DUE
    max_forced_discount: Decimal = MAX_FORCED_DISCOUNT
    selling_cost_rate: Decimal = SELLING_COST_RATE
    credit_line: int = 0  # committed before death, drawable by the estate
    insurance_outside_estate: int = 0  # e.g. held in a trust, not in the taxable estate
    sale_order: tuple[str, ...] = field(default_factory=tuple)  # agreed order; default = as listed


@dataclass(frozen=True)
class Result:
    gross_estate: Decimal
    taxable_estate: Decimal
    tax_due: Decimal
    cash_available: Decimal
    gap: Decimal  # tax due minus cash available, floored at zero
    properties_sold: tuple[str, ...]
    value_given_up: Decimal  # discount plus selling costs on what was sold
    unfunded: Decimal  # tax still unpaid after every building is sold


def _fall(shock: float | Decimal) -> Decimal:
    """A fall in value as a decimal between 0 and 1."""
    fall = shock if isinstance(shock, Decimal) else Decimal(str(round(shock, 6)))
    if not ZERO <= fall < ONE:
        raise ValueError("a shock is a fall between 0 and 1")
    return fall


def tax_due(estate: Estate) -> Decimal:
    """Federal estate tax on date-of-death values.

    With no prior taxable gifts, the unified credit absorbs the lower brackets,
    so the tax is the top rate on whatever exceeds the exclusion.
    """
    gross = sum(p.value for p in estate.properties) + estate.liquid_assets
    debts = sum(p.debt for p in estate.properties)
    taxable = max(ZERO, Decimal(gross - debts) - estate.exclusion_available)
    return estate.tax_rate * taxable


def forced_discount(estate: Estate, prop: Property) -> Decimal:
    """Price cut for selling inside the deadline.

    Linear: no time means the full discount, enough time means none.
    """
    time_share = min(ONE, estate.months_until_due / Decimal(prop.months_to_sell_at_fair_value))
    return estate.max_forced_discount * (ONE - time_share)


def assess(
    estate: Estate,
    property_shock: float | Decimal = ZERO,
    liquid_shock: float | Decimal = ZERO,
) -> Result:
    """Work out the tax, the cash, the gap, and what closing the gap costs.

    The shocks are falls in value between the date of death and the day the tax
    is paid (0.20 means a 20% fall). The tax is computed on date-of-death
    values, so a fall after death shrinks the cash and the sale proceeds but
    not the bill.
    """
    property_fall = _fall(property_shock)
    liquid_fall = _fall(liquid_shock)

    gross = Decimal(sum(p.value for p in estate.properties) + estate.liquid_assets)
    debts = Decimal(sum(p.debt for p in estate.properties))
    taxable = max(ZERO, gross - debts - estate.exclusion_available)
    bill = estate.tax_rate * taxable

    cash = (
        Decimal(estate.liquid_assets) * (ONE - liquid_fall)
        + estate.credit_line
        + estate.insurance_outside_estate
    )
    gap = max(ZERO, bill - cash)

    by_name = {p.name: p for p in estate.properties}
    order = estate.sale_order or tuple(p.name for p in estate.properties)
    unknown = [name for name in order if name not in by_name]
    if unknown:
        raise ValueError(f"sale_order names a property that is not in the estate: {unknown}")

    still_needed = gap
    sold: list[str] = []
    given_up = ZERO
    for name in order:
        if still_needed <= ZERO:
            break
        prop = by_name[name]
        market_value = Decimal(prop.value) * (ONE - property_fall)
        discount = forced_discount(estate, prop)
        price = market_value * (ONE - discount)
        costs = price * estate.selling_cost_rate
        net_cash = price - costs - prop.debt
        if net_cash <= ZERO:
            continue  # selling it raises nothing; skip it
        sold.append(name)
        given_up += market_value * discount + costs
        still_needed -= net_cash

    return Result(
        gross_estate=gross,
        taxable_estate=taxable,
        tax_due=bill,
        cash_available=cash,
        gap=gap,
        properties_sold=tuple(sold),
        value_given_up=given_up,
        unfunded=max(ZERO, still_needed),
    )


def draw_shocks(
    months: float = float(MONTHS_UNTIL_DUE),
    trials: int = 20_000,
    property_vol_per_year: float = PROPERTY_VOL_PER_YEAR,
    liquid_vol_per_year: float = LIQUID_VOL_PER_YEAR,
    correlation: float = CORRELATION,
    seed: int = 7,
) -> list[tuple[float, float]]:
    """Random falls in property and liquid values over the period.

    Volatility is quoted per year and scaled to the period by the square root
    of time. Draws are normal and correlated. A rise is recorded as no fall:
    it does not reduce the bill, and counting on it would flatter the result.
    """
    scale = (months / 12.0) ** 0.5
    rng = random.Random(seed)
    shocks = []
    for _ in range(trials):
        z1 = rng.gauss(0.0, 1.0)
        z2 = correlation * z1 + (1.0 - correlation**2) ** 0.5 * rng.gauss(0.0, 1.0)
        property_fall = min(LARGEST_MOVE, max(0.0, -property_vol_per_year * scale * z1))
        liquid_fall = min(LARGEST_MOVE, max(0.0, -liquid_vol_per_year * scale * z2))
        shocks.append((property_fall, liquid_fall))
    return shocks


def percentile(sorted_values: list[Decimal], share: float) -> Decimal:
    """The value at or below which `share` of the sorted list falls."""
    index = max(0, min(len(sorted_values) - 1, int(share * len(sorted_values)) - 1))
    return sorted_values[index]


def simulate(estate: Estate, shocks: list[tuple[float, float]]) -> dict[str, Decimal]:
    """Run the estate through every pair of shocks.

    Returns how often a building must be sold and how much value is given up.
    """
    losses = []
    forced = 0
    for property_fall, liquid_fall in shocks:
        result = assess(estate, property_fall, liquid_fall)
        losses.append(result.value_given_up)
        if result.properties_sold:
            forced += 1
    losses.sort()
    return {
        "chance_of_forced_sale": Decimal(forced) / Decimal(len(shocks)),
        "median_value_given_up": percentile(losses, 0.50),
        "p95_value_given_up": percentile(losses, 0.95),
        "worst_value_given_up": losses[-1],
    }


def liquidity_to_arrange(
    estate: Estate, shocks: list[tuple[float, float]], confidence: float = 0.95
) -> Decimal:
    """Cash to arrange, beyond what the estate holds, so that no building has
    to be sold in `confidence` of the periods.

    A sale is forced exactly when the bill exceeds the cash. The bill is fixed
    at death, so the answer is a percentile of (bill - liquid assets after the
    fall): no search is needed.
    """
    bill = tax_due(estate)
    shortfalls = sorted(
        max(ZERO, bill - Decimal(estate.liquid_assets) * (ONE - _fall(liquid_fall)))
        for _, liquid_fall in shocks
    )
    return percentile(shortfalls, confidence)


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


def money(amount: Decimal) -> str:
    return f"${amount:,.0f}"


def main() -> None:
    shocks = draw_shocks()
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
    print(
        f"  {'Arrangement':<36}{'Gap':>13}{'Sold':>6}{'Given up':>13}"
        f"{'Forced sale':>13}{'95th pct':>13}"
    )
    for label, changes in HEDGES.items():
        estate = replace(SAMPLE_FAMILY, **changes)
        calm = assess(estate)
        sim = simulate(estate, shocks)
        print(
            f"  {label:<36}{money(calm.gap):>13}{len(calm.properties_sold):>6}"
            f"{money(calm.value_given_up):>13}{sim['chance_of_forced_sale']:>13.0%}"
            f"{money(sim['p95_value_given_up']):>13}"
        )

    needed = liquidity_to_arrange(SAMPLE_FAMILY, shocks)
    print()
    print("THE NUMBER TO DECIDE ON")
    print(f"  Cash to arrange so no building is sold in 19 periods out of 20: {money(needed)}")
    print(f"  That is {money(needed - base.gap)} more than the gap in a calm market.")
    print()
    print("  Gap, Sold and Given up are with values unchanged after death.")
    print(f"  Forced sale and 95th pct come from {len(shocks):,} simulated nine-month periods.")


if __name__ == "__main__":
    main()
