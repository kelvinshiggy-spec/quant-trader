"""Amendment 1: re-score the ETF proxy trades at micro-futures costs (see PROTOCOL.md)."""
import numpy as np, pandas as pd
from scipy import stats
from qt.weekend.analyze import holm
PROXY = {"QQQ": "MNQ", "SPY": "MES", "IWM": "M2K", "DIA": "MYM", "GLD": "MGC", "SLV": "SIL", "USO": "MCL", "TLT": "ZB"}
CS = 0.6e-4
T = pd.concat([pd.read_parquet(f"data-local/weekend/trades/alpaca__{s}.parquet") for s in PROXY], ignore_index=True)
T["date"] = pd.to_datetime(T["date"])
stopx = np.where(T["how"] == "stop", 1, 0)
T["n1"] = T["gross"] - CS * (2 + stopx)
T["n2"] = T["gross"] - 2 * CS * (2 + stopx)
rows = []
for (v, s), g in T.groupby(["variant", "symbol"]):
    d, h = g[g.date <= "2022-12-31"], g[g.date >= "2023-01-01"]
    def st(x, c):
        r = x[c].to_numpy(); gp, gl = r[r > 0].sum(), -r[r < 0].sum()
        t = stats.ttest_1samp(r, 0)
        p = t.pvalue / 2 if t.statistic > 0 else 1 - t.pvalue / 2
        return len(r), r.mean() * 1e4, gp / gl if gl else np.inf, p, (r > 0).mean()
    dn, dm, dpf, dp, dw = st(d, "n1"); _, dm2, _, _, _ = st(d, "n2")
    hn, hm, hpf, hp, hw = st(h, "n1"); _, hm2, _, _, _ = st(h, "n2")
    yrs = h.groupby(h.date.dt.year)["n1"].sum()
    rows.append(dict(variant=v, symbol=s, future=PROXY[s], dev_n=dn, dev_bps=dm, dev2x_bps=dm2, dev_pf=dpf, dev_p=dp,
                     hold_n=hn, hold_win=hw, hold_bps=hm, hold2x_bps=hm2, hold_pf=hpf, hold_p=hp,
                     hold_years_pos=int((yrs > 0).sum()), hold_net_usd_10k=h["n1"].sum() * 1e4))
R = pd.DataFrame(rows)
R["dev_holm"] = holm(R["dev_p"])
R["stage1"] = (R.dev_n >= 100) & (R.dev_bps > 0) & (R.dev2x_bps > 0) & (R.dev_pf >= 1.1) & (R.dev_holm <= 0.05)
R["stage2"] = R.stage1 & (R.hold_bps > 0) & (R.hold2x_bps > 0) & (R.hold_pf >= 1.1) & (R.hold_p < 0.05) & (R.hold_years_pos >= 3)
R.to_csv("data-local/weekend/results/futcost_validation.csv", index=False)
pd.set_option("display.width", 250)
print("pairs", len(R), "stage1", int(R.stage1.sum()), "stage2", int(R.stage2.sum()))
print(R.sort_values("dev_p").head(12)[["variant", "symbol", "dev_n", "dev_bps", "dev2x_bps", "dev_pf", "dev_holm", "stage1", "hold_bps", "hold2x_bps", "hold_pf", "hold_p", "hold_years_pos", "stage2"]].round(3).to_string())
