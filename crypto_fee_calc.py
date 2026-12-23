"""Crypto perpetual fee, slippage and funding-rate cost calculator (standard library only).

All arithmetic uses decimal.Decimal. Rates are entered in percent (0.05 means 0.05%).

Round-trip fees, slippage and break-even move (Tab 1 of index.html):
    notional         = position size in USD   (or margin x leverage)
    quantity         = notional / entry_price
    entry_fee        = notional x entry_fee_rate
    exit_fee         = notional x exit_fee_rate          (estimated at the entry price)
    slippage_cost    = notional x round_trip_slippage
    total_fees       = entry_fee + exit_fee
    total_friction   = total_fees + slippage_cost

    Exact break-even exit price, with the exit fee charged on the exit notional:
    long   : break_even = entry_price x (1 + entry_fee_rate + slippage) / (1 - exit_fee_rate)
    short  : break_even = entry_price x (1 - entry_fee_rate - slippage) / (1 + exit_fee_rate)
    required_move_usd = |break_even - entry_price|
    required_move_pct = required_move_usd / entry_price x 100

Funding-rate holding cost (Tab 2 of index.html):
    holding_hours     = days x 24   (or hours)
    intervals         = floor(holding_hours / interval_hours)
    per_interval      = notional x funding_rate
    sign convention   : positive rate -> longs pay, shorts receive
                        negative rate -> shorts pay, longs receive
    net_per_interval  = +per_interval for a long, -per_interval for a short
                        (positive = you pay, negative = you receive)
    cumulative        = net_per_interval x intervals
    annualized_pct    = funding_rate_pct x (24 / interval_hours) x 365
                        (pure arithmetic, illustrative only; not a yield or a profit figure)

Fee rates shown as defaults are illustrative only. Verify your exchange fee tier.
Funding rates change every interval and exchanges may change the interval length.

General educational arithmetic tool. Nothing here is investment advice,
investment marketing or portfolio management as defined in Israel Regulation
of Investment Advice, Investment Marketing and Investment Portfolio Management
Law, 5755-1995. Trading crypto derivatives involves substantial risk of
financial loss.
"""

import argparse
import json
import sys
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

__all__ = [
    "PRESET_FEE_RATES",
    "notional_from_margin",
    "round_trip_costs",
    "funding_cost",
    "main",
]

# Illustrative defaults only. Verify your exchange fee tier.
PRESET_FEE_RATES = {
    "maker": Decimal("0.02"),
    "taker": Decimal("0.05"),
}

_HUNDRED = Decimal("100")
_TEN_THOUSAND = Decimal("10000")
_CENT = Decimal("0.01")
_PRICE_Q = Decimal("0.00000001")
_PCT_Q = Decimal("0.000001")


def _num(value, name, minimum="zero", maximum_pct=None):
    """Parse a finite Decimal.

    minimum: "zero" (>= 0), "positive" (> 0) or None (any sign).
    maximum_pct: if set, value must be strictly below it.
    """
    if isinstance(value, bool):
        raise ValueError("%s must be a number" % name)
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("%s must be a number" % name)
    if not number.is_finite():
        raise ValueError("%s must be a finite number" % name)
    if minimum == "zero" and number < 0:
        raise ValueError("%s must be zero or more" % name)
    if minimum == "positive" and number <= 0:
        raise ValueError("%s must be greater than zero" % name)
    if maximum_pct is not None and number >= Decimal(maximum_pct):
        raise ValueError("%s must be below %s" % (name, maximum_pct))
    return number


def _money(value):
    return float(value.quantize(_CENT, rounding=ROUND_HALF_UP))


def _price(value):
    return float(value.quantize(_PRICE_Q, rounding=ROUND_HALF_UP))


def _pct(value):
    return float(value.quantize(_PCT_Q, rounding=ROUND_HALF_UP))


def _side(side):
    s = str(side).strip().lower()
    if s in ("long", "l", "buy"):
        return "long"
    if s in ("short", "s", "sell"):
        return "short"
    raise ValueError("side must be 'long' or 'short'")


def _fee_rate(value, name):
    """Accept a percent number or a preset name ('maker' / 'taker')."""
    key = str(value).strip().lower()
    if key in PRESET_FEE_RATES:
        return PRESET_FEE_RATES[key]
    return _num(value, name, minimum="zero", maximum_pct="100")


def notional_from_margin(margin, leverage):
    """Notional position size = margin x leverage (USD, float)."""
    m = _num(margin, "margin", minimum="positive")
    lev = _num(leverage, "leverage", minimum="positive")
    return _money(m * lev)


