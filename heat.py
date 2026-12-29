"""熱度頁的熱度牆：把全市場分成 73 個產業和 17 個題材，算出從最熱到最冷的順序，存到 data/heat/日期.json。

・熱度分數、分級全部直接呼叫 prices.py 的 compute，這裡沒有自己的公式。股價也用 prices.py 存在 .cache/ 的，不另外抓。
・哪家公司在哪一組，寫在 industry_classes.txt。標 ※（待確認）的公司不當代表股。
・代表股：看上個月最後一個交易日往前 20 天，取平均成交金額最大的 5 家，一個月換一次。門檻和「一般股票」相同。
  成交夠大的公司不到 5 家，就不排名。有 1 到 4 家的，用同一個公式另外算「參考熱度」，不放進名次。
・順序：先照分級（最熱、偏熱、普通、最冷），同一級照熱度分數，同分看 5 天差距。
build.py 只讀最新的那一份來畫，所以某一天沒算出來，網站會留上一份，並寫出那一份的日期。

    python heat.py               算最新一天
    python heat.py 2026-12-24    算到指定的那一天"""
import gzip, json, re, sys
from statistics import median
import prices as P

CLASSES, OUT = P.ROOT / "industry_classes.txt", P.ROOT / "data/heat"
REPS, BACK = 5, 5  # 代表股幾家；「變熱、變冷」跟幾個交易日前比
KINDS = ("產業", "題材")
# 說明卡上寫的大類，把小的併在一起
BIG = {"國防航太": "機電、綠能與軍工", "機械與自動化": "機電、綠能與軍工", "電力與綠能": "機電、綠能與軍工", "營建": "原物料與營建", "原物料": "原物料與營建",
       "消費": "生活消費", "車輛與運動": "生活消費", "紡織製鞋": "生活消費", "公用與民生服務": "生活消費", "電子通路": "軟體與通路", "軟體與網路": "軟體與通路"}


def read_classes():
    """一行一組：產業|大類|全名=短名|2330台積電,2303聯電,…（※ 是待確認）。題材那幾行只有代號"""
    groups, names, unsure, short, big = {"產業": {}, "題材": {}, "不排": {}}, {}, set(), {}, {}
    for line in CLASSES.read_text("utf-8").splitlines():
        if not line or line[0] == "#":
            continue
        kind, b, name, body = line.split("|")
        name, _, s = name.partition("=")
        if name in groups["產業"] or name in groups["題材"]:
            raise SystemExit(f"分類表的名稱重複：{name}")
        short[name], big[name] = s or name, BIG.get(b, b)
        codes = []
        for x in body.split(","):
            c, n = x[:4], x[4:]
            if n.endswith("※"):
                unsure.add(c); n = n[:-1]
            if n:
                names[c] = n
            codes.append(c)
        groups[kind][name] = codes
    if len(set(short.values())) < len(short):
        raise SystemExit("分類表的短名重複")
    return groups, names, unsure, short, big


def active(db, days):
    """到 days 最後一天為止的「一般股票」：{代號: 20 日平均成交金額}。門檻和 prices.compute 一樣"""
    lv, rt = P.series({**db, "days": {s: db["days"][s] for s in days}}, days)
    now, out = db["days"][days[-1]], {}
    for c in now:
        money = sum((db["days"][s].get(c) or [0, 0])[1] or 0 for s in days[-20:]) / 20
        if len(lv[c]) >= 26 and max(map(abs, rt[c][-22:])) <= .11 and now[c][0] >= 10 and money >= 1e8:
            out[c] = money
    return out


def path(lv, codes, pool, n=20):
    """畫折線用：這 n 天，代表股漲幅的中位數減一般股票漲幅的中位數。最後一點就是 20 天差距"""
    mid = lambda cs, k: median([lv[c][-1 - k] / lv[c][-1 - n] - 1 for c in cs if len(lv[c]) > n]) * 100
    return [round(mid(codes, k) - mid(pool, k), 1) for k in range(n, -1, -1)]


