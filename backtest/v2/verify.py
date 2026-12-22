"""用網站的 prices.py 重算回測裡的族群分數，兩份程式各寫各的，看對不對得上。
用法：python3 backtest/v2/run.py <資料夾> 之後，python3 backtest/v2/verify.py <資料夾>"""
import pathlib, sys, pandas as pd, numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parents[2])); sys.path.insert(0, str(pathlib.Path(__file__).parent))
import prices, run
G = pd.read_pickle("/tmp/G.pkl"); C, turn = run.C, run.turn
got = []
for d in ("2021-06-15", "2022-10-13", "2023-07-20", "2024-08-06", "2025-04-10", "2025-11-14", "2026-06-24", "2026-12-08", "2026-12-21"):
    i = C.index.get_loc(d); win = C.index[i - 69:i + 1]
    db = {"days": {x: {c: (float(p), float(t)) for c, p, t in zip(C.columns, C.loc[x], turn.loc[x]) if p == p} for x in win}, "ex": {}}
    r = prices.compute(db, [(g, cs, cs[:2]) for g, cs in run.reps[d[:7]].items()])
    z = G[G.date == d].set_index("g")
    for g, v in r["groups"].items():
        if g in z.index: got.append((d, g, v["score"], z.R5[g], v["ex"], z.e5[g] * 100, v["ex20"], z.e20[g] * 100, "dcba".index(v["tier"]), int(z.t_R5[g])))
T = pd.DataFrame(got, columns="date g site bt ex5 bt5 ex20 bt20 tier btier".split())
print(len(T), "筆；分數相關", round(T.site.corr(T.bt), 4), "平均差", round((T.site - T.bt).abs().mean(), 3), "最大差", round((T.site - T.bt).abs().max(), 3))
print("5 日差", round((T.ex5 - T.bt5).abs().max(), 2), "20 日差", round((T.ex20 - T.bt20).abs().max(), 2), "級別相同", round((T.tier == T.btier).mean() * 100, 1), "%")
print(T[T.tier != T.btier].round(3).to_string())
