"""族群強弱回測。用法：python3 backtest/run.py <資料夾>
資料夾要有 bt.csv.gz、history.csv.gz、stock_list.csv、rev_5y.csv.gz、rev_hist.csv.gz（來源見 plan.md）。"""
import json, pathlib, sys
import numpy as np, pandas as pd

D = pathlib.Path(sys.argv[1]); s = {"dtype": {"code": str}}
b = pd.read_csv(D / "bt.csv.gz", **s); h = pd.read_csv(D / "history.csv.gz", **s)
# 還原股價到 2026-10-05 為止，之後接最近的日線，用同一天的收盤價對齊
last = "2026-10-05"; b = b[b.date <= last]  # 還原檔的 10/06 是盤中抓的半天資料，不用
f = b[b.date == last].set_index("code").close / h[h.date == last].set_index("code").close
n = h[h.date > last].copy(); n["f"] = n.code.map(f); n = n[n.f.notna()]
for c in ("open", "high", "low", "close"): n[c] *= n.f
cols = ["date", "code", "open", "close", "volume"]
A = pd.concat([b[cols], n[cols]]); A = A[A.code.str.fullmatch(r"[1-9]\d{3}") & (A.volume > 0) & (A.close > 0)]
O, C, V = (A.pivot(index="date", columns="code", values=c).sort_index() for c in ("open", "close", "volume"))
Cf = C.ffill(); chg = Cf / Cf.shift(1) - 1; jump = chg.abs() > .11
liq = ((C * V).fillna(0).rolling(20).mean() >= 1e8) & (C >= 10) & ~jump.rolling(60, min_periods=1).max().astype(bool)
r5, r20 = Cf / Cf.shift(5) - 1, Cf / Cf.shift(20) - 1
dist = C / Cf.rolling(60, min_periods=55).mean() - 1
On = O.shift(-1); lock = On / Cf - 1 >= .095
fwd = {}
for k in (5, 20):
    bad = jump.iloc[::-1].rolling(k, min_periods=1).max().iloc[::-1].shift(-1).fillna(0).astype(bool)
    fwd[k] = (Cf.shift(-k) / On - 1).where(~bad & ~lock)
# 月營收：m 月的在 m+1 月 11 日起才算知道
R = pd.concat([pd.read_csv(D / "rev_5y.csv.gz", **s), pd.read_csv(D / "rev_hist.csv.gz", **s)]).drop_duplicates(["code", "ym"], keep="last")
rev = R.pivot(index="ym", columns="code", values="yoy")
ind = pd.read_csv(D / "stock_list.csv", **s).set_index("code").industry
dates = pd.Series(C.index, index=pd.to_datetime(C.index))
weeks = [w.iloc[-1] for _, w in dates.groupby(dates.index.to_period("W")) if len(w)]
weeks = [d for d in weeks if "2021-01-11" <= d and C.index.get_loc(d) + 5 < len(C)]
pr = lambda x: x.rank(pct=True) * 100
SETS = {"A 強度": ["s"], "B 強度＋位階": ["s", "p"], "C 強度＋營收": ["s", "g"], "D 三項": ["s", "p", "g"]}
rows = []
for d in weeks:
    i = C.index.get_loc(d); t = pd.Timestamp(d)
    m = str((t.to_period("M") - (1 if t.day >= 11 else 2)))
    if m not in rev.index: continue
    x = pd.DataFrame({"s5": r5.loc[d], "s20": r20.loc[d], "d": dist.loc[d], "g": rev.loc[m].reindex(C.columns), "ok": liq.loc[d]})
    for k in (5, 20): x[f"f{k}"] = fwd[k].iloc[i] if i + k < len(C) else np.nan
    x = x[x.ok & x.s5.notna() & x.d.notna() & x.s20.notna()]
    base = {k: x[f"f{k}"].mean() for k in (5, 20)}
    x["ind"] = ind.reindex(x.index)
    g = x.groupby("ind").agg(n=("s5", "size"), s5=("s5", "mean"), s20=("s20", "mean"), d=("d", "median"), g=("g", "median"), f5=("f5", "mean"), f20=("f20", "mean"))
    for unit, z in (("族群", g[g.n >= 5]), ("個股", x[x.g.notna()])):
        for win in ("s5", "s20"):
            P = pd.DataFrame({"s": pr(z[win]), "p": pr(-(z.d - .05).abs()), "g": pr(z.g)})
            for name, use in SETS.items():
                q = P[use].mean(axis=1).rank(pct=True, method="first"); tier = np.ceil(q * 4).clip(1, 4)
                for lab, mask in [(4, tier == 4), (3, tier == 3), (2, tier == 2), (1, tier == 1), (10, q > .9)]:
                    if lab == 10 and unit == "族群": continue
                    rows.append((d, unit, win, name, lab, int(mask.sum()), *(z.loc[mask, f"f{k}"].mean() - base[k] for k in (5, 20)), *(z.loc[mask, f"f{k}"].mean() for k in (5, 20))))
W = pd.DataFrame(rows, columns=["date", "unit", "win", "set", "tier", "n", "x5", "x20", "r5", "r20"])


def nw(x, lag):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x); e = x - x.mean()
    v = (e @ e + 2 * sum((1 - l / (lag + 1)) * (e[l:] @ e[:-l]) for l in range(1, lag + 1))) / n
    return x.mean(), x.mean() / np.sqrt(v / n), n


cut = C.index[max(0, C.index.searchsorted("2025-01-01") - 21)]  # 前段的持有期不能跨到後段
W["part"] = np.where(W.date <= cut, "前段", np.where(W.date >= "2025-01-01", "後段", ""))
W = W[W.part != ""]
out = []
for (u, w, s_, p), z in W.groupby(["unit", "win", "set", "part"]):
    for k, lag in ((5, 1), (20, 5)):
        pv = z.pivot(index="date", columns="tier", values=f"x{k}").dropna(how="all")
        r = dict(unit=u, win=w, set=s_, part=p, hold=k)
        for t_ in pv.columns:
            a, tt, n_ = nw(pv[t_], lag); r[f"m{t_}"] = a * 100; r[f"t{t_}"] = tt
        r["n"] = n_; r["beat"] = (pv[4] > 0).mean() * 100
        a, tt, _ = nw(pv[4] - pv[1], lag); r["ls"], r["tls"] = a * 100, tt
        raw = z[z.tier == 4].set_index("date")[f"r{k}"].dropna(); r["raw"] = raw.mean() * 100; r["worst"] = raw.min() * 100
        out.append(r)
T = pd.DataFrame(out).round(2)
if __name__ == "__main__":
    pd.set_option("display.width", 250, "display.max_columns", 40, "display.max_rows", 200, "display.unicode.east_asian_width", True)
    print("期間", C.index[0], C.index[-1], "週數", W.date.nunique(), "前段到", cut, "每週個股", round(W[(W.unit == "個股") & (W.tier < 5)].groupby("date").n.sum().mean() / 8), "族群", round(W[(W.unit == "族群")].groupby("date").n.sum().mean() / 8))
    print(T.to_string(index=False))
    T.to_json(pathlib.Path(__file__).with_name("result.json"), orient="records", force_ascii=False, indent=0)
    W.to_pickle("/tmp/W.pkl")
