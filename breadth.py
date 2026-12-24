"""市場寬度：是大家都漲，還是少數股票在撐。算好存到 data/breadth.json，只描述現在，不預測。

寬度 = 收盤價站上自己 20 日均線的檔數 ÷ 有算的檔數。
有算的股票和產業熱度的「一般股票」相同：20 日平均成交 1 億元以上、股價 10 元以上的上市櫃股票，每檔算一票。
股價用 prices.py 存在 .cache/ 的資料，這裡只另外補加權指數，不重抓股價。"""
import gzip, json, time
import prices as P

HIGH, MID, LOW, SHOW = 70, 50, 30, 5   # 三個分級門檻、最近幾天


def grade(pct, index_up):
    if pct >= HIGH:
        return "普漲"
    if pct >= MID:
        return "過半偏強"
    if index_up:
        return "少數撐盤"
    return "過半偏弱" if pct >= LOW else "普遍偏弱"


def fill_index(db, days):
    """最近幾天的 20 日線要用到的加權指數，缺哪個月就補哪個月"""
    idx = db.setdefault("idx", {})
    for m in sorted({s[:7] for s in days if not idx.get(s)}):
        j = P.get(f"{P.T}TAIEX/MI_5MINS_HIST?date={m.replace('-', '')}01&response=json")
        idx.update({P.roc(r["日期"]): P.num(r["收盤指數"]) for r in P.table(j, "日期", "收盤指數")})
        time.sleep(3)
    miss = [s for s in days if not idx.get(s)]
    if miss:
        raise SystemExit(f"加權指數缺 {miss}，這次不算，沿用上一次的結果")


def one_day(db, days):
    """用到 days 最後一天為止的資料，算那一天的寬度"""
    lv, rt = P.series({**db, "days": {s: db["days"][s] for s in days}}, days)
    now = db["days"][days[-1]]
    ok = lambda c: c in now and len(lv[c]) >= 26 and max(map(abs, rt[c][-22:])) <= .11   # 減資、分割那幾天不算
    pool = [c for c in now if ok(c) and now[c][0] >= 10 and
            sum((db["days"][s].get(c) or [0, 0])[1] or 0 for s in days[-20:]) / 20 >= 1e8]
    if len(pool) < 100:
        raise SystemExit(f"{days[-1]} 只有 {len(pool)} 檔可以算，不合理，沿用上一次的結果")
    above = sum(lv[c][-1] > sum(lv[c][-20:]) / 20 for c in pool)
    ix = [db["idx"][s] for s in days[-20:]]
    pct = above / len(pool) * 100
    index_up = ix[-1] > sum(ix) / 20
    return dict(date=days[-1], n=len(pool), above=above, pct=round(pct, 1), up=sum(rt[c][-1] > 0 for c in pool),
                down=sum(rt[c][-1] < 0 for c in pool), index_up=index_up, grade=grade(pct, index_up))


def compute(db):
    days = sorted(db["days"])
    if len(days) < P.NEED:
        raise SystemExit(f"股價只有 {len(days)} 天，還不夠算")
    fill_index(db, days[-(20 + SHOW - 1):])
    hist = [one_day(db, days[:len(days) - k]) for k in range(SHOW - 1, -1, -1)]
    return {**hist[-1], "hist": [{k: h[k] for k in ("date", "pct", "grade")} for h in hist]}


if __name__ == "__main__":
    if not P.STORE.exists():
        raise SystemExit("沒有股價暫存檔，先跑 prices.py")
    res = compute(json.loads(gzip.decompress(P.STORE.read_bytes())))
    (P.ROOT / "data/breadth.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("市場寬度", res)
