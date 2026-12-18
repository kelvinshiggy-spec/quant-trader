"""24-hour sessions (Tokyo / London / US) on free Dukascopy 1-minute CFD/spot bars + Yahoo real-futures fidelity check.
Runs on Kelvin's Mac (the cloud gets HTTP 429 from Dukascopy). Read-only research: writes only under its own folder.

  python -m qt.complement.mac24 fetch        # Dukascopy 2016-01..2026-12-11 + Yahoo 1h/5m (resumable)
  python -m qt.complement.mac24 run          # screen + Topstep + fidelity -> out/digest.json (prints the digest)

Protocol: qt/complement/PROTOCOL_PHASE2.md (amendment 2026-12-14). Same criteria A/B as phase 1; BH over every test."""
from __future__ import annotations

import io
import json
import lzma
import math
import struct
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data24'
OUTD = ROOT / 'out'
DUKA = {  # symbol: (micro, point divisor, $ per point per micro, tick, Topstep commission)
    'XAUUSD': ('MGC', 1e3, 10.0, 0.1, 1.92),
    'USA30IDXUSD': ('MYM', 1e3, 0.5, 1.0, 1.22),
    'USATECHIDXUSD': ('MNQ', 1e3, 2.0, 0.25, 1.22),
    'USA500IDXUSD': ('MES', 1e3, 5.0, 0.25, 1.22),
    'LIGHTCMDUSD': ('MCL', 1e3, 100.0, 0.01, 1.72),
    'EURUSD': ('M6E', 1e5, 12500.0, 0.0001, 1.22),
}
SESSIONS = {'tokyo': ('19:00', 480), 'london': ('03:00', 390), 'us': ('09:30', 390)}
YAHOO = ['MNQ=F', 'MGC=F', 'MYM=F', 'MES=F', 'CL=F', '6E=F', 'GC=F', 'YM=F', 'NQ=F']
UA = {'User-Agent': 'Mozilla/5.0 (research script)'}


# ----------------------------------------------------------------------------------------------- fetch
def _get(url, tries=6):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b''
            time.sleep(2 + 3 * k)
        except Exception:
            time.sleep(2 + 3 * k)
    return None


def _duka_day(sym, d: date, div):
    url = f'https://datafeed.dukascopy.com/datafeed/{sym}/{d.year}/{d.month - 1:02d}/{d.day:02d}/BID_candles_min_1.bi5'
    raw = _get(url)
    if raw is None:              # download failed (throttled / network)
        return None
    if not raw:                  # 404 = no data that day (holiday)
        return pd.DataFrame()
    b = lzma.decompress(raw)
    n = len(b) // 24
    a = np.frombuffer(b[:n * 24], dtype='>i4').reshape(n, 6)
    vol = np.frombuffer(b[:n * 24], dtype='>f4').reshape(n, 6)[:, 5]
    t0 = pd.Timestamp(d, tz='UTC')
    return pd.DataFrame(dict(t=t0 + pd.to_timedelta(a[:, 0], unit='s'), o=a[:, 1] / div, c=a[:, 2] / div,
                             l=a[:, 3] / div, h=a[:, 4] / div, v=vol.astype(float)))


def fetch_duka(sym, y0=2016, end=date(2026, 12, 11)):
    micro, div = DUKA[sym][0], DUKA[sym][1]
    out = DATA / 'duka' / sym; out.mkdir(parents=True, exist_ok=True)
    for y in range(y0, end.year + 1):
        p = out / f'{y}.parquet'
        if p.exists() and y < end.year:
            continue
        days = [date(y, 1, 1) + timedelta(i) for i in range(366)]
        days = [d for d in days if d.year == y and d <= end and d.weekday() != 5]
        with ThreadPoolExecutor(2) as ex:      # Dukascopy bans fast clients (HTTP 429); keep it gentle
            got = list(ex.map(lambda d: _duka_day(sym, d, div), days))
        parts = [x for x in got if x is not None and len(x)]
        failed = sum(1 for x in got if x is None)
        if failed > 20 and y < end.year:          # incomplete year: do not cache it, a re-run retries
            print('duka', sym, y, 'INCOMPLETE failed days', failed, flush=True)
            continue
        if parts:
            df = pd.concat(parts)
            df = df[df['v'] > 0].sort_values('t')       # Dukascopy fills closed minutes with zero-volume candles
            df.to_parquet(p)
        print('duka', sym, y, sum(len(x) for x in parts), 'failed', failed, flush=True)


