# crypto-perp-fee-slippage-calculator

A small crypto perpetual contract fee, slippage, break-even and funding-rate cost calculator. One self-contained bilingual web page (Hebrew / English) plus a pure Python standard library module. No dependencies, MIT licence.

> General educational arithmetic tool, not investment advice. It does not connect to any exchange or platform, sends no data anywhere and does not place orders.

## What is in the box

| File | What it does |
|---|---|
| `index.html` | Interactive calculator. Open it in any browser, works offline. Hebrew (RTL) / English (LTR) toggle. No external assets, no cookies, no tracking. |
| `crypto_fee_calc.py` | The same arithmetic as a Python library and command line tool, using `decimal.Decimal`. |
| `test_crypto_fee_calc.py` | `unittest` suite. |

## Formulas

Rates are entered in percent (`0.05` means 0.05%). Slippage can be entered in basis points (`2` bps = 0.02%) or percent.

Round-trip fees, slippage and break-even move:

```
notional          = position size in USD          (or margin x leverage)
entry_fee         = notional x entry_fee_rate
exit_fee          = notional x exit_fee_rate      (estimated at the entry price)
slippage_cost     = notional x round_trip_slippage
total_fees        = entry_fee + exit_fee
total_friction    = total_fees + slippage_cost
```

Exact break-even exit price, with the exit fee charged on the exit notional:

```
long   break_even = entry_price x (1 + entry_fee_rate + slippage) / (1 - exit_fee_rate)
short  break_even = entry_price x (1 - entry_fee_rate - slippage) / (1 + exit_fee_rate)
required_move_usd = |break_even - entry_price|
required_move_pct = required_move_usd / entry_price x 100
```

Funding-rate holding cost:

```
intervals          = floor(holding_hours / interval_hours)
per_interval       = notional x funding_rate
net_per_interval   = +per_interval for a long, -per_interval for a short
                     (positive = you pay, negative = you receive)
cumulative         = net_per_interval x intervals
annualized_pct     = funding_rate_pct x (24 / interval_hours) x 365
```

Positive funding: longs pay, shorts receive. Negative funding: shorts pay, longs receive. Funding rates change every interval and exchanges use different interval lengths (for example 1h, 4h or 8h), which they may change. The annualized figure is pure arithmetic and illustrative only. It is not a yield, a return or a profit figure.

## Fee presets

`maker` = 0.02% and `taker` = 0.05% are illustrative defaults only. Fee tiers differ between exchanges and accounts. Always verify your own exchange fee tier.

## Use

Command line:

```
python crypto_fee_calc.py fees --notional 10000 --price 60000 --slippage 2 --json
python crypto_fee_calc.py fees --margin 1000 --leverage 10 --price 60000 --entry-fee maker --exit-fee taker --side short
python crypto_fee_calc.py fees --notional 5000 --price 2500 --entry-fee 0.04 --exit-fee 0.04 --slippage 0.05 --slippage-unit pct
python crypto_fee_calc.py funding --notional 10000 --rate 0.01 --interval 8 --duration 7 --unit days --json
python crypto_fee_calc.py funding --notional 10000 --rate -0.005 --interval 4 --duration 30 --unit hours --side long
```

As a library:

```python
from crypto_fee_calc import round_trip_costs, funding_cost, notional_from_margin

round_trip_costs(10000, 60000, 0.05, 0.05, 2, "bps", "long")["break_even_price"]   # 60072.03601801
notional_from_margin(1000, 10)                                                     # 10000.0
funding_cost(10000, 0.01, 8, 7, "days", "long")["cumulative_funding"]              # 21.0
```

A zero or negative notional, price, margin or leverage, a negative fee or slippage, a fee rate of 100% or more, a funding interval outside 0 to 24 hours, a non-number or an unknown side or unit raises `ValueError`. The CLI prints `error: ...` and exits with code 1.

## Example: $10,000 notional, entry at $60,000

Illustrative 0.05% taker fee on entry and exit, 2 bps (0.02%) round-trip slippage:

| Item | Long | Short |
|---|---|---|
| Entry fee | $5.00 | $5.00 |
| Exit fee (at entry price) | $5.00 | $5.00 |
| Slippage cost | $2.00 | $2.00 |
| Total execution friction | $12.00 | $12.00 |
| Break-even exit price | $60,072.04 | $59,928.04 |
| Required move | 0.12006% | 0.11994% |

Leverage does not change the fee rate but does change the notional: $1,000 of margin at 10x is a $10,000 position, so the fees above are 1.2% of that margin.

## Example: funding on $10,000 notional

| Rate per interval | Interval | Holding | Side | Intervals | Cumulative | Annualized equivalent |
|---|---|---|---|---|---|---|
| +0.01% | 8h | 7 days | Long | 21 | +$21.00 (pay) | 10.95% |
| +0.01% | 8h | 7 days | Short | 21 | -$21.00 (receive) | 10.95% |
| -0.005% | 4h | 30 hours | Long | 7 | -$3.50 (receive) | -10.95% |

The rate is assumed constant here. In practice it changes every interval.

## Tests

```
python -m unittest discover -v
```

## Disclaimer

Nothing here is investment advice, investment marketing or portfolio management as defined in Israel Regulation of Investment Advice, Investment Marketing and Investment Portfolio Management Law, 5755-1995. Educational arithmetic tool only. Trading crypto derivatives involves substantial risk of financial loss.

מידע כללי ולימודי בלבד. אין בו ייעוץ השקעות, שיווק השקעות או ניהול תיקי השקעות לפי חוק הסדרת העיסוק בייעוץ השקעות, בשיווק השקעות ובניהול תיקי השקעות, התשנ"ה-1995. כלי חישוב מתמטי בלבד. מסחר בנגזרי קריפטו כרוך בסיכון משמעותי להפסד כספי.

## Licence

MIT, (c) 2026 PURPLEDGE TECHNOLOGIES LTD. See `LICENSE`.

Published by [PURPLEDGE TECHNOLOGIES LTD](https://purpledge.io).
