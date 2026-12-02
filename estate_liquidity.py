"""Estate liquidity stress test.

Question the model answers
--------------------------
A family's wealth is mostly property. When the second parent dies, the federal
estate tax is due nine months later. Will there be cash to pay it, and if not,
what does the shortfall cost when buildings have to be sold against a deadline?
How much cash has to be arranged in advance so that no building is sold at all?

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
from statistics import NormalDist
from typing import NamedTuple

ZERO = Decimal(0)
ONE = Decimal(1)

# --- Federal parameters (sources in the README) ------------------------------
BASIC_EXCLUSION_2026 = Decimal(15_000_000)  # per person, year of death 2026
TOP_RATE = Decimal("0.40")
MONTHS_UNTIL_DUE = Decimal(9)
MONTHS_TO_ALTERNATE_VALUATION = 6  # section 2032
INSTALLMENT_THRESHOLD = Decimal("0.35")  # section 6166: share of the adjusted gross estate

# --- Illustrative assumptions, not market data --------------------------------
MAX_FORCED_DISCOUNT = Decimal("0.25")  # price cut if a building had to sell on day one
SELLING_COST_RATE = Decimal("0.04")  # brokers and transfer costs, as a share of the price
PROPERTY_VOL_PER_YEAR = 0.10
LIQUID_VOL_PER_YEAR = 0.15
CORRELATION = 0.5
LARGEST_MOVE = 0.60  # no value falls by more than this in one period
FAT_TAIL_DEGREES = 4  # Student-t degrees of freedom when tails="fat"


@dataclass(frozen=True)
class Property:
    """One building, valued at the date of death. Amounts in whole dollars."""

    name: str
    value: int
    debt: int = 0
    months_to_sell_at_fair_value: int = 12  # an unhurried sale
    active_business: bool = False  # run as a trade or business, not held as an investment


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
    elect_installments: bool = False  # pay the business share of the tax over years, if allowed
    elect_alternate_valuation: bool = False  # value the estate six months after death, if lower
    sale_order: tuple[str, ...] = field(default_factory=tuple)  # agreed order; default = as listed


@dataclass(frozen=True)
class Election:
    """What the installment election would do for this estate."""

    adjusted_gross_estate: Decimal
    business_amount: Decimal
    business_share: Decimal
    qualifies: bool
    tax_deferred: Decimal
    tax_due_at_deadline: Decimal


@dataclass(frozen=True)
class Result:
    gross_estate: Decimal
    taxable_estate: Decimal
    alternate_valuation_used: bool  # the estate was valued six months after death
    tax_due: Decimal  # the whole bill
    tax_deferred: Decimal  # the part moved into installments, if elected and allowed
    due_at_deadline: Decimal  # what must be paid at nine months
    cash_available: Decimal
    gap: Decimal  # due at the deadline minus cash available, floored at zero
    properties_sold: tuple[str, ...]
    value_given_up: Decimal  # discount plus selling costs on what was sold
    unfunded: Decimal  # still unpaid after every building is sold


class Shock(NamedTuple):
    """Falls in value after death, as shares between 0 and 1."""

    property_fall: float  # by the day the tax is paid
    liquid_fall: float
    property_move_at_six: float = 0.0  # signed move by the alternate valuation date
    liquid_move_at_six: float = 0.0  # (negative is a fall, positive a rise)


# --- The tax ------------------------------------------------------------------


def _fall(shock: float | Decimal) -> Decimal:
    """A fall in value as a decimal between 0 and 1."""
    fall = shock if isinstance(shock, Decimal) else Decimal(str(round(shock, 6)))
    if not ZERO <= fall < ONE:
        raise ValueError("a shock is a fall between 0 and 1")
    return fall


def _gross(estate: Estate, property_factor: Decimal = ONE, liquid_factor: Decimal = ONE) -> Decimal:
    """Gross estate. The factors revalue it at a later date (1 = date of death)."""
    return (
        Decimal(sum(p.value for p in estate.properties)) * property_factor
        + Decimal(estate.liquid_assets) * liquid_factor
    )


def _debts(estate: Estate) -> Decimal:
    return Decimal(sum(p.debt for p in estate.properties))


def tax_due(estate: Estate, property_factor: Decimal = ONE, liquid_factor: Decimal = ONE) -> Decimal:
    """Federal estate tax, on date-of-death values unless factors are given.

    With no prior taxable gifts, the unified credit absorbs the lower brackets,
    so the tax is the top rate on whatever exceeds the exclusion.
    """
    gross = _gross(estate, property_factor, liquid_factor)
    taxable = max(ZERO, gross - _debts(estate) - estate.exclusion_available)
    return estate.tax_rate * taxable


def valuation_factors(estate: Estate, shock: Shock | None) -> tuple[Decimal, Decimal, bool]:
    """The factors the estate is valued at, and whether the alternate date is used.

    Section 2032 lets the executor value everything six months after death,
    all or nothing, and only if that lowers both the gross estate and the tax.
    """
    if not estate.elect_alternate_valuation or shock is None:
        return ONE, ONE, False
    property_factor = ONE + Decimal(str(round(shock.property_move_at_six, 6)))
    liquid_factor = ONE + Decimal(str(round(shock.liquid_move_at_six, 6)))
    lowers_estate = _gross(estate, property_factor, liquid_factor) < _gross(estate)
    lowers_tax = tax_due(estate, property_factor, liquid_factor) < tax_due(estate)
    if lowers_estate and lowers_tax:
        return property_factor, liquid_factor, True
    return ONE, ONE, False


def installment_election(
    estate: Estate, property_factor: Decimal = ONE, liquid_factor: Decimal = ONE
) -> Election:
    """The section 6166 election, reduced to its two tests.

    1. The closely held business must be more than 35% of the adjusted gross
       estate (the gross estate less deductible debts and expenses).
    2. If it is, the same share of the tax may be paid in installments. The
       rest is still due at nine months.

    The business amount here is each active building's value less the debt
    secured on it. Whether a building is an active business or a passive
    investment is a question of fact that this model takes as an input.
    """
    bill = tax_due(estate, property_factor, liquid_factor)
    adjusted = _gross(estate, property_factor, liquid_factor) - _debts(estate)
    business = sum(
        (Decimal(p.value) * property_factor - p.debt for p in estate.properties if p.active_business),
        ZERO,
    )
    share = business / adjusted if adjusted > ZERO else ZERO
    qualifies = share > INSTALLMENT_THRESHOLD
    deferred = bill * share if qualifies else ZERO
    return Election(
        adjusted_gross_estate=adjusted,
        business_amount=business,
        business_share=share,
        qualifies=qualifies,
        tax_deferred=deferred,
        tax_due_at_deadline=bill - deferred,
    )


def due_at_deadline(estate: Estate, shock: Shock | None = None) -> Decimal:
    """What must be paid nine months after death."""
    property_factor, liquid_factor, _ = valuation_factors(estate, shock)
    if estate.elect_installments:
        return installment_election(estate, property_factor, liquid_factor).tax_due_at_deadline
    return tax_due(estate, property_factor, liquid_factor)


# --- One period ---------------------------------------------------------------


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
    shock: Shock | None = None,
) -> Result:
    """Work out the tax, the cash, the gap, and what closing the gap costs.

    The shocks are falls in value between the date of death and the day the tax
    is paid (0.20 means a 20% fall). Pass either the two nine-month falls, or a
    full Shock that also carries the six-month falls.

    Unless the alternate valuation is elected, the tax is computed on
    date-of-death values, so a fall after death shrinks the cash and the sale
    proceeds but not the bill.
    """
    if shock is not None:
        property_shock, liquid_shock = shock.property_fall, shock.liquid_fall
    property_fall = _fall(property_shock)
    liquid_fall = _fall(liquid_shock)

    property_factor, liquid_factor, alternate = valuation_factors(estate, shock)
    gross = _gross(estate, property_factor, liquid_factor)
    taxable = max(ZERO, gross - _debts(estate) - estate.exclusion_available)
    bill = tax_due(estate, property_factor, liquid_factor)
    due_now = due_at_deadline(estate, shock)

    cash = (
        Decimal(estate.liquid_assets) * (ONE - liquid_fall)
        + estate.credit_line
        + estate.insurance_outside_estate
    )
    gap = max(ZERO, due_now - cash)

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
        alternate_valuation_used=alternate,
        tax_due=bill,
        tax_deferred=bill - due_now,
        due_at_deadline=due_now,
        cash_available=cash,
        gap=gap,
        properties_sold=tuple(sold),
        value_given_up=given_up,
        unfunded=max(ZERO, still_needed),
    )


# --- Many periods -------------------------------------------------------------


def draw_shocks(
    months: float = float(MONTHS_UNTIL_DUE),
    trials: int = 20_000,
    property_vol_per_year: float = PROPERTY_VOL_PER_YEAR,
    liquid_vol_per_year: float = LIQUID_VOL_PER_YEAR,
    correlation: float = CORRELATION,
    tails: str = "normal",
    seed: int = 7,
) -> list[Shock]:
    """Random falls in property and liquid values over the period.

    Each period is drawn in two steps: the move to the alternate valuation date
    (six months), then the move from there to the deadline. Volatility is
    quoted per year and scaled by the square root of time, so the two steps
    together have the volatility of the whole period. Draws are correlated.

    tails="normal" uses the normal distribution; tails="fat" uses a Student-t
    with four degrees of freedom, rescaled to the same volatility, which puts
    more weight on bad periods.

    By the deadline a rise is recorded as no fall: counting on one to pay the
    bill would flatter the result. At six months the move is kept with its
    sign, because the alternate valuation is only elected when values are
    lower.
    """
    if tails not in ("normal", "fat"):
        raise ValueError('tails is "normal" or "fat"')
    first = min(float(MONTHS_TO_ALTERNATE_VALUATION), months)
    steps = ((first / 12.0) ** 0.5, ((months - first) / 12.0) ** 0.5)
    rng = random.Random(seed)
    cross = (1.0 - correlation**2) ** 0.5

    def clamp(move: float) -> float:
        return min(LARGEST_MOVE, max(0.0, -move))

    shocks = []
    for _ in range(trials):
        stretch = 1.0
        if tails == "fat":
            df = FAT_TAIL_DEGREES
            chi_square = rng.gammavariate(df / 2.0, 2.0)
            stretch = (df / chi_square) ** 0.5 / (df / (df - 2.0)) ** 0.5  # unit variance
        property_move = liquid_move = 0.0
        at_six = (0.0, 0.0)
        for index, scale in enumerate(steps):
            z1 = rng.gauss(0.0, 1.0)
            z2 = correlation * z1 + cross * rng.gauss(0.0, 1.0)
            property_move += property_vol_per_year * scale * stretch * z1
            liquid_move += liquid_vol_per_year * scale * stretch * z2
            if index == 0:
                at_six = (
                    max(-LARGEST_MOVE, min(LARGEST_MOVE, property_move)),
                    max(-LARGEST_MOVE, min(LARGEST_MOVE, liquid_move)),
                )
        shocks.append(Shock(clamp(property_move), clamp(liquid_move), *at_six))
    return shocks


def percentile(sorted_values: list, share: float):
    """The value at or below which `share` of the sorted list falls."""
    index = max(0, min(len(sorted_values) - 1, int(share * len(sorted_values)) - 1))
    return sorted_values[index]


def simulate(estate: Estate, shocks: list[Shock]) -> dict[str, Decimal]:
    """Run the estate through every pair of shocks.

    Returns how often a building must be sold and how much value is given up.
    """
    losses = []
    forced = 0
    for shock in shocks:
        result = assess(estate, shock=shock)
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


def _shortfall(estate: Estate, shock: Shock) -> Decimal:
    """What is due at the deadline less the liquid assets after the fall."""
    liquid = Decimal(estate.liquid_assets) * (ONE - _fall(shock.liquid_fall))
    return max(ZERO, due_at_deadline(estate, shock) - liquid)


def shortfalls(estate: Estate, shocks: list[Shock]) -> list[Decimal]:
    """The shortfall in every simulated period, smallest first."""
    if not estate.elect_alternate_valuation:
        # The amount due is the same in every period: compute it once.
        due = due_at_deadline(estate)
        liquid = Decimal(estate.liquid_assets)
        return sorted(max(ZERO, due - liquid * (ONE - _fall(s.liquid_fall))) for s in shocks)
    return sorted(_shortfall(estate, shock) for shock in shocks)


def liquidity_to_arrange(
    estate: Estate, shocks: list[Shock], confidence: float = 0.95
) -> Decimal:
    """Cash to arrange, beyond what the estate holds, so that no building has
    to be sold in `confidence` of the periods.

    A sale is forced exactly when the amount due exceeds the cash, so the
    answer is a percentile of the simulated shortfall. No search is needed.
    """
    return percentile(shortfalls(estate, shocks), confidence)


def liquidity_to_arrange_closed_form(
    estate: Estate,
    months: float = float(MONTHS_UNTIL_DUE),
    liquid_vol_per_year: float = LIQUID_VOL_PER_YEAR,
    confidence: float = 0.95,
) -> Decimal:
    """The same answer without simulation, when the moves are normal.

    The fall at the chosen confidence is z x volatility x sqrt(time). The
    simulation is checked against this in the tests.
    """
    if estate.elect_alternate_valuation:
        raise ValueError("no closed form once the bill itself moves with the market")
    z = NormalDist().inv_cdf(confidence)
    fall = min(LARGEST_MOVE, z * liquid_vol_per_year * (months / 12.0) ** 0.5)
    return _shortfall(estate, Shock(property_fall=0.0, liquid_fall=fall))


def chance_of_forced_sale(estate: Estate, shocks: list[Shock], cash_arranged: int) -> float:
    """Share of periods in which a building must be sold, given cash arranged."""
    short = shortfalls(estate, shocks)
    return sum(1 for amount in short if amount > cash_arranged) / len(short)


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

# Which buildings are run as a business decides whether the tax can be spread.
BUSINESS_CASES = {
    "None": (),
    "Apartment block": ("Apartment block",),
    "Apartment block and retail strip": ("Apartment block", "Retail strip"),
    "All four rented buildings": ("Warehouse", "Apartment block", "Retail strip", "Office building"),
}


def with_active(estate: Estate, names: tuple[str, ...]) -> Estate:
    """The same estate with the named buildings treated as an active business
    and the installment election made."""
    properties = tuple(replace(p, active_business=p.name in names) for p in estate.properties)
    return replace(estate, properties=properties, elect_installments=True)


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

    needed = liquidity_to_arrange(SAMPLE_FAMILY, shocks)
    print()
    print("THE NUMBER TO DECIDE ON")
    print(f"  Cash to arrange so no building is sold in 19 periods out of 20: {money(needed)}")
    print(f"  That is {money(needed - base.gap)} more than the gap in a calm market.")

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

    print()
    print("IF THE TAX CAN BE PAID IN INSTALLMENTS")
    print(
        f"  {'Which buildings are a business':<36}{'Share':>7}{'Allowed':>9}"
        f"{'Due at 9 months':>17}{'To arrange':>13}"
    )
    for label, names in BUSINESS_CASES.items():
        estate = with_active(SAMPLE_FAMILY, names)
        election = installment_election(estate)
        print(
            f"  {label:<36}{election.business_share:>7.0%}"
            f"{'yes' if election.qualifies else 'no':>9}"
            f"{money(election.tax_due_at_deadline):>17}"
            f"{money(liquidity_to_arrange(estate, shocks)):>13}"
        )

    print()
    print("IF THE ESTATE CAN BE VALUED SIX MONTHS AFTER DEATH")
    elected = replace(SAMPLE_FAMILY, elect_alternate_valuation=True)
    used = sum(1 for shock in shocks if valuation_factors(elected, shock)[2]) / len(shocks)
    with_election = liquidity_to_arrange(elected, shocks)
    print(f"  {'Valuation':<36}{'To arrange':>14}")
    print(f"  {'Date of death':<36}{money(needed):>14}")
    print(f"  {'Six months after, when lower':<36}{money(with_election):>14}")
    print(f"  The election lowers the bill in {used:.0%} of periods")
    print(f"  and takes {money(needed - with_election)} off the cash to arrange.")

    print()
    print("HOW FAR THE NUMBER MOVES")
    print(f"  {'':<24}{'19 periods in 20':>28}{'99 periods in 100':>28}")
    print(
        f"  {'Liquid volatility':<24}{'Normal':>14}{'Fat tails':>14}{'Normal':>14}{'Fat tails':>14}"
    )
    for vol in (0.10, 0.15, 0.20):
        normal = draw_shocks(liquid_vol_per_year=vol)
        fat = draw_shocks(liquid_vol_per_year=vol, tails="fat")
        cells = [
            liquidity_to_arrange(SAMPLE_FAMILY, shocks_, confidence)
            for confidence in (0.95, 0.99)
            for shocks_ in (normal, fat)
        ]
        print(f"  {f'{vol:.0%} a year':<24}" + "".join(f"{money(c):>14}" for c in cells))

    closed_form = liquidity_to_arrange_closed_form(SAMPLE_FAMILY)
    by_seed = [liquidity_to_arrange(SAMPLE_FAMILY, draw_shocks(seed=s)) for s in range(1, 6)]
    print()
    print("HOW FAR TO TRUST THE SIMULATION")
    print(f"  Closed form, normal moves:        {money(closed_form):>14}")
    print(f"  Simulation, {len(shocks):,} periods:      {money(needed):>14}")
    print(f"  Five other seeds:    {money(min(by_seed))} to {money(max(by_seed))}")
    print()
    print("  Gap, Sold and Given up are with values unchanged after death.")
    print(f"  Forced sale and 95th pct come from {len(shocks):,} simulated nine-month periods.")


if __name__ == "__main__":
    main()