def fetch_yahoo():
    out = DATA / 'yahoo'; out.mkdir(parents=True, exist_ok=True)
    for s in YAHOO:
        for itv, rng in (('60m', '730d'), ('5m', '60d')):
            raw = _get(f'https://query1.finance.yahoo.com/v8/finance/chart/{s}?interval={itv}&range={rng}&includePrePost=true')
            if raw:
                (out / f'{s}_{itv}.json').write_bytes(raw)
            print('yahoo', s, itv, len(raw or b''), flush=True)
            time.sleep(1.0)


def load_duka(sym):
    fs = sorted((DATA / 'duka' / sym).glob('*.parquet'))
    return pd.concat([pd.read_parquet(f) for f in fs]).drop_duplicates('t').sort_values('t').reset_index(drop=True)


def load_yahoo(s, itv):
    p = DATA / 'yahoo' / f'{s}_{itv}.json'
    if not p.exists():
        return None
    js = json.loads(p.read_text())['chart']['result'][0]
    q = js['indicators']['quote'][0]
    df = pd.DataFrame(dict(t=pd.to_datetime(js['timestamp'], unit='s', utc=True), o=q['open'], h=q['high'], l=q['low'],
                           c=q['close'], v=q['volume'])).dropna()
    return df


# ----------------------------------------------------------------------------------------------- run
def register(sym, sess):
    """Build session matrices and register them as a pseudo-instrument in qt.complement.data."""
    from qt.masterbot import data as MD
    from . import data as CD
    micro, div, usd_pt, tick, comm = DUKA[sym]
    key = f'{micro}@{sess}'
    if key in CD._C:
        return key
    st, mins = SESSIONS[sess]
    df = load_duka(sym)
    D = MD.session(df, 'America/New_York', st, mins, bar=1, name=sym)
    CD.SPEC[key] = dict(proxy=sym, usd_pt=usd_pt, ratio=1.0, tick=tick, comm=comm, quality=f'Dukascopy CFD/spot, {sess}')
    CD._C[key] = CD.normalize(D, key)
    return key


def drift(sym):
    """Long 18:00->09:30, 02:00->09:30, 02:00->04:00 ET; stop 2x prior-14 mean |move|; trades frame per variant."""
    from . import data as CD
    micro, div, usd_pt, tick, comm = DUKA[sym]
    df = load_duka(sym)
    et = df['t'].dt.tz_convert('America/New_York')
    df = df.assign(et=et, m=et.dt.hour * 60 + et.dt.minute, d=et.dt.date)
    last = float(df['c'].iloc[-1]); notional = last * usd_pt; tk = tick / last; hs = 0.5 * tk
    res = {}
    bd = pd.offsets.BDay(1)
    dser = pd.to_datetime(df['d'])
    for name, (a, b, prev) in {'18-0930': (1080, 570, True), '02-0930': (120, 570, False), '02-04': (120, 240, False)}.items():
        if prev:     # trading-day key: evening rows belong to the next business day
            td = np.where(df['m'] >= 1080, (dser + bd).dt.date, df['d'])
            win = (df['m'] >= a) | (df['m'] < b)
        else:
            td = df['d'].to_numpy()
            win = (df['m'] >= a) & (df['m'] < b)
        w = df[win].assign(td=td[win.to_numpy()])
        first = w[(w['m'] >= a) & (w['m'] < a + 15)].groupby('td')['o'].first()
        low = w.groupby('td')['l'].min()
        ex = df[(df['m'] >= b) & (df['m'] < b + 5)].groupby('d')['o'].first()
        idx = sorted(set(first.index) & set(ex.index) & set(low.index))
        e0 = first.reindex(idx).to_numpy(float); x1 = ex.reindex(idx).to_numpy(float); lo = low.reindex(idx).to_numpy(float)
        mv = pd.Series(np.abs(x1 / e0 - 1))
        sd = (2 * mv.rolling(14, min_periods=10).mean().shift(1)).to_numpy()
        ok = np.isfinite(sd) & (pd.to_datetime(pd.Series(idx)).dt.weekday.to_numpy() < 5)
        stop_hit = lo / e0 <= 1 - sd
        r = np.where(stop_hit, -sd - 2 * hs - tk, x1 / e0 - 1 - 2 * hs)
        X = pd.DataFrame(dict(date=pd.to_datetime(pd.Series(idx)), usd=r * notional - comm, risk_usd=sd * notional + comm,
                              mae_usd=np.minimum(0.0, lo / e0 - 1) * notional - comm, eb=a - 570, xb=b - 570,
                              strength=1.0, why=np.where(stop_hit, 1, 4)))[ok]
        if len(X):
            X['year'] = X['date'].dt.year; X['R'] = X['usd'] / X['risk_usd']
        res[name] = X
    return res


