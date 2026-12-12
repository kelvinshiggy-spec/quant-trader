"""Prop-firm plan rules as data (read 2026-12-02). src: O = firm's own page, 3 = third-party, A = assumption.
All $ relative to the start balance. lock = level (vs start) where the EOD-trailing max loss stops rising.
Funded payout policy is the frozen one: request when eligible, keep 1x max loss above the post-payout floor."""
from __future__ import annotations

TS_API = 14.50   # TopstepX/ProjectX API per month with code 'topstep' (O: help.topstep.com 11187768, Sep 17 2026)

PLANS = {}


def _add(key, **k):
    PLANS[key] = k


# ---------------- Topstep Trading Combine (O: help.topstep.com 8284197 parameters, 8284204 MLL, 14289835 pricing,
# topstep.com/express-funded-account-rules dated 2025-06-26). XFA on TopstepX has no DLL.
for size, tgt, mdd in ((50, 3000, 2000), (100, 6000, 3000), (150, 9000, 4500)):
    for path, mon, act in (('Standard', {50: 49, 100: 99, 150: 199}[size], 149),
                           ('No activation fee', {50: 95, 100: 149, 150: 229}[size], 0)):
        _add(f'Topstep {size}K {path}', firm='Topstep', plan=f'Trading Combine ({path})', size=size,
             target=tgt, mdd=mdd, lock=0.0, dll=0.0, dll_hard=False, cons=0.55, min_days=2, max_days=0,
             fee_first=0.0, fee_repeat=0.0, fee_month=mon, activation=act, platform_month=TS_API,
             f_mdd=mdd, f_lock=0.0, f_dll=0.0, wins_n=5, win_usd=150, pct_of=0, pct=0.5, caps=[5000.0], minp=125,
             split=0.9, post_floor=0.0, fcons=0.0, min_gap=0, max_pay=0, buffer_req=0.0, min_cyc=0.0,
             src='O (payout cap $5,000 from the XFA page dated 2025-06-26; Topstep marketing says caps up to $12,000: conflict)')

# ---------------- Lucid LucidFlex (rules O: support.lucidtrading.com 12945790 eval, 12945815 drawdown, 12945796 payouts;
# prices 3: saveonpropfirms list price, DLL off; official site says one-time fee, no activation fee, reset = new fee)
for size, tgt, mdd, win, cap, price in ((50, 3000, 2000, 150, 2000, 177), (100, 6000, 3000, 200, 2500, 279),
                                        (150, 9000, 4500, 250, 3000, 379)):
    _add(f'Lucid {size}K Flex', firm='Lucid', plan='LucidFlex', size=size, target=tgt, mdd=mdd, lock=100.0, dll=0.0,
         dll_hard=False, cons=0.40, min_days=1, max_days=0, fee_first=price, fee_repeat=price, fee_month=0.0,
         activation=0, platform_month=0.0, f_mdd=mdd, f_lock=100.0, f_dll=0.0, wins_n=5, win_usd=win, pct_of=0,
         pct=0.5, caps=[float(cap)], minp=500, split=0.9, post_floor=100.0, fcons=0.0, min_gap=0, max_pay=5,
         buffer_req=0.0, min_cyc=1.0, src='rules O; price 3 (no official price found)')

# ---------------- Lucid LucidPro (O: 12890029 eval, 12890136 drawdown, 12890092 payouts; price 3, DLL included)
for size, tgt, mdd, dll, cyc, c1, c2, price in ((50, 3000, 2000, 1200, 500, 2000, 2500, 180),
                                                (100, 6000, 3000, 1800, 750, 2500, 3000, 272),
                                                (150, 9000, 4500, 2700, 1000, 3000, 3500, 365)):
    _add(f'Lucid {size}K Pro', firm='Lucid', plan='LucidPro', size=size, target=tgt, mdd=mdd, lock=100.0, dll=dll,
         dll_hard=False, cons=0.0, min_days=1, max_days=0, fee_first=price, fee_repeat=price, fee_month=0.0,
         activation=0, platform_month=0.0, f_mdd=mdd, f_lock=100.0, f_dll=dll, wins_n=0, win_usd=0, pct_of=1,
         pct=1.0, caps=[float(c1), float(c2)], minp=500, split=0.9, post_floor=100.0, fcons=0.40, min_gap=0,
         max_pay=5, buffer_req=float(mdd + 100), min_cyc=float(cyc),
         src='rules O; DLL soft (A); funded DLL assumed same (A); payouts before live assumed 5 (A); price 3')

# ---------------- FundedNext Futures Flex (prices O: helpfutures 17228899 'first 2 purchases' / 3rd onward;
# rules O: fundednext.com/futures + 17225718 (Oct 13 2026); lock level, benchmark $ and 5-payout end: 3 tradetanto)
for size, tgt, mdd, win, cap, p1, p2 in ((50, 2500, 1500, 200, 1500, 74.99, 84.99), (100, 5000, 2500, 200, 2500, 144.99, 159.99),
                                         (150, 8000, 4000, 250, 4000, 259.99, 289.99)):
    _add(f'FundedNext {size}K Flex', firm='FundedNext', plan='Flex', size=size, target=tgt, mdd=mdd, lock=100.0, dll=0.0,
         dll_hard=False, cons=0.40, min_days=1, max_days=0, fee_first=p1, fee_repeat=p2, fee_month=0.0, activation=0,
         platform_month=0.0, f_mdd=mdd, f_lock=100.0, f_dll=0.0, wins_n=5, win_usd=win, pct_of=0, pct=0.5,
         caps=[float(cap)], minp=250, split=0.95, post_floor=100.0, fcons=0.0, min_gap=5, max_pay=5, buffer_req=0.0,
         min_cyc=500.0, src='rules O+3; prices O')

# ---------------- FundedNext Rapid Pro (no 150K). Funded: 40% consistency, every 3 days, caps 1-3 / 4-5 (3: tradetanto)
for size, tgt, mdd, c1, c2, p1, p2 in ((50, 3000, 2000, 1000, 1250, 149.99, 174.99), (100, 5000, 2500, 2000, 2500, 249.99, 289.99)):
    _add(f'FundedNext {size}K Rapid Pro', firm='FundedNext', plan='Rapid Pro', size=size, target=tgt, mdd=mdd, lock=100.0,
         dll=0.0, dll_hard=False, cons=0.0, min_days=1, max_days=0, fee_first=p1, fee_repeat=p2, fee_month=0.0,
         activation=0, platform_month=0.0, f_mdd=mdd, f_lock=100.0, f_dll=0.0, wins_n=0, win_usd=0, pct_of=1, pct=1.0,
         caps=[float(c1)] * 3 + [float(c2)], minp=250, split=0.9, post_floor=100.0, fcons=0.40, min_gap=3, max_pay=5,
         buffer_req=0.0, min_cyc=500.0, src='prices O; rules mostly 3 (tradetanto); post-payout floor +100 (A)')

NOT_OFFERED = {'FundedNext 150K Rapid Pro': 'FundedNext Rapid Pro/Daily stop at 100K (O: 17225718)'}
