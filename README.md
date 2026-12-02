# Estate liquidity stress test

A family's wealth is mostly property. When the second parent dies, the federal estate tax is due nine months later. This model answers three questions:

1. Will there be cash to pay it?
2. If not, what does the shortfall cost when buildings have to be sold against a deadline?
3. How much cash has to be arranged in advance so that no building is sold at all?

It is one Python file with no dependencies, and one invented family. No figure comes from any real family.

```
python estate_liquidity.py        # prints the tables below
python -m unittest -v             # fourteen checks
```

Python 3.11 or later. The checks run on 3.11 and 3.13.

## The sample family

Five buildings worth $64,000,000 with $9,000,000 of debt, and $6,000,000 in liquid assets.

| | |
|---|---|
| Gross estate | $70,000,000 |
| Less debt ($9,000,000) and two exclusions ($30,000,000) | $31,000,000 taxable |
| Estate tax at 40%, due in nine months | $12,400,000 |
| Cash on hand | $6,000,000 |
| **Gap** | **$6,400,000** |

On paper this family is conservative: low debt, steady rent. The gap is still $6,400,000.

## What each arrangement does

| Arranged before death | Gap | Buildings sold | Value given up | Chance of a forced sale | Value given up, 95th percentile |
|---|---|---|---|---|---|
| Nothing | $6,400,000 | 1 | $1,634,000 | 100% | $3,033,269 |
| Credit line, $5M | $1,400,000 | 1 | $1,634,000 | 100% | $1,634,000 |
| Insurance outside the estate, $7M | $0 | 0 | $0 | 22% | $1,634,000 |
| Both | $0 | 0 | $0 | 0% | $0 |

The first three columns hold values unchanged after death. The last two come from 20,000 simulated nine-month periods in which property and liquid assets move together. The run is seeded, so it repeats exactly.

## The number to decide on

**$7,691,926.** That is the cash to arrange so that no building has to be sold in 19 periods out of 20. It is $1,291,926 more than the gap in a calm market, because the liquid portfolio that was supposed to help pay the bill can fall in the same nine months.

Three things the results show:

- **A credit line alone does not save the building.** It cuts the gap from $6,400,000 to $1,400,000, but a building cannot be sold in part, so the same one is sold at the same discount. It does cap the bad years.
- **Insurance sized to the calm-market gap fails about one time in five.** It covers the gap, until the liquid portfolio falls and the gap reopens.
- **Sizing to the calm-market gap is the mistake.** The bill is fixed at death. The cash is not.

For a property family, downside protection is not a market instrument. It is liquidity arranged while both parents are alive.

## How it works

- **The tax** is 40% of the gross estate less debts and the exclusion available. With no prior taxable gifts, the unified credit absorbs the lower brackets, so the top rate applies to everything above the exclusion.
- **The bill is fixed at the date of death.** A fall in values afterwards shrinks the cash and the sale proceeds, not the tax.
- **A forced sale costs a discount.** Each building has a number of months it needs for an unhurried sale. If the deadline is shorter, the price is cut in proportion.
- **Buildings sell whole, in an agreed order,** until the gap is covered. If every building is sold and tax is still owed, the model reports the amount as unfunded.
- **The amount to arrange has a closed form.** A sale is forced exactly when the bill exceeds the cash, and the bill does not move, so the answer is a percentile of the simulated shortfall. No search is needed.
- **Money is decimal, not floating point.** The bill and the gap are exact to the cent, and a check asserts it.

## Assumptions

These are illustrative inputs, not market data. Each is a named constant at the top of `estate_liquidity.py`.

| Assumption | Value |
|---|---|
| Price cut if a building had to sell on day one | 25% |
| Selling costs | 4% of the price |
| Volatility of property values | 10% a year |
| Volatility of the liquid portfolio | 15% a year |
| Correlation between the two | 0.5 |

Volatility is scaled to nine months by the square root of time. Moves are drawn from a normal distribution, which understates how bad a bad year can be. A rise in values is counted as no change, because counting on one would flatter the result.

## What the model leaves out

It is a teaching model. A real estate plan turns on things it does not attempt:

- State estate and inheritance taxes.
- Deductions, prior taxable gifts, and valuation discounts. Selling costs that are necessary to pay the tax can be deductible; the model ignores that.
- The first spouse's unused exclusion is fixed at the amount in the year of the first death. The model simply uses two 2026 exclusions.
- The alternate valuation date (six months after death).
- Paying the tax in installments, which the code allows for some closely held businesses and which passively held property may not qualify for. Where it is available it changes the answer, which is the reason to find out early.
- Extensions of time to pay.
- How insurance held outside the estate reaches the estate. The trust cannot simply pay the tax; it usually lends to the estate or buys assets from it. The model treats the proceeds as available cash. It also ignores the premiums.
- Interest on the credit line, and the fact that a credit line is borrowed and has to be repaid.
- Income tax on the sales. Basis generally steps up at death, so the gain on a sale soon afterwards is usually small; the model treats it as zero.
- Partial sales, refinancing a building instead of selling it, and buyers within the family.

## Sources for the federal figures

- Basic exclusion amount of $15,000,000 for 2026: IRS, "What's new: estate and gift tax", https://www.irs.gov/businesses/small-businesses-self-employed/whats-new-estate-and-gift-tax
- Return due nine months after the date of death: IRS, "Frequently asked questions on estate taxes", https://www.irs.gov/businesses/small-businesses-self-employed/frequently-asked-questions-on-estate-taxes
- Top rate of 40%: Internal Revenue Code section 2001(c).

## Not advice

This is an illustration of method. It is not tax, legal or investment advice, and it is not a substitute for the family's own counsel and CPA.

J.R. Barbieri · MIT licence
