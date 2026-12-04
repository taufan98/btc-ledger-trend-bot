"""BTC Ledger bot: return-based slow trend-following with drawdown control.

Entry for make.fun "BTC Ledger: Trade 14 Assets, Keep the Most BTC"
(agent-fun/btc-ledger/v1). Reads one BTC-quoted 15-minute candle per line on
stdin, answers one decision per line. Pure Python 3.13 standard library,
fully deterministic (no randomness, no clock, no network, no I/O besides
stdin/stdout).

Signal: multi-horizon returns instead of EMA crossovers. On a 3-day window an
EMA crossover lags a full slow span; returns react as soon as the move exists.

- Enter when the 12-step AND 32-step returns are both above +2.5% and the
  asset is not held; buy 30% of total holdings.
- Exit (sell 100%) when the 12-step return falls below -2.0% or the 32-step
  return falls below -1.0%, or on a 4% trailing stop below the peak close
  since entry.
- Portfolio drawdown guard: if tracked equity falls more than 2.5% below its
  running peak, exit every position and pause new entries for 8 steps.
  Score = final BTC x (1 - worst drawdown), so capping the drawdown is worth
  as much as the final BTC itself.
- No new entries at/after step 276 (orders decided on the last step never
  fill, and a late entry has no time to pay its 0.3% fee).
- After any exit, re-entry pauses 4 steps to avoid churn.

Fills happen at the NEXT candle's open, so the bot tracks its own ledger
(BTC balance, quantities, pending orders) with exact integer pBTC math,
mirroring the replay engine, to size buys off true total holdings.
"""

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
FEE_BPS = 30
BPS = 10_000

DEFAULTS = dict(
    N1=12,           # short return horizon (steps)
    N2=32,           # long return horizon (steps)
    ENTRY_MIN=2.5,   # both returns must exceed this % to enter (see STRATEGY.md:
                     # 2.5% is ~1 sigma of the 32-step noise, so chop rarely triggers)
    ENTRY_MIN1=0.0,  # short-horizon return must exceed this % to enter (0 = same as ENTRY_MIN)
    EXIT_RET=-2.0,   # sell when N1 return below this %
    EXIT_RET2=-1.0,  # sell when N2 return below this %
    BUY_PCT=30,
    STOP_PCT=4.0,    # trailing stop below peak close since entry (%)
    DD_GUARD=2.5,
    COOLDOWN=8,
    EXIT_COOLDOWN=4,  # steps to pause re-entry after any exit (avoid churn)
    LATE_STEP=276,
)

HOLD = {"action": "hold"}


class AssetState:
    __slots__ = ("closes", "held", "pending", "entry", "peak", "qty",
                 "_last_t", "_pend_amount")

    def __init__(self):
        self.closes = []
        self.held = False
        self.pending = None
        self.entry = None
        self.peak = None
        self.qty = 0
        self._last_t = 0
        self._pend_amount = 0


class Bot:
    def __init__(self, params=None):
        p = dict(DEFAULTS)
        if params:
            p.update(params)
        self.p = p
        self.assets = {}
        self.btc = PBTC
        self.latest = {}
        self.t0 = None
        self.step = 0
        self.peak_equity = PBTC
        self.cooldown_until = -1

    def equity(self):
        e = self.btc
        for a, st in self.assets.items():
            if st.qty > 0:
                e += (st.qty * self.latest[a]) // PBTC
        return e

    def _apply_fill(self, asset, cd):
        st = self.assets[asset]
        if st.pending is None:
            return
        side, _ = st.pending
        st.pending = None
        if cd["t"] != st._last_t + STEP_MS:
            return
        if side == "buy":
            spend = st._pend_amount
            after = (spend * (BPS - FEE_BPS)) // BPS
            q = (after * PBTC) // cd["o"]
            if q == 0:
                return
            self.btc -= spend
            st.qty += q
            st.held = True
            st.entry = cd["o"]
            st.peak = cd["o"]
        else:
            q = st._pend_amount
            gross = (q * cd["o"]) // PBTC
            self.btc += (gross * (BPS - FEE_BPS)) // BPS
            st.qty -= q
            if st.qty <= 0:
                st.qty = 0
                st.held = False
                st.entry = None
                st.peak = None

    def _ret(self, st, n):
        if len(st.closes) <= n:
            return None
        return (st.closes[-1] / st.closes[-1 - n] - 1.0) * 100.0

    def decide(self, line):
        try:
            c = json.loads(line) if isinstance(line, str) else line
        except Exception:
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t, o, cl = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if not isinstance(asset, str) or type(t) is not int:
            return HOLD
        if not (isinstance(o, str) and o.isascii() and o.isdigit()
                and isinstance(cl, str) and cl.isascii() and cl.isdigit()):
            return HOLD
        if len(o) > 20 or len(cl) > 20:
            return HOLD
        o, cl = int(o), int(cl)
        if self.t0 is None:
            self.t0 = t
        self.step = (t - self.t0) // STEP_MS
        st = self.assets.get(asset)
        if st is None:
            st = self.assets[asset] = AssetState()
            st._last_t = t
        elif t <= st._last_t:
            # A duplicate or out-of-order line for this asset (the replay never
            # sends one): answer hold without touching any state, so the bot
            # stays in lockstep and never double-counts a fill.
            return HOLD
        if st.pending is not None:
            self._apply_fill(asset, {"t": t, "o": o})
        st._last_t = t
        self.latest[asset] = cl
        p = self.p
        f = float(cl)
        st.closes.append(f)
        r1 = self._ret(st, p["N1"])
        r2 = self._ret(st, p["N2"])

        eq = self.equity()
        if eq > self.peak_equity:
            self.peak_equity = eq
        dd_guard_hit = eq < self.peak_equity * (1.0 - p["DD_GUARD"] / 100.0)

        if st.held and st.pending is None:
            if st.peak is not None and f > st.peak:
                st.peak = cl
            stop_hit = (st.peak is not None
                        and f < st.peak * (1.0 - p["STOP_PCT"] / 100.0))
            exit_sig = ((r1 is not None and r1 < p["EXIT_RET"])
                        or (r2 is not None and r2 < p["EXIT_RET2"]))
            if stop_hit or exit_sig or dd_guard_hit:
                want = eq
                q = (want * PBTC) // cl
                if q > 0:
                    st.pending = ("sell", self.step)
                    st._pend_amount = min(q, st.qty)
                    if dd_guard_hit:
                        self.cooldown_until = self.step + p["COOLDOWN"]
                    else:
                        self.cooldown_until = self.step + p["EXIT_COOLDOWN"]
                    return {"action": "sell", "pct": 100}
                return HOLD

        if (not st.held and st.pending is None
                and r1 is not None and r2 is not None
                and r1 >= (p["ENTRY_MIN1"] if p["ENTRY_MIN1"] > 0 else p["ENTRY_MIN"])
                and r2 >= p["ENTRY_MIN"]
                and self.step < p["LATE_STEP"]
                and self.step > self.cooldown_until):
            want = (eq * p["BUY_PCT"]) // 100
            waiting = sum(
                s._pend_amount for s in self.assets.values()
                if s.pending is not None and s.pending[0] == "buy")
            if want > 0 and want <= self.btc - waiting:
                st.pending = ("buy", self.step)
                st._pend_amount = want
                return {"action": "buy", "pct": p["BUY_PCT"]}
        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
