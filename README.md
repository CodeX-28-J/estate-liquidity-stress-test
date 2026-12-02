# Estate liquidity stress test

A family's wealth is mostly property. When the second parent dies, the federal estate tax is due nine months later. This model answers three questions:

1. Will there be cash to pay it?
2. If not, what does the shortfall cost when buildings have to be sold against a deadline?
3. How much cash has to be arranged in advance so that no building is sold at all?

One Python file, no dependencies, one invented family. No figure comes from any real family.

```
python estate_liquidity.py        # prints every table below
python -m unittest -v             # thirty-four checks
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

**$7,675,960.** That is the cash to arrange so that no building has to be sold in 19 periods out of 20. It is $1,275,960 more than the gap in a calm market, because the liquid portfolio that was meant to help pay the bill can fall in the same nine months.

![Chance a building must be sold, by cash arranged before death](docs/forced-sale-curve.svg)

A family that arranges exactly the $6,400,000 gap is covered only in the periods when markets do not fall.

## What each arrangement does

| Arranged before death | Gap | Buildings sold | Value given up | Chance of a forced sale | Value given up, 95th percentile |
|---|---|---|---|---|---|
| Nothing | $6,400,000 | 1 | $1,634,000 | 100% | $3,034,884 |
| Credit line, $5M | $1,400,000 | 1 | $1,634,000 | 100% | $1,634,000 |
| Insurance outside the estate, $7M | $0 | 0 | $0 | 22% | $1,633,851 |
| Both | $0 | 0 | $0 | 0% | $0 |

The first three columns hold values unchanged after death. The last two come from 20,000 simulated nine-month periods in which property and liquid assets move together.

- **A credit line alone does not save the building.** It cuts the gap to $1,400,000, but a building cannot be sold in part, so the same one is sold at the same discount. It does cap the bad years.
- **Insurance sized to the calm-market gap fails about one time in five.**
- For a property family, downside protection is not a market instrument. It is liquidity arranged while both parents are alive.

## Two elections that change the answer

The model was put through the objections an estate planner, a CPA and a tax attorney would raise, each tied to the authority it rests on. Two of them change the number.

### Paying in installments

When a closely held business is more than 35% of the adjusted gross estate, the same share of the tax can be paid over years instead of at nine months (section 6166). Rental property counts only if it is run as an active business. In Revenue Ruling 2006-34 the owner whose staff advertised, showed the property, negotiated leases, collected rent and arranged repairs had a business; the owner of a building on a net lease, where the tenant did all the maintenance, did not.

| Which buildings are an active business | Share of the estate | Election allowed | Due at nine months | Cash to arrange |
|---|---|---|---|---|
| None | 0% | No | $12,400,000 | $7,675,960 |
| Apartment block | 23% | No | $12,400,000 | $7,675,960 |
| Apartment block and retail strip | 39% | Yes | $7,622,951 | $2,898,911 |
| All four rented buildings | 82% | Yes | $2,236,066 | $0 |

The test is a line, not a slope. One actively run building at 23% defers nothing. A second takes the family over 35% and cuts the cash to arrange by $4.8 million. Deferred tax still carries interest and still has to be paid; the model shows only what is due at the deadline.

### Valuing the estate six months after death

The executor may value the whole estate six months after death, but only if that lowers both the gross estate and the tax (section 2032). It is all or nothing: a building that rose is revalued along with the portfolio that fell.

| Valuation | Cash to arrange |
|---|---|
| Date of death | $7,675,960 |
| Six months after death, when lower | $7,125,652 |

The election lowers the bill in half of the simulated periods, and they are the bad ones, so it takes $550,308 off the cash to arrange. The headline figure above does not count on it: it depends on appraisals that show the decline, and property appraisals move slowly.

## How far the number moves

Cash to arrange, by the volatility of the liquid portfolio, the shape of the distribution, and how sure the family wants to be:

| Liquid volatility | 19 in 20, normal | 19 in 20, fat tails | 99 in 100, normal | 99 in 100, fat tails |
|---|---|---|---|---|
| 10% a year | $7,250,638 | $7,180,612 | $7,605,664 | $7,776,376 |
| 15% a year | $7,675,960 | $7,570,924 | $8,208,496 | $8,464,570 |
| 20% a year | $8,101,276 | $7,961,230 | $8,811,334 | $9,152,758 |

Fat tails lower the figure at 19 in 20 and raise it at 99 in 100. A fat-tailed distribution with the same volatility has more quiet periods and worse disasters, so it matters only to a family that wants to be nearly certain. The market assumptions move the answer by about a quarter. The installment question can move it by all of it.

## How far to trust the simulation

| | Cash to arrange |
|---|---|
| Closed form, normal moves | $7,682,038 |
| Simulation, 20,000 periods | $7,675,960 |
| Five other random seeds | $7,653,358 to $7,689,196 |

Where an exact answer exists the simulation is checked against it, and a test fails if they differ by more than half a percent. A second test fails if any dollar figure in this file is not printed by the model.

## Objections a reviewer would raise

| Reviewer | Objection | Authority | What the model does |
|---|---|---|---|
| Tax attorney | The bill is not fixed at death. The estate can be valued six months later. | Section 2032(a) and (c) | Modelled as an election; shown separately and kept out of the headline. |
| Tax attorney | Rental buildings are passive assets and do not qualify for installments. | Section 6166(b)(9); Rev. Rul. 2006-34 | Each building carries an active-business flag. The model does not decide the question. |
| Tax attorney | The government can ask for security for the deferred tax. | Section 6324A; Estate of Roski, 128 T.C. 113 (2007) | Not modelled. Listed as a limit. |
| Estate planner | Insurance in a trust cannot be made to pay the estate tax without being pulled into the estate. | Treas. Reg. section 20.2042-1(b)(1) | Treated as cash on the footing that the trust lends to the estate or buys a building from it at fair value. |
| Estate planner | The first spouse's unused exclusion is frozen at the first death. | Section 2010(c)(4) | Not modelled. Two 2026 exclusions are used; listed as a limit. |
| CPA | Deferred tax carries interest: 2% on a first slice and 45% of the usual rate above it. | Section 6601(j) | Not modelled. Only the amount due at nine months is shown. |
| CPA | Borrowing to pay the tax is not free, and the interest is deductible only if the loan was necessary. | Estate of Graegin, T.C. Memo. 1988-477; Estate of Koons (11th Cir.); proposed regulations of June 28, 2022 | The credit line is treated as cash. Interest and its deduction are not modelled. |

This is a review by role against published authority. It is not an opinion from a licensed professional.

## How it works

- **The tax** is 40% of the gross estate less debts and the exclusion available. With no prior taxable gifts, the unified credit absorbs the lower brackets, so the top rate applies to everything above the exclusion.
- **Each period is drawn in two steps:** the move to the six-month valuation date, then the move from there to the nine-month deadline.
- **A forced sale costs a discount.** Each building has a number of months it needs for an unhurried sale. If the deadline is shorter, the price is cut in proportion.
- **Buildings sell whole, in an agreed order,** until the gap is covered. If every building is sold and tax is still owed, the model reports the amount as unfunded.
- **The amount to arrange needs no search.** A sale is forced exactly when the amount due exceeds the cash:

  ```
  shortfall = tax due at the deadline - liquid assets x (1 - fall)
  to arrange = the 95th percentile of the shortfall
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

