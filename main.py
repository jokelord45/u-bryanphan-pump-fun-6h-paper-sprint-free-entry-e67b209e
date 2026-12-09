"""Pump.fun 6H paper sprint bot: filtered momentum, fast recycling exits.

Paper money only. Deterministic: no clock, no randomness, no network.
Buys only curves showing broad, recent buy pressure with enough real
reserve that the 1%-of-reserve order cap still allows a meaningful
(>=0.01 SOL) round trip. Exits on take-profit, stop-loss, a trailing
stop once in profit, or a time stop, so slots recycle toward the
20-coin round-trip guardrail.
"""
import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL
MIN_RESERVE = int(1.5 * SOL)
MAX_RESERVE = 70 * SOL
MAX_STAKE = int(0.25 * SOL)
MIN_STAKE = int(0.012 * SOL)
WINDOW = 160          # slots of flow history kept per mint (~64s)
TAKE_PROFIT = 1.06
STOP_LOSS = 0.95
TRAIL_ARM = 1.04
TRAIL_DROP = 0.97
SOFT_TIME = 200       # slots before a flat position is cut
HARD_TIME = 600

# mint -> deque of (slot, price, is_buy, quote_lamports, user)
flow = {}
last_seen = {}
entries = {}          # mint -> count of buys sent
cooldown_until = {}
held_since = {}       # mint -> slot first seen held
peak_ratio = {}
round_trips = 0
first_slot = None


def price_of(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return None
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def prune(slot, state):
    stale = [m for m, s in last_seen.items()
             if slot - s > 4000 and m not in state.positions]
    for m in stale:
        flow.pop(m, None)
        last_seen.pop(m, None)


def record(state, batch):
    slot = batch["slot"]
    for e in batch["events"]:
        mint = e.get("mint")
        if not mint:
            continue
        last_seen[mint] = slot
        if e.get("event") != "TradeEvent":
            continue
        curve = state.curves.get(mint)
        p = price_of(curve)
        if p is None:
            continue
        q = flow.setdefault(mint, deque())
        amt = int(e.get("quote_amount") or e.get("sol_amount") or 0)
        q.append((e.get("slot", slot), p, bool(e.get("is_buy")), amt,
                  e.get("user", "")))
        while q and slot - q[0][0] > WINDOW:
            q.popleft()


def momentum_ok(mint, slot, relaxed):
    # Accumulation, not breakout-chasing: broad buy pressure while price
    # is still roughly flat (dev-window simulation showed chasing an
    # already-extended move loses after the ~1.25% round-trip fees).
    q = flow.get(mint)
    if not q or len(q) < (5 if relaxed else 8):
        return False
    buys = [t for t in q if t[2]]
    sells = [t for t in q if not t[2]]
    buy_vol = sum(t[3] for t in buys)
    sell_vol = sum(t[3] for t in sells)
    if buy_vol <= 0 or buy_vol < (1.4 if relaxed else 2.0) * max(sell_vol, 1):
        return False
    if len({t[4] for t in buys if t[4]}) < (3 if relaxed else 5):
        return False
    first_p, last_p = q[0][1], q[-1][1]
    gain = last_p / first_p if first_p > 0 else 0
    if not (0.95 <= gain <= 1.06):
        return False
    recent = [t for t in q if slot - t[0] <= 30]
    if recent and recent[0][1] > 0 and last_p / recent[0][1] < 0.94:
        return False
    return True


def on_batch(state, batch):
    global round_trips, first_slot
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    record(state, batch)
    if slot % 500 < 2:
        prune(slot, state)
    for f in batch["fills"]:
        if f.get("side") == "sell" and f.get("status") == "filled":
            round_trips += 1
            cooldown_until[f["mint"]] = slot + 600
            held_since.pop(f["mint"], None)
            peak_ratio.pop(f["mint"], None)

    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    orders = []
    pending_mints = {p.order["mint"] for p in state.pending.values()}

    # --- exits first, so slots and cash recycle ---
    for mint, holding in list(state.positions.items()):
        if mint in pending_mints or holding.token_amount <= 0:
            continue
        held_since.setdefault(mint, slot)
        curve = state.curves.get(mint)
        p = price_of(curve)
        if p is None or holding.cost_lamports <= 0:
            continue
        ratio = p * holding.token_amount / holding.cost_lamports
        peak_ratio[mint] = max(peak_ratio.get(mint, ratio), ratio)
        age = slot - held_since[mint]
        sell = (
            ratio >= TAKE_PROFIT
            or ratio <= STOP_LOSS
            or (peak_ratio[mint] >= TRAIL_ARM and ratio <= peak_ratio[mint] * TRAIL_DROP)
            or (age >= SOFT_TIME and ratio < 1.05)
            or age >= HARD_TIME
            or (curve is not None and curve.complete)
        )
        if sell and len(orders) < caps["max_orders_per_batch"]:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": holding.token_amount,
                           "max_slippage_bps": 5000})
            free -= tx

    # --- entries ---
    slots_free = caps["max_open_positions"] - state.committed_position_count()
    elapsed = slot - first_slot
    # Relax filters if the 20 round-trip guardrail is at risk late on.
    relaxed = elapsed > 20000 and round_trips + len(state.positions) < 20
    candidates = []
    for mint, q in flow.items():
        if mint in state.positions or mint in pending_mints:
            continue
        if entries.get(mint, 0) >= 2 or slot < cooldown_until.get(mint, 0):
            continue
        if slot - last_seen.get(mint, slot) > 40:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        if not (MIN_RESERVE <= curve.real_quote_reserves <= MAX_RESERVE):
            continue
        if momentum_ok(mint, slot, relaxed):
            buy_vol = sum(t[3] for t in q if t[2])
            candidates.append((buy_vol, mint))
    candidates.sort(reverse=True)
    for _vol, mint in candidates:
        if slots_free <= 0 or len(orders) >= caps["max_orders_per_batch"]:
            break
        cap = state.max_buy_lamports(mint)
        amount = min(cap, MAX_STAKE)
        if amount < MIN_STAKE or free < amount + tx:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": 5000})
        entries[mint] = entries.get(mint, 0) + 1
        free -= amount + tx
        slots_free -= 1
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