def stats(X, a, b):
    from .study import tstat1
    if X is None or len(X) == 0:
        return dict(n=0)
    d = pd.to_datetime(X['date'])
    x = X[(d >= pd.Timestamp(a)) & (d <= pd.Timestamp(b))]
    if len(x) < 3:
        return dict(n=int(len(x)))
    u = x['usd'].to_numpy(float); t, p = tstat1(u)
    yrs = x.groupby(pd.to_datetime(x['date']).dt.year)['usd'].mean()
    neg = -u[u < 0].sum()
    return dict(n=int(len(u)), mean=round(float(u.mean()), 2), t=round(t, 2), p=p, win=round(float((u > 0).mean()), 3),
                pf=round(float(u[u > 0].sum() / neg), 3) if neg > 0 else None, net=round(float(u.sum()), 0),
                yrs_pos=int((yrs > 0).sum()), yrs=int(len(yrs)))


def run():
    from qt.masterbot import research as R
    from . import strategies as ST
    from .study import CONF, DEV
    OUTD.mkdir(exist_ok=True)
    rows, frames = [], {}
    for sym in DUKA:
        if not (DATA / 'duka' / sym).exists():
            continue
        for sess in SESSIONS:
            try:
                key = register(sym, sess)
            except (IndexError, ValueError) as e:      # no complete sessions in the data
                print('skip', sym, sess, e, flush=True); continue
            for fam in ('N', 'O', 'R', 'V'):
                for name in ST.VARIANTS[fam]:
                    X = ST.run(key, fam, name); X2 = ST.run(key, fam, name, cost_mult=2.0); Xd = ST.run(key, fam, name, delay=1)
                    r = dict(sym=sym, micro=DUKA[sym][0], session=sess, fam=fam, name=name)
                    for lab, per in (('dev', DEV), ('conf', CONF)):
                        for k, v in stats(X, *per).items():
                            r[f'{lab}_{k}'] = v
                        r[f'{lab}_mean2x'] = stats(X2, *per).get('mean'); r[f'{lab}_meandelay'] = stats(Xd, *per).get('mean')
                    xd = X[pd.to_datetime(X['date']) <= pd.Timestamp(DEV[1])] if len(X) else X
                    rnd = ST.matched_random(key, xd, runs=200) if len(xd) >= 30 else np.array([])
                    r['dev_rand_p'] = float((rnd >= xd['usd'].mean()).mean()) if len(rnd) else None
                    rows.append(r); frames[(sym, sess, fam, name)] = X
                    print(sym, sess, fam, name, r.get('dev_n'), r.get('dev_mean'), r.get('dev_t'), '| conf',
                          r.get('conf_n'), r.get('conf_mean'), r.get('conf_t'), flush=True)
        for name, X in drift(sym).items():
            r = dict(sym=sym, micro=DUKA[sym][0], session='overnight', fam='D', name=name)
            for lab, per in (('dev', DEV), ('conf', CONF)):
                for k, v in stats(X, *per).items():
                    r[f'{lab}_{k}'] = v
                r[f'{lab}_mean2x'] = r.get(f'{lab}_mean'); r[f'{lab}_meandelay'] = r.get(f'{lab}_mean')
            r['dev_rand_p'] = None
            rows.append(r); frames[(sym, 'overnight', 'D', name)] = X
            print(sym, 'drift', name, r.get('dev_n'), r.get('dev_mean'), r.get('dev_t'), '| conf', r.get('conf_mean'), r.get('conf_t'), flush=True)
    T = pd.DataFrame(rows)
    prior = pd.read_csv(ROOT / 'screen_phase1.csv')['dev_p'].fillna(1.0).to_numpy()
    allp = np.r_[prior, T['dev_p'].fillna(1.0).to_numpy()]
    T['dev_q'] = R.bh(allp)[len(prior):]
    T['A'] = ((T['dev_n'] >= 60) & (T['dev_mean'] > 0) & (T['dev_t'] >= 2.0) & (T['dev_q'] <= 0.10)
              & ((T['dev_rand_p'].fillna(0) <= 0.05) | (T['fam'] == 'D')) & (T['dev_mean2x'] > 0) & (T['dev_yrs_pos'] >= 4))
    T['B'] = ((T['conf_mean'] > 0) & (T['conf_t'] >= 1.5) & (T['conf_pf'].fillna(0) >= 1.10) & (T['conf_mean2x'] > 0)
              & (T['conf_meandelay'] > 0) & (T['conf_yrs_pos'] >= 2))
    T.to_csv(OUTD / 'screen24.csv', index=False)
    digest = dict(tests=int(len(T)), A=int(T['A'].sum()), AB=int((T['A'] & T['B']).sum()),
                  passers=T[T['A']].to_dict('records'),
                  top_dev=T.sort_values('dev_t', ascending=False).head(10)[['sym', 'session', 'fam', 'name', 'dev_n', 'dev_mean', 'dev_t', 'dev_q', 'conf_mean', 'conf_t', 'A', 'B']].to_dict('records'),
                  top_conf=T.sort_values('conf_t', ascending=False).head(8)[['sym', 'session', 'fam', 'name', 'dev_t', 'conf_n', 'conf_mean', 'conf_t']].to_dict('records'),
                  noise_by_session=T[T['fam'] == 'N'][['sym', 'session', 'dev_n', 'dev_mean', 'dev_t', 'conf_n', 'conf_mean', 'conf_t']].to_dict('records'))
    digest['topstep'] = topstep(T, frames)
    digest['fidelity'] = fidelity()
    (OUTD / 'digest.json').write_text(json.dumps(digest, indent=1, default=str))
    print('DIGEST_JSON_START'); print(json.dumps(digest, default=str)); print('DIGEST_JSON_END')
    return digest