Volatility is scaled by the square root of time. By the deadline a rise in values is counted as no change, because counting on one to pay the bill would flatter the result. At six months the move keeps its sign, since the alternate valuation is only elected when values are lower.

## What the model leaves out

It is a teaching model. A real estate plan turns on things it does not attempt:

- State estate and inheritance taxes.
- Deductions, prior taxable gifts, and valuation discounts. Selling costs that are necessary to pay the tax can be deductible; the model ignores that.
- The first spouse's unused exclusion is fixed at the amount in the year of the first death. The model simply uses two 2026 exclusions.
- A building sold within six months of death is valued, under the alternate valuation, at its sale price. The model's sales happen at the deadline, so this does not arise.
- The rest of the installment election: the interest, the payment schedule, the events that end the deferral, and the security the government can require. The business amount is taken as each active building's value less the debt secured on it; the statute's own definition is more detailed.
- Extensions of time to pay.
- The premiums on the insurance.
- Interest on the credit line, whether it is deductible, and the fact that a credit line is borrowed and has to be repaid.
- Income tax on the sales. Basis generally steps up at death, so the gain on a sale soon afterwards is usually small; the model treats it as zero.
- Partial sales, refinancing a building instead of selling it, and buyers within the family.

## Sources

- Basic exclusion amount of $15,000,000 for 2026: IRS, "What's new: estate and gift tax", https://www.irs.gov/businesses/small-businesses-self-employed/whats-new-estate-and-gift-tax
- Return due nine months after the date of death: IRS, "Frequently asked questions on estate taxes", https://www.irs.gov/businesses/small-businesses-self-employed/frequently-asked-questions-on-estate-taxes
- Top rate of 40%: Internal Revenue Code section 2001(c).
- Alternate valuation: Internal Revenue Code section 2032, https://www.law.cornell.edu/uscode/text/26/2032
- Installment election: Internal Revenue Code section 6166, https://www.law.cornell.edu/uscode/text/26/6166
- When real property is an active business: Revenue Ruling 2006-34, 2006-1 C.B. 1171.
- Interest on deferred estate tax: Internal Revenue Code section 6601(j), https://www.law.cornell.edu/uscode/text/26/6601
- Insurance receivable for the benefit of the estate: Treasury Regulation section 20.2042-1(b)(1).

## Not advice

This is an illustration of method. It is not tax, legal or investment advice, and it is not a substitute for the family's own counsel and CPA.

J.R. Barbieri · MIT licence