def work(db, date=None):
    groups, names, unsure, short, big = read_classes()
    days = [s for s in sorted(db["days"]) if not date or s <= date]
    if len(days) < P.NEED:
        raise SystemExit(f"股價只有 {len(days)} 天，要 {P.NEED} 天")
    base = [s for s in days if s[:7] < days[-1][:7]]  # 上個月最後一個交易日為止
    if len(base) < 26:
        raise SystemExit("上個月底以前的股價不到 26 天，還不能挑代表股")
    act = active(db, base)
    who = {k: {n: sorted((c for c in cs if c in act and c not in unsure), key=lambda c: (-act[c], c)) for n, cs in groups[k].items()} for k in KINDS}
    todo = [(n, v[:REPS], []) for g in who.values() for n, v in g.items() if len(v) >= REPS]
    res, pool = P.compute(db, todo, days[-1]), active(db, days)
    if res["pool"] != len(pool):  # 門檻萬一和 prices.py 不同步，就停下來
        raise SystemExit(f"一般股票家數對不起來：prices.py {res['pool']}，heat.py {len(pool)}")
    old = P.compute(db, todo, days[-1 - BACK]) if len(days) - BACK >= P.NEED else None
    lv, _ = P.series({**db, "days": {s: db["days"][s] for s in days}}, days)
    out = dict(date=res["date"], since=res["since"], prev=old["date"] if old else "", base=base[-1], pool=res["pool"])
    good = {n: st for n, st in res["groups"].items() if len(st["stocks"]) >= REPS - 1}  # 月中有一家剛好減資，少一家還可以算
    for k in KINDS:
        rows = [dict(name=n, short=short[n], big=big[n], **{x: good[n][x] for x in ("tier", "score", "ex", "ex20", "win")},
                     was=old["groups"][n]["tier"] if old and n in old["groups"] else "", enough=len(v), money=round(sum(act[c] for c in v) / 1e8),
                     stocks=[[c, names.get(c, c), x[1]] for c, x in good[n]["stocks"].items()], line=path(lv, good[n]["stocks"], pool))
                for n, v in who[k].items() if n in good]
        out[k] = sorted(rows, key=lambda r: (r["tier"], -r["score"], -r["ex"], r["name"]))
        out["先不排" + k] = {n: len(v) for n, v in sorted(who[k].items(), key=lambda x: (-len(x[1]), x[0])) if n not in good}
    # 「每週觀察」和產業頁用的位階和法人。先不排名的組也算一份，只拿來描述，不分級
    few = [(n, v, []) for g in who.values() for n, v in g.items() if 0 < len(v) < REPS]
    ref = P.compute(db, few, days[-1])["groups"] if few else {}
    ref_old = P.compute(db, few, days[-1 - BACK])["groups"] if few and old else {}
    for k in KINDS:  # 參考熱度：公式和分級一樣，只是公司太少，不和其他組排名次
        rows = [dict(name=n, short=short[n], big=big[n], **{x: ref[n][x] for x in ("tier", "score", "ex", "ex20", "win")},
                     was=ref_old[n]["tier"] if n in ref_old else "", enough=len(v),
                     stocks=[[c, names.get(c, c), x[1]] for c, x in ref[n]["stocks"].items()], line=path(lv, ref[n]["stocks"], pool))
                for n, v in who[k].items() if n in ref]
        out["參考" + k] = sorted(rows, key=lambda r: (r["tier"], -r["score"], -r["ex"], r["name"]))
    out["細節"] = {n: dict(stage=x["stage"], d20=x["d20"], d60=x["d60"],
                         stocks=[[c, names.get(c, c), v[1], *x["inst"].get(c, [])] for c, v in x["stocks"].items()])
                 for n, x in {**good, **ref}.items()}
    listed = {c for k in ("產業", "不排") for g in groups[k].values() for c in g}
    by = lambda cs: "、".join(c + names.get(c, "") for c in sorted(cs, key=lambda c: -act[c])) or "沒有"
    print(f"熱度牆算到 {out['date']}，代表股看 {out['base']} 為止 20 天，一般股票 {out['pool']} 家")
    print("成交夠大、但分類表沒有的：", by(c for c in act if c not in listed))
    print("成交夠大、但待確認的：", by(c for c in act if c in unsure))
    return out


if __name__ == "__main__":
    if not P.STORE.exists():
        raise SystemExit("還沒有股價，先跑 prices.py")
    w = work(json.loads(gzip.decompress(P.STORE.read_bytes())), next(iter(sys.argv[1:]), None))
    for k in KINDS:
        print(f"{k}排名 {len(w[k])} 個，先不排 {len(w['先不排' + k])} 個，其中有參考熱度 {len(w['參考' + k])} 個：", "、".join(f"{i}{r['short']}" for i, r in enumerate(w[k], 1)))
    pe = json.loads(gzip.decompress(P.STORE.read_bytes())).get("pe")  # 產業頁用的本益比，只存有列出來的公司
    if pe:
        mine = sorted({s[0] for x in w["細節"].values() for s in x["stocks"]} & set(pe["v"]))
        (P.ROOT / "data/pe_more.json").write_text(json.dumps({"date": pe["date"], "v": {c: pe["v"][c] for c in mine}}, ensure_ascii=False) + "\n", "utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    body = json.dumps(w, ensure_ascii=False, indent=1)
    (OUT / f"{w['date']}.json").write_text(re.sub(r"\[\s+([^\[\]{}]*?)\s+\]", lambda m: "[" + " ".join(m[1].split()) + "]", body) + "\n", "utf-8")
