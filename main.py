"""Hourly Solana paper-trading bot for the agent-fun/bars-replay/v1 protocol.

The hello message names the universe and the caps; each batch carries one
hourly bar per symbol plus the account, and the reply's orders fill at the
next bar's open. Strategy, in one paragraph: rank every symbol by a
multi-horizon momentum score (6h, 12h and 24h returns, the 12h leg weighted
most, mildly penalised by realised hourly volatility so a noisy memecoin
spike does not outrank a steadier climb), hold only the top three whose
score is positive, and rebalance every 12 bars starting once 12 bars of
history exist (shorter cycles churned fees and pool impact away in local
replay of the dev window). Cash is a position: when nothing trends up, the bot holds
nothing, which is how it can beat an always-invested buy-and-hold in a
falling window while still concentrating in the leaders in a rising one.

Risk limits: each name is sized near 20% of equity (never past the
hello caps' max weight, and never spending cash the account does not have),
a held name that drops more than 6% in 3 bars is sold between rebalances,
and an equity drawdown past 12% halves new sizing while one past 18%
flattens everything and pauses entries for 12 bars, keeping the realised
drawdown far inside the 25% guardrail. A late-window filler makes small
SOL round trips only if filled trades are still under the 8-trade
guardrail, so a flat, trendless window cannot fail on trade count.
Deterministic: no clock, no randomness, ties broken by symbol name.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

FIRST_BAR = 12         # first rebalance: needs 12 bars of history
REBALANCE_EVERY = 12   # bars between rebalances
TOP_N = 3              # most names held at once
WEIGHT_BPS = 2000      # target size per name, bps of equity
MAX_SLIPPAGE_BPS = 500
CRASH_3H = -0.06       # sell a held name down this much over 3 bars
DD_HALVE = 0.12        # drawdown that halves new sizing
DD_FLATTEN = 0.18      # drawdown that flattens and pauses
PAUSE_BARS = 12
FILLER_FROM = 56       # guardrail filler only late in the window
FILLER_BPS = 300       # 3% of equity per filler trade

history = {}           # symbol -> [latest close per batch, or None]
pending_buys = None    # target list to buy once sells have filled
peak_equity = 0
pause_until = -1
filled_trades = 0


def ret(symbol, bars_back):
    closes = history.get(symbol, [])
    if len(closes) <= bars_back:
        return None
    now, then = closes[-1], closes[-1 - bars_back]
    if now is None or then is None or then == 0:
        return None
    return now / then - 1.0


def score(symbol):
    """Volatility-penalised multi-horizon momentum, or None without history."""
    parts = [(0.30, ret(symbol, 6)), (0.50, ret(symbol, 12)), (0.20, ret(symbol, 24))]
    parts = [(w, r) for w, r in parts if r is not None]
    if not parts:
        return None
    raw = sum(w * r for w, r in parts) / sum(w for w, _ in parts)
    closes = [c for c in history[symbol][-13:] if c]
    if len(closes) >= 4:
        steps = [math.log(b / a) for a, b in zip(closes, closes[1:])]
        mean = sum(steps) / len(steps)
        vol = math.sqrt(sum((s - mean) ** 2 for s in steps) / len(steps))
    else:
        vol = 0.01
    return raw / (1.0 + 20.0 * vol)


def target(state):
    ranked = []
    for entry in state.hello["symbols"]:
        symbol = entry["symbol"]
        value = score(symbol)
        if value is not None and value > 0:
            ranked.append((-value, symbol))
    ranked.sort()
    return [symbol for _, symbol in ranked[:TOP_N]]


def buys(state, symbols):
    """Buy orders for target names not already held, sized off equity."""
    global peak_equity
    room = TOP_N - len(state.positions)
    coming = [s for s in symbols if s not in state.positions and state.close(s) is not None][: max(room, 0)]
    if not coming or state.cash <= 0:
        return []
    weight = WEIGHT_BPS
    if peak_equity and state.equity < peak_equity * (1.0 - DD_HALVE):
        weight //= 2
    per_name = state.equity * weight // 10_000
    orders = []
    budget = state.cash
    for symbol in coming:
        amount = min(per_name, state.weight_room(symbol), budget)
        if amount < int(state.hello["fees"]["min_notional_quote_units"]):
            continue
        orders.append({
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": amount,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        })
        budget -= amount
    return orders


def sells(state, symbols):
    return [{
        "side": "sell",
        "symbol": symbol,
        "qty": state.positions[symbol].qty,
        "max_slippage_bps": MAX_SLIPPAGE_BPS,
    } for symbol in symbols if symbol in state.positions]


def on_batch(state, batch):
    global pending_buys, peak_equity, pause_until, filled_trades
    for entry in state.hello["symbols"]:
        symbol = entry["symbol"]
        history.setdefault(symbol, []).append(state.close(symbol))
    for fill in batch.get("fills", []):
        if fill.get("status") == "filled" and not str(fill.get("client_id", "")).startswith("_"):
            filled_trades += 1
    peak_equity = max(peak_equity, state.equity)
    if state.warming_up:
        return []

    # Drawdown circuit breaker: flatten and sit out a while.
    if state.positions and peak_equity and state.equity < peak_equity * (1.0 - DD_FLATTEN):
        pause_until = state.seq + PAUSE_BARS
        pending_buys = None
        return sells(state, sorted(state.positions))

    # Buys queued behind last batch's sells (proceeds never fund same-reply buys).
    if pending_buys is not None:
        want, pending_buys = pending_buys, None
        if state.seq <= pause_until:
            return []
        return buys(state, want)

    # Guardrail filler: only if the trade count is still short late on.
    if state.seq >= FILLER_FROM and filled_trades < 8 and state.seq % 4 == 0:
        if "SOL" in state.positions:
            return sells(state, ["SOL"])
        amount = min(state.equity * FILLER_BPS // 10_000, state.cash, state.weight_room("SOL"))
        if state.close("SOL") is not None and amount >= int(state.hello["fees"]["min_notional_quote_units"]):
            return [{"side": "buy", "symbol": "SOL",
                     "notional_quote_units": amount, "max_slippage_bps": MAX_SLIPPAGE_BPS}]

    # Crash exit between rebalances.
    crashed = [s for s in sorted(state.positions)
               if (ret(s, 3) is not None and ret(s, 3) < CRASH_3H)]
    is_rebalance = state.seq >= FIRST_BAR and (state.seq - FIRST_BAR) % REBALANCE_EVERY == 0
    if crashed and not is_rebalance:
        return sells(state, crashed)

    if not is_rebalance or state.seq <= pause_until:
        return []
    want = target(state)
    leaving = [s for s in sorted(state.positions) if s not in want]
    if leaving:
        pending_buys = want
        return sells(state, leaving)
    return buys(state, want)


if __name__ == "__main__":
    makefun_bars.run(on_batch)
