"""6 套強弱規則的比較。用法：python3 backtest/v2/run.py <資料夾>（資料和規則見 plan.md）"""
import json, pathlib, sys, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
D = pathlib.Path(sys.argv[1]); s = {"dtype": {"code": str}}
# ---------- 股價：和第一次回測同樣的接法 ----------
b = pd.read_csv(D / "bt.csv.gz", **s); h = pd.read_csv(D / "history.csv.gz", **s)
last = "2026-10-05"; b = b[b.date <= last]
f = b[b.date == last].set_index("code").close / h[h.date == last].set_index("code").close
n = h[h.date > last].copy(); n["f"] = n.code.map(f); n = n[n.f.notna()]
for c in ("open", "close"): n[c] *= n.f
cols = ["date", "code", "open", "close", "volume"]
A = pd.concat([b[cols], n[cols]]); A = A[A.code.str.fullmatch(r"[1-9]\d{3}") & (A.volume > 0) & (A.close > 0)]
C, V = (A.pivot(index="date", columns="code", values=c).sort_index() for c in ("close", "volume"))
Cf = C.ffill(); chg = Cf / Cf.shift(1) - 1; jump = chg.abs() > .11
turn = (C * V).fillna(0)
liq = (turn.rolling(20).mean() >= 1e8) & (C >= 10) & ~jump.rolling(60, min_periods=1).max().astype(bool)
# ---------- 每檔股票的分數 ----------
med = lambda x: x.where(liq).median(axis=1)
m1 = med(chg); dx = chg.sub(m1, axis=0)
sig = dx.rolling(60, min_periods=55).std().clip(lower=.01)
mv = m1.rolling(60, min_periods=55).var()
beta = (chg.mul(m1, axis=0).rolling(60, min_periods=55).mean() - chg.rolling(60, min_periods=55).mean().mul(m1.rolling(60, min_periods=55).mean(), axis=0)).div(mv * 59 / 60, axis=0)
beta = (beta * .5 + .5).clip(.3, 2)
r = {k: Cf / Cf.shift(k) - 1 for k in (5, 20)}
M = {k: med(r[k]) for k in (5, 20)}
ex = {k: r[k].sub(M[k], axis=0) for k in (5, 20)}
exb = {k: r[k] - beta.mul(M[k], axis=0) for k in (5, 20)}
q5, q20 = 5 ** .5, 20 ** .5
part = {"R0": (ex[5], None), "R1": (ex[5] / q5, ex[20] / q20), "R2": (ex[5] / sig / q5, ex[20] / sig / q20), "R3": (exb[5] / sig / q5, exb[20] / sig / q20)}
fwd = {k: (Cf.shift(-k) / Cf - 1).where(~jump.iloc[::-1].rolling(k, min_periods=1).max().iloc[::-1].shift(-1).fillna(0).astype(bool)) for k in (5, 20)}
fx = {k: fwd[k].sub(fwd[k].where(liq).mean(axis=1), axis=0) for k in (5, 20)}
# ---------- 族群：每月選 5 檔代表股 ----------
ind = pd.read_csv(D / "stock_list.csv", **s).set_index("code").industry.reindex(C.columns)
t60 = turn.rolling(60).mean()
days = [d for d in C.index if d >= "2021-01-11"]
reps, cur = {}, ""
for d in days:
    if d[:7] != cur:
        cur = d[:7]; ok = liq.loc[d] & sig.loc[d].notna()
        t = t60.loc[d][ok]
        reps[cur] = {g: list(x.nlargest(5).index) for g, x in t.groupby(ind[t.index]) if len(x) >= 5 and g not in ("ETF", "其他")}
rows = []
arr = {k: v.to_numpy() for k, v in dict(a0=part["R0"][0], a1=part["R1"][0], b1=part["R1"][1], a2=part["R2"][0], b2=part["R2"][1], a3=part["R3"][0], b3=part["R3"][1], s=sig, f5=fx[5], f20=fx[20], e5=ex[5], e20=ex[20]).items()}
pos = {c: i for i, c in enumerate(C.columns)}; di = {d: i for i, d in enumerate(C.index)}
for d in days:
    i = di[d]
    for g, cs in reps[d[:7]].items():
        j = [pos[c] for c in cs]; m = {k: v[i, j] for k, v in arr.items()}
        md = lambda x: np.nanmedian(x) if np.isfinite(x).sum() >= 3 else np.nan
        rows.append((d, g, md(m["a0"]), *(md((m[f"a{k}"] + m[f"b{k}"]) / 2) for k in (1, 2, 3)), md(m["e5"]), md(m["e20"]), np.nanmean(m["s"]), np.nanmean(m["f5"]), np.nanmean(m["f20"])))
