# Estate liquidity stress test

A family's wealth is mostly property. When the second parent dies, the federal estate tax is due nine months later. This model answers three questions:

1. Will there be cash to pay it?
2. If not, what does the shortfall cost when buildings have to be sold against a deadline?
3. How much cash has to be arranged in advance so that no building is sold at all?

One Python file, no dependencies, one invented family. No figure comes from any real family.

```
python estate_liquidity.py        # prints every table below
python -m unittest -v             # twenty-five checks
python make_chart.py              # redraws the chart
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

## The number to decide on

**$7,691,926.** That is the cash to arrange so that no building has to be sold in 19 periods out of 20. It is $1,291,926 more than the gap in a calm market, because the liquid portfolio that was meant to help pay the bill can fall in the same nine months.

![Chance a building must be sold, by cash arranged before death](docs/forced-sale-curve.svg)

The bill is fixed at death. The cash is not. A family that arranges exactly the $6,400,000 gap is covered only in the periods when markets do not fall.

## What each arrangement does

| Arranged before death | Gap | Buildings sold | Value given up | Chance of a forced sale | Value given up, 95th percentile |
|---|---|---|---|---|---|
| Nothing | $6,400,000 | 1 | $1,634,000 | 100% | $3,033,269 |
| Credit line, $5M | $1,400,000 | 1 | $1,634,000 | 100% | $1,634,000 |
| Insurance outside the estate, $7M | $0 | 0 | $0 | 22% | $1,634,000 |
| Both | $0 | 0 | $0 | 0% | $0 |

The first three columns hold values unchanged after death. The last two come from 20,000 simulated nine-month periods in which property and liquid assets move together.

- **A credit line alone does not save the building.** It cuts the gap to $1,400,000, but a building cannot be sold in part, so the same one is sold at the same discount. It does cap the bad years.
- **Insurance sized to the calm-market gap fails about one time in five.**
- For a property family, downside protection is not a market instrument. It is liquidity arranged while both parents are alive.

## The question that moves the answer most

The tax code lets some estates pay in installments: when a closely held business is more than 35% of the adjusted gross estate, the same share of the tax can be spread over years instead of paid at nine months. Rental property counts only if it is run as an active business and not held as a passive investment. That is a question of fact, decided building by building.

| Which buildings are an active business | Share of the estate | Election allowed | Due at nine months | Cash to arrange |
|---|---|---|---|---|
| None | 0% | No | $12,400,000 | $7,691,926 |
| Warehouse and apartment block | 51% | Yes | $6,098,361 | $1,390,287 |
| Every rented building | 82% | Yes | $2,236,066 | $0 |

The same family needs $7.7 million arranged, or $1.4 million, or nothing, depending on a determination most families have never asked their counsel to make. Deferred tax still carries interest and still has to be paid; the model shows only what is due at the deadline.

## How far the number moves

Cash to arrange, by the volatility of the liquid portfolio, the shape of the distribution, and how sure the family wants to be:

| Liquid volatility | 19 in 20, normal | 19 in 20, fat tails | 99 in 100, normal | 99 in 100, fat tails |
|---|---|---|---|---|
| 10% a year | $7,261,282 | $7,190,956 | $7,619,092 | $7,770,760 |
| 15% a year | $7,691,926 | $7,586,440 | $8,228,638 | $8,456,146 |
| 20% a year | $8,122,570 | $7,981,918 | $8,838,184 | $9,141,526 |

Fat tails lower the figure at 19 in 20 and raise it at 99 in 100. A fat-tailed distribution with the same volatility has more quiet periods and worse disasters, so it matters only to a family that wants to be nearly certain. The whole range is $7.2 million to $9.1 million: the assumption changes the answer by a quarter, and the installment question changes it by all of it.

## How far to trust the simulation

| | Cash to arrange |
|---|---|
| Closed form, normal moves | $7,682,038 |
| Simulation, 20,000 periods | $7,691,926 |
| Five other random seeds | $7,663,162 to $7,696,000 |

Where an exact answer exists the simulation is checked against it, and a test fails if they differ by more than half a percent.

## How it works

- **The tax** is 40% of the gross estate less debts and the exclusion available. With no prior taxable gifts, the unified credit absorbs the lower brackets, so the top rate applies to everything above the exclusion.
- **The bill is fixed at the date of death.** A fall in values afterwards shrinks the cash and the sale proceeds, not the tax.
- **A forced sale costs a discount.** Each building has a number of months it needs for an unhurried sale. If the deadline is shorter, the price is cut in proportion.
- **Buildings sell whole, in an agreed order,** until the gap is covered. If every building is sold and tax is still owed, the model reports the amount as unfunded.
- **The amount to arrange needs no search.** A sale is forced exactly when the amount due exceeds the cash:

  ```
  shortfall = tax due at the deadline - liquid assets x (1 - fall)
  to arrange = shortfall at the 95th percentile of the fall
  ```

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
| Fat tails | Student-t, four degrees of freedom, same volatility |

Volatility is scaled to nine months by the square root of time. A rise in values is counted as no change, because counting on one would flatter the result.

## What the model leaves out

It is a teaching model. A real estate plan turns on things it does not attempt:

- State estate and inheritance taxes.
- Deductions, prior taxable gifts, and valuation discounts. Selling costs that are necessary to pay the tax can be deductible; the model ignores that.
- The first spouse's unused exclusion is fixed at the amount in the year of the first death. The model simply uses two 2026 exclusions.
- The alternate valuation date (six months after death).
- The rest of the installment election: the interest, the payment schedule, the events that end the deferral, and the lien or bond the government can require. The business amount is taken as each active building's value less the debt secured on it; the statute's own definition is more detailed.
- Extensions of time to pay.
- How insurance held outside the estate reaches the estate. The trust cannot simply pay the tax; it usually lends to the estate or buys assets from it. The model treats the proceeds as available cash. It also ignores the premiums.
- Interest on the credit line, and the fact that a credit line is borrowed and has to be repaid.
- Income tax on the sales. Basis generally steps up at death, so the gain on a sale soon afterwards is usually small; the model treats it as zero.
- Partial sales, refinancing a building instead of selling it, and buyers within the family.

## Sources for the federal figures

- Basic exclusion amount of $15,000,000 for 2026: IRS, "What's new: estate and gift tax", https://www.irs.gov/businesses/small-businesses-self-employed/whats-new-estate-and-gift-tax
- Return due nine months after the date of death: IRS, "Frequently asked questions on estate taxes", https://www.irs.gov/businesses/small-businesses-self-employed/frequently-asked-questions-on-estate-taxes
- Top rate of 40%: Internal Revenue Code section 2001(c).
- Installment election, the 35% test, the proportional share and the exclusion of passive assets: Internal Revenue Code section 6166, https://www.law.cornell.edu/uscode/text/26/6166
- When real property is an active business: Revenue Ruling 2006-34.

## Not advice

This is an illustration of method. It is not tax, legal or investment advice, and it is not a substitute for the family's own counsel and CPA.

J.R. Barbieri · MIT licence