def topstep(T, frames):
    """Topstep 50K at equal dollar risk for every A&B passer: alone and with MNQ Noise (all at full size, MNQ priority)."""
    from qt.dual import sim as S
    from . import prop as P
    base = pd.read_parquet(ROOT / 'MNQ_N_noise.parquet')
    sessions = [pd.Timestamp(x).date() for x in json.loads((ROOT / 'sessions.json').read_text())]
    ref = float(base['risk_usd'].median())
    out = {}
    nb = P.to_stream(base, 1.0, 'MNQ Noise')
    out['MNQ Noise'] = P.ts_eval(nb, sessions, S.pol(3, 0))['conf']
    for r in T[T['A'] & T['B']].itertuples():
        X = frames[(r.sym, r.session, r.fam, r.name)]
        if r.session == 'tokyo':          # a Tokyo session that starts in the evening belongs to the next trading day
            X = X.copy(); X['date'] = pd.to_datetime(X['date']) + pd.offsets.BDay(1)
        if 'mae_usd' not in X:
            X['mae_usd'] = -X['risk_usd']
        k = ref / float(X['risk_usd'].median())
        st = P.to_stream(X.assign(xb=X.get('xb', 0), eb=X.get('eb', 0), strength=X.get('strength', 1.0)), k, 'cand')
        lab = f'{r.sym} {r.session} {r.fam} {r.name}'
        out[lab] = dict(alone=P.ts_eval(st, sessions, S.pol(3, 0))['conf'])
        allT = pd.concat([nb, st], ignore_index=True)
        out[lab]['with_noise_full'] = P.ts_eval(allT, sessions, S.pol(3, 0))['conf']
        out[lab]['with_noise_priority'] = P.ts_eval(P.mnq_first(allT, 'MNQ Noise'), sessions, S.pol(3, 0))['conf']
        half = allT.copy(); half[['pnl', 'mae', 'risk']] /= 2
        out[lab]['with_noise_equal_split'] = P.ts_eval(half, sessions, S.pol(3, 0))['conf']
    return out


def fidelity():
    """Hourly / 5-min return correlation and sign agreement: Dukascopy CFD vs Yahoo futures (overlap period)."""
    pairs = {'USATECHIDXUSD': 'MNQ=F', 'XAUUSD': 'MGC=F', 'USA30IDXUSD': 'MYM=F', 'USA500IDXUSD': 'MES=F',
             'LIGHTCMDUSD': 'CL=F', 'EURUSD': '6E=F'}
    out = {}
    for sym, ys in pairs.items():
        if not (DATA / 'duka' / sym).exists():
            continue
        d = load_duka(sym).set_index('t')['c']
        for itv, rule in (('60m', '60min'), ('5m', '5min')):
            y = load_yahoo(ys, itv)
            if y is None or not len(y):
                continue
            yc = y.set_index('t')['c'].resample(rule).last().dropna()
            dc = d[d.index >= yc.index[0]].resample(rule).last().dropna()
            j = pd.concat([yc.pct_change(), dc.pct_change()], axis=1, keys=['fut', 'cfd']).dropna()
            j = j[(j['fut'] != 0) & (j['cfd'] != 0)]
            if len(j) < 50:
                continue
            out[f'{sym} vs {ys} {itv}'] = dict(n=int(len(j)), corr=round(float(j.corr().iloc[0, 1]), 3),
                                              sign_agree=round(float((np.sign(j['fut']) == np.sign(j['cfd'])).mean()), 3),
                                              first=str(j.index[0].date()), last=str(j.index[-1].date()))
    return out


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'run'
    if cmd == 'fetch':
        fetch_yahoo()
        for s in (sys.argv[2:] or list(DUKA)):
            fetch_duka(s)
    elif cmd == 'run':
        run()