G = pd.DataFrame(rows, columns=["date", "g", "R0", "R1", "R2", "R3", "e5", "e20", "sig", "f5", "f20"]).sort_values(["g", "date"])
for a, b_ in (("R4", "R2"), ("R5", "R3")): G[a] = G.groupby("g")[b_].transform(lambda x: x.rolling(3, min_periods=1).mean())
RULES = ["R0", "R1", "R2", "R3", "R4", "R5"]
cut = C.index[C.index.searchsorted("2025-01-01") - 21]
G["part"] = np.where(G.date <= cut, "前段", np.where(G.date >= "2025-01-01", "後段", ""))
G = G[G.part != ""].dropna(subset=RULES)
hi = G.groupby("date").sig.transform("median"); G["wild"] = G.sig > hi


def nw(x, lag):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; k = len(x); e = x - x.mean()
    v = (e @ e + 2 * sum((1 - l / (lag + 1)) * (e[l:] @ e[:-l]) for l in range(1, lag + 1))) / k
    return x.mean(), x.mean() / np.sqrt(v / k)


TH, out = {}, []
dates = pd.Series(sorted(G.date.unique())); wk = set(dates.groupby(pd.to_datetime(dates).dt.to_period("W")).last())
for k in RULES:
    th = [G[G.part == "前段"][k].quantile(p) for p in (.25, .65, .85)]; TH[k] = th
    t = np.digitize(G[k], th).astype(float)  # 0 最弱 1 普通 2 偏強 3 最強
    if k != "R0":
        mix = np.sign(G.e5) != np.sign(G.e20)
        t = np.where(mix & (t == 3), 2, np.where(mix & (t == 0), 1, t))
    G["t_" + k] = t
    for p, z in G.groupby("part"):
        seq = {d: i for i, d in enumerate(sorted(z.date.unique()))}; o = z.date.map(seq)
        nx = z.groupby("g")["t_" + k].shift(-1); near = z.groupby("g").date.shift(-1).map(seq) - o == 1
        mv_ = (nx - z["t_" + k])[near].abs()
        ext = z["t_" + k].isin([0, 3]); w = z[z.date.isin(wk)]
        res = dict(rule=k, part=p, change=(mv_ > 0).mean() * 100, jump2=(mv_ >= 2).mean() * 100, wild=ext[z.wild].mean() * 100, calm=ext[~z.wild].mean() * 100)
        res["unfair"] = res["wild"] - res["calm"]
        for h_, lag in ((5, 1), (20, 5)):
            ic = w.groupby("date").apply(lambda x: x[k].corr(x[f"f{h_}"], method="spearman") if x[f"f{h_}"].notna().sum() >= 6 else np.nan)
            res[f"ic{h_}"], res[f"ict{h_}"] = nw(ic, lag)
            tm = w.pivot_table(index="date", columns="t_" + k, values=f"f{h_}")
            for q in (3, 2, 1, 0): res[f"f{h_}_{q}"] = tm[q].mean() * 100 if q in tm else np.nan
            top = tm[3].dropna(); res[f"top_t{h_}"] = nw(top, lag)[1]
        res["share"] = [round((z["t_" + k] == q).mean() * 100, 1) for q in (3, 2, 1, 0)]
        out.append(res)
T = pd.DataFrame(out)
F = T[T.part == "前段"].set_index("rule")
rk = pd.DataFrame({"穩": F.change.rank(), "公平": F.unfair.abs().rank(), "準5": (-F.ic5).rank(), "準20": (-F.ic20).rank()}); rk["平均名次"] = rk.mean(axis=1)
best = rk["平均名次"].idxmin()
if __name__ == "__main__":
    pd.set_option("display.width", 260, "display.max_columns", 60, "display.unicode.east_asian_width", True)
    print("期間", days[0], days[-1], "前段到", cut, "族群數", G.groupby("date").g.nunique().describe()[["min", "mean", "max"]].round(1).to_dict(), "週數", G[G.date.isin(wk)].groupby("part").date.nunique().to_dict())
    print(T.round(3).to_string(index=False)); print(rk.round(2)); print("門檻（最弱以下、偏強以上、最強以上）", {k: [round(x, 4) for x in v] for k, v in TH.items()}); print("當選", best)
    pathlib.Path(__file__).with_name("result.json").write_text(json.dumps(dict(table=json.loads(T.round(4).to_json(orient="records")), rank=json.loads(rk.round(3).to_json(orient="index")), thresholds={k: [round(float(x), 5) for x in v] for k, v in TH.items()}, best=best), ensure_ascii=False, indent=1) + "\n", "utf-8")
    G.to_pickle("/tmp/G.pkl")