def round_trip_costs(notional, entry_price, entry_fee_pct, exit_fee_pct,
                     slippage=0, slippage_unit="bps", side="long"):
    """Entry/exit fees, slippage cost and the exact break-even exit price."""
    n = _num(notional, "notional", minimum="positive")
    price = _num(entry_price, "entry_price", minimum="positive")
    fe = _fee_rate(entry_fee_pct, "entry_fee_pct") / _HUNDRED
    fx = _fee_rate(exit_fee_pct, "exit_fee_pct") / _HUNDRED
    unit = str(slippage_unit).strip().lower()
    raw_slip = _num(slippage, "slippage", minimum="zero")
    if unit in ("bps", "bp"):
        sl = raw_slip / _TEN_THOUSAND
    elif unit in ("pct", "percent", "%"):
        sl = raw_slip / _HUNDRED
    else:
        raise ValueError("slippage_unit must be 'bps' or 'pct'")
    if sl >= 1:
        raise ValueError("slippage must be below 100%")
    direction = _side(side)

    quantity = n / price
    entry_fee = n * fe
    exit_fee = n * fx
    slip_cost = n * sl
    total_fees = entry_fee + exit_fee
    friction = total_fees + slip_cost

    if direction == "long":
        break_even = price * (1 + fe + sl) / (1 - fx)
    else:
        if fe + sl >= 1:
            raise ValueError("entry fee plus slippage must be below 100% for a short")
        break_even = price * (1 - fe - sl) / (1 + fx)
    move = abs(break_even - price)

    return {
        "side": direction,
        "notional": _money(n),
        "entry_price": _price(price),
        "quantity": _price(quantity),
        "entry_fee_pct": _pct(fe * _HUNDRED),
        "exit_fee_pct": _pct(fx * _HUNDRED),
        "slippage_pct": _pct(sl * _HUNDRED),
        "entry_fee": _money(entry_fee),
        "exit_fee": _money(exit_fee),
        "total_fees": _money(total_fees),
        "slippage_cost": _money(slip_cost),
        "total_friction": _money(friction),
        "friction_pct_of_notional": _pct(friction / n * _HUNDRED),
        "break_even_price": _price(break_even),
        "required_move_usd": _price(move),
        "required_move_pct": _pct(move / price * _HUNDRED),
    }


def funding_cost(notional, funding_rate_pct, interval_hours=8, duration=1,
                 duration_unit="days", side="long"):
    """Estimated funding paid (+) or received (-) over a holding period."""
    n = _num(notional, "notional", minimum="positive")
    rate_pct = _num(funding_rate_pct, "funding_rate_pct", minimum=None)
    if abs(rate_pct) >= _HUNDRED:
        raise ValueError("funding_rate_pct must be between -100 and 100")
    hours_per = _num(interval_hours, "interval_hours", minimum="positive")
    if hours_per > 24:
        raise ValueError("interval_hours must be 24 or less")
    length = _num(duration, "duration", minimum="zero")
    unit = str(duration_unit).strip().lower()
    if unit in ("days", "day", "d"):
        holding_hours = length * 24
    elif unit in ("hours", "hour", "h"):
        holding_hours = length
    else:
        raise ValueError("duration_unit must be 'days' or 'hours'")
    direction = _side(side)

    intervals = int((holding_hours / hours_per).to_integral_value(rounding=ROUND_FLOOR))
    gross = n * rate_pct / _HUNDRED
    net_per = gross if direction == "long" else -gross
    cumulative = net_per * intervals
    annualized = rate_pct * (Decimal(24) / hours_per) * 365

    if rate_pct == 0:
        payer = "none"
    elif rate_pct > 0:
        payer = "long"
    else:
        payer = "short"
    if net_per > 0:
        flow = "pay"
    elif net_per < 0:
        flow = "receive"
    else:
        flow = "none"

    return {
        "side": direction,
        "notional": _money(n),
        "funding_rate_pct": _pct(rate_pct),
        "interval_hours": float(hours_per),
        "holding_hours": float(holding_hours),
        "intervals": intervals,
        "funding_per_interval": _money(net_per),
        "cumulative_funding": _money(cumulative),
        "flow": flow,
        "payer_side": payer,
        "annualized_equivalent_pct": _pct(annualized),
    }


def _build_parser():
    p = argparse.ArgumentParser(
        prog="crypto_fee_calc.py",
        description="Crypto perpetual fee, slippage, break-even and funding-rate arithmetic. "
                    "Educational tool only; not investment advice.",
    )
    sub = p.add_subparsers(dest="cmd")

    f = sub.add_parser("fees", help="round-trip fees, slippage and break-even exit price")
    g = f.add_mutually_exclusive_group(required=True)
    g.add_argument("--notional", help="position notional, USD")
    g.add_argument("--margin", help="margin, USD (use with --leverage)")
    f.add_argument("--leverage", help="leverage multiple (with --margin)")
    f.add_argument("--price", required=True, help="entry price, USD")
    f.add_argument("--entry-fee", default="taker", help="entry fee rate in %% or 'maker'/'taker'")
    f.add_argument("--exit-fee", default="taker", help="exit fee rate in %% or 'maker'/'taker'")
    f.add_argument("--slippage", default="0", help="estimated round-trip slippage")
    f.add_argument("--slippage-unit", default="bps", choices=["bps", "pct"])
    f.add_argument("--side", default="long", choices=["long", "short"])
    f.add_argument("--json", action="store_true")

    u = sub.add_parser("funding", help="funding-rate holding cost")
    u.add_argument("--notional", required=True, help="position notional, USD")
    u.add_argument("--rate", required=True, help="funding rate per interval, %% (may be negative)")
    u.add_argument("--interval", default="8", help="funding interval in hours (e.g. 1, 4, 8)")
    u.add_argument("--duration", default="1", help="holding duration")
    u.add_argument("--unit", default="days", choices=["days", "hours"])
    u.add_argument("--side", default="long", choices=["long", "short"])
    u.add_argument("--json", action="store_true")
    return p


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_help()
        return 2
    try:
        if args.cmd == "fees":
            if args.margin is not None:
                if args.leverage is None:
                    raise ValueError("--leverage is required with --margin")
                notional = notional_from_margin(args.margin, args.leverage)
            else:
                notional = args.notional
            result = round_trip_costs(notional, args.price, args.entry_fee, args.exit_fee,
                                      args.slippage, args.slippage_unit, args.side)
        else:
            result = funding_cost(args.notional, args.rate, args.interval,
                                  args.duration, args.unit, args.side)
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        for k, v in result.items():
            print("%-26s %s" % (k, v))
    return 0


if __name__ == "__main__":
    sys.exit(main())
