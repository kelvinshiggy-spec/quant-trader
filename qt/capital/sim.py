"""Personal capital growth model: Topstep 50K Combine -> Express Funded payouts -> after-tax reinvestment into a
personal IBKR MNQ account trading the same frozen champion.

Everything runs on the frozen Noise Area champion's daily P&L (QQQ 1-minute proxy -> MNQ dollars at today's contract
value, costs included). The Topstep slots and the personal account trade the SAME days, so a bad stretch hits the
payout stream and the personal account together, as it would in reality.

Topstep ladder (numba): slots start in a Combine; pass -> XFA next session; XFA breach or Combine fail -> a new Combine
next session. A new slot opens only when payouts already received, net of all fees, exceed
`add_slot_per_open_slot` x open slots. Payout policy = request as soon as eligible (Standard path).

Cash flow: every 21 sessions, payouts - fees (+ any earlier shortfall) is settled; tax at `payout_tax_rate` on a
positive net; `share` of the after-tax amount is wired to the personal account (arrives after `transfer_delay`),
the rest is Kelvin's to keep.

Personal account (vectorised over paths): trades only after `live_earliest` sessions and once equity >= capital per
contract; contracts = floor(equity / capital_per_contract), raised by at most one contract per `add_after` sessions,
capped at `max_contracts`, lowered only when equity falls 15% below what the size needs (never below 1 once started);
daily loss stop $1,000 per contract (flatten); -15% from peak -> one contract less; -25% -> halted for the rest of the
path (in reality: manual review). Section 1256 tax withdrawn yearly on net gains."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numba import njit


@dataclass
class LadderCfg:
    eval_n: int = 3
    eval_reduced_n: int = 1
    reduce_after_losing_days: int = 2
    target: float = 3000.0
    mll: float = 2000.0
    dll: float = 1000.0
    consistency: float = 0.55
    min_days: int = 2
    monthly_fee: float = 85.0
    activation_fee: float = 0.0
    api_monthly: float = 14.5
    fund_n: int = 1
    cushion: float = 2500.0
    win_days: int = 5
    win_usd: float = 150.0
    pay_pct: float = 0.5
    pay_cap: float = 4000.0
    min_payout: float = 125.0
    split: float = 0.9
    start_slots: int = 1
    max_slots: int = 5
    add_slot_per_open_slot: float = 1500.0

    def tuple(self):
        return (self.eval_n, self.eval_reduced_n, self.reduce_after_losing_days, self.target, self.mll, self.dll,
                self.consistency, self.min_days, self.monthly_fee, self.activation_fee, self.api_monthly, self.fund_n,
                self.cushion, self.win_days, self.win_usd, self.pay_pct, self.pay_cap, self.min_payout, self.split,
                self.start_slots, self.max_slots, self.add_slot_per_open_slot)


@njit(cache=True)
def ladder(PE, WE, PR, WR, PF, WF, eval_n, red_n, red_after, target, mll, dll, cons, min_days, monthly, activation,
           api, fund_n, cushion, win_days, win_usd, pay_pct, pay_cap, min_pay, split, start_slots, max_slots, add_per):
    """One path. PE/WE: 1-MNQ eval series (normal daily stop); PR/WR: 1-MNQ series for reduced mode; PF/WF: 1-MNQ
    funded series. Returns per-session payouts (trader share), fees, funded count, open slots; plus counters."""
    H = PE.shape[0]
    S = max_slots
    mode = np.zeros(S, np.int64)          # 0 closed, 1 eval, 2 funded
    bal = np.zeros(S); peak = np.zeros(S); best = np.zeros(S); nd = np.zeros(S, np.int64); lose = np.zeros(S, np.int64)
    floor = np.zeros(S); locked = np.zeros(S, np.bool_); wins = np.zeros(S, np.int64); age = np.zeros(S, np.int64)
    pay = np.zeros(H); fee = np.zeros(H); nfund = np.zeros(H, np.int64); nopen = np.zeros(H, np.int64)
    evals = 0; passes = 0; xfa_lost = 0; npay = 0
    cum_net = 0.0
    opened = 0
    for k in range(start_slots):
        mode[k] = 1; opened += 1; evals += 1; fee[0] += monthly
    for i in range(H):
        if i % 21 == 0:
            fee[i] += api
        for k in range(S):
            if mode[k] == 0:
                continue
            if mode[k] == 1:
                if age[k] > 0 and age[k] % 21 == 0:
                    fee[i] += monthly
                age[k] += 1
                if lose[k] >= red_after:
                    p = PR[i] * red_n; w = WR[i] * red_n
                else:
                    p = PE[i] * eval_n; w = WE[i] * eval_n
                if p == 0.0 and w == 0.0:
                    continue
                fl = min(peak[k] - mll, 0.0)
                if dll > 0 and w <= -dll:
                    p = -dll; w = -dll
                if bal[k] + w <= fl or bal[k] + p <= fl:
                    # failed: new Combine next session
                    bal[k] = 0.0; peak[k] = 0.0; best[k] = 0.0; nd[k] = 0; lose[k] = 0; age[k] = 0
                    evals += 1; fee[min(i + 1, H - 1)] += monthly
                    continue
                bal[k] += p; nd[k] += 1
                if p > best[k]:
                    best[k] = p
                if bal[k] > peak[k]:
                    peak[k] = bal[k]
                if p < 0:
                    lose[k] += 1
                elif p > 0:
                    lose[k] = 0
                need = max(target, best[k] / cons) if cons > 0 else target
                if bal[k] >= need and nd[k] >= min_days:
                    passes += 1
                    fee[i] += activation
                    mode[k] = 2; bal[k] = 0.0; peak[k] = 0.0; floor[k] = -mll; locked[k] = False; wins[k] = 0; age[k] = 0
                continue
            # funded
            p = PF[i] * fund_n; w = WF[i] * fund_n
            if p == 0.0 and w == 0.0:
                continue
            if dll > 0 and w <= -dll:
                p = -dll; w = -dll
            if bal[k] + w <= floor[k] or bal[k] + p <= floor[k]:
                xfa_lost += 1
                mode[k] = 1; bal[k] = 0.0; peak[k] = 0.0; best[k] = 0.0; nd[k] = 0; lose[k] = 0; age[k] = 0
                evals += 1; fee[min(i + 1, H - 1)] += monthly
                continue
            bal[k] += p
            if p >= win_usd:
                wins[k] += 1
            if bal[k] > peak[k]:
                peak[k] = bal[k]
            if not locked[k]:
                floor[k] = min(max(floor[k], peak[k] - mll), 0.0)
            if wins[k] >= win_days and bal[k] > 0:
                amt = min(pay_pct * bal[k], pay_cap, bal[k] - cushion)
                if amt >= min_pay:
                    bal[k] -= amt; pay[i] += split * amt; npay += 1; wins[k] = 0
                    floor[k] = 0.0; locked[k] = True
        cum_net += pay[i] - fee[i]
        nf = 0; no = 0
        for k in range(S):
            if mode[k] == 2:
                nf += 1
            if mode[k] > 0:
                no += 1
        nfund[i] = nf; nopen[i] = no
        if opened < max_slots and cum_net >= add_per * opened:
            mode[opened] = 1; age[opened] = 0; bal[opened] = 0.0; peak[opened] = 0.0; best[opened] = 0.0
            nd[opened] = 0; lose[opened] = 0; evals += 1
            if i + 1 < H:
                fee[i + 1] += monthly
            opened += 1
    return pay, fee, nfund, nopen, evals, passes, xfa_lost, npay


def settle(pay: np.ndarray, fee: np.ndarray, tax: float, share: float, delay: int, period: int = 21,
           full_until: float = 0.0):
    """Vectorised over paths (rows). Returns deposits (per session, after delay), kept, taxes, out-of-pocket max.
    full_until > 0: reinvest 100% until cumulative deposits reach full_until, then `share` (the 'fill first' policy)."""
    n, H = pay.shape
    sent = np.zeros(n)
    dep = np.zeros((n, H)); kept = np.zeros(n); taxes = np.zeros(n); carry = np.zeros(n); oop = np.zeros(n)
    cum = np.zeros(n)
    for s in range(0, H, period):
        net = pay[:, s:s + period].sum(1) - fee[:, s:s + period].sum(1) + carry
        cum += pay[:, s:s + period].sum(1) - fee[:, s:s + period].sum(1)
        oop = np.maximum(oop, -cum)
        pos = net > 0
        t = np.where(pos, tax * net, 0.0)
        at = np.where(pos, net - t, 0.0)
        if full_until > 0:
            room = np.maximum(full_until - sent, 0.0)
            first = np.minimum(at, room)
            d = first + share * (at - first)
        else:
            d = share * at
        sent += d
        j = min(s + period - 1 + delay, H - 1)
        if s + period - 1 + delay < H:
            dep[:, j] += d
            kept += at - d
        else:
            kept += at                      # would arrive after the horizon: counted as kept, not invested
        taxes += t
        carry = np.where(pos, 0.0, net)
    return dep, kept, taxes, oop


@dataclass
class PersonalCfg:
    capital_per_contract: float = 30000.0
    max_contracts: int = 10
    add_after: int = 20
    daily_loss_per_contract: float = 1000.0
    reduce_dd: float = 0.15
    halt_dd: float = 0.25
    tax: float = 0.23
    live_earliest: int = 63
    start_capital: float = 0.0


def personal(P1: np.ndarray, W1: np.ndarray, dep: np.ndarray, c: PersonalCfg):
    """Vectorised over paths. P1/W1: (paths, H) 1-MNQ daily P&L / worst intraday. dep: deposits per session."""
    n, H = P1.shape
    E = np.full(n, float(c.start_capital)); peak = E.copy(); ncap = np.zeros(n, np.int64); above = np.zeros(n, np.int64)
    halted = np.zeros(n, bool); first = np.full(n, -1); trade_pnl = np.zeros(n); year_pnl = np.zeros(n); carry = np.zeros(n)
    tax_paid = np.zeros(n); maxdd = np.zeros(n); deposits = np.zeros(n)
    snap = {}
    for i in range(H):
        E += dep[:, i]; deposits += dep[:, i]; peak = np.maximum(peak, E)
        want = np.floor(np.maximum(E, 0) / c.capital_per_contract).astype(np.int64)
        want = np.minimum(want, c.max_contracts)
        above = np.where(want > ncap, above + 1, 0)
        grow = (above >= c.add_after) | ((ncap == 0) & (want >= 1))
        ncap = np.where(grow & (want > ncap), ncap + 1, ncap)
        above = np.where(grow, 0, above)
        # size down only once equity is reduce_dd below what the current size needs (hysteresis); a started
        # account keeps 1 contract until the halt rule stops it
        down = np.floor(np.maximum(E, 0) / (c.capital_per_contract * (1 - c.reduce_dd))).astype(np.int64)
        ncap = np.where(ncap > 0, np.maximum(np.minimum(ncap, down), 1), ncap)
        dd = np.where(peak > 0, 1 - E / np.maximum(peak, 1e-9), 0.0)
        halted |= (dd >= c.halt_dd) & (ncap > 0)
        nt = np.where(dd >= c.reduce_dd, np.maximum(ncap - 1, 1), ncap)
        nt = np.where(halted | (i < c.live_earliest), 0, nt)
        p = nt * P1[:, i]; w = nt * W1[:, i]
        lim = c.daily_loss_per_contract * nt
        p = np.where((nt > 0) & (w <= -lim), -lim, p)
        first = np.where((first < 0) & (nt > 0), i, first)
        E += p; trade_pnl += p; year_pnl += p
        peak = np.maximum(peak, E)
        maxdd = np.maximum(maxdd, np.where(peak > 0, 1 - E / np.maximum(peak, 1e-9), 0))
        if (i + 1) % 252 == 0:
            g = year_pnl + carry
            t = np.where(g > 0, c.tax * g, 0.0)
            E -= t; tax_paid += t
            carry = np.where(g > 0, 0.0, g); year_pnl[:] = 0
            peak = np.maximum(peak - t, E)            # tax is not a trading drawdown
            snap[i + 1] = dict(E=E.copy(), deposits=deposits.copy(), trade_pnl=trade_pnl.copy(), tax=tax_paid.copy(),
                               contracts=ncap.copy(), halted=halted.copy(), maxdd=maxdd.copy(), first=first.copy())
    return snap


def block_paths(n_paths: int, H: int, N: int, block: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    nb = math.ceil(H / block)
    st = rng.integers(0, N - block, size=(n_paths, nb))
    return (st[:, :, None] + np.arange(block)[None, None, :]).reshape(n_paths, -1)[:, :H]
