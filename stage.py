"""題材階段紀錄：每天判斷題材走到醞釀、發酵、狂熱、退潮的哪一段，20 個交易日後自動對答案。

・只往後加，寫過的判斷不會改。規則要改就加新的代號，舊的繼續記，才比得出誰準。
・只用 prices.py 存在 .cache/ 的股價和法人、data/revenue.json 的月營收，另外只補加權指數。
・這是練習紀錄，不下單、不是買賣建議，還沒通過考試前不放上網站。"""
import gzip, json, random, sys, time
from statistics import mean, median
import prices as P

LOG = P.ROOT / "data/stage.json"
HOLD, COST = 20, .00685                 # 抱幾個交易日、一次買賣的成本
MAIN = "T3"                             # 現在用的公式，其他是一起跑的挑戰者
RULES = {"T1": dict(inst=False, rev=False), "T2": dict(inst=True, rev=False), "T3": dict(inst=True, rev=True)}
HOT, LIMIT, MIN_CALLS = 20, .095, 30    # 狂熱：比 60 日線高幾 %；當天漲幾成以上算漲停；至少幾次才談換公式


def accel(m):
    """最近 3 個月合計年增率 − 最近 12 個月合計年增率（百分點），資料不夠回傳 None"""
    ks = sorted(m)
    want = [ks[-1]] if ks else []
    while want and len(want) < 24:
        y, mo = map(int, want[-1].split("-"))
        want.append(f"{y - (mo == 1)}-{(mo - 2) % 12 + 1:02d}")
    if len(want) < 24 or any(k not in m for k in want):
        return None
    v = [m[k][0] for k in want]
    old3, old12 = sum(v[12:15]), sum(v[12:24])
    return ((sum(v[:3]) / old3) - (sum(v[:12]) / old12)) * 100 if old3 > 0 and old12 > 0 else None


def facts(db, days, codes, leader, cos):
    """days 最後一天收盤後看得到的東西"""
    lv, rt = P.series({**db, "days": {s: db["days"][s] for s in days}}, days)
    have = [c for c in codes if c in lv and len(lv[c]) >= 60]
    if leader not in have or len(have) < 3:
        return None
    x, ix = lv[leader], [db["idx"].get(s) for s in days[-21:]]
    if not all(ix):
        return None
    line = [1.0]                                              # 題材指數：每天平均漲跌乘起來
    for k in range(-59, 0):
        line.append(line[-1] * (1 + mean(rt[c][k] for c in have)))
    box = [(db.get("inst", {}).get(s) or {}).get(leader) if s in db.get("inst", {}) else None for s in days[-5:]]
    got = [(b[0] or 0) + (b[1] or 0) if b else 0 for b in box] if all(s in db.get("inst", {}) for s in days[-5:]) else None
    ac = [a for a in (accel(cos.get(c, {}).get("m", {})) for c in codes) if a is not None]
    return dict(high=x[-1] >= max(x[-60:]) * .99999, up20=x[-1] > mean(x[-20:]),
                lead20=round((x[-1] / x[-21] - ix[-1] / ix[0]) * 100, 1),
                buy=None if got is None else [sum(g > 0 for g in got), round(sum(got) / 1000)],
                rev=round(median(ac), 1) if len(ac) >= 3 else None,
                limit=sum(max(rt[c][-5:]) >= LIMIT for c in have), n=len(have),
                d60=round((line[-1] / mean(line) - 1) * 100, 1), gain60=round((line[-1] - 1) * 100, 1),
                mkt_up=ix[-1] > mean(ix[1:]))


def judge(f, rule, was, recent):
    """was：昨天的階段；recent：最近 60 個交易日內有沒有發酵或狂熱過"""
    if recent and not f["up20"]:
        return "退潮"
    if (f["limit"] >= max(2, (f["n"] + 1) // 2) and f["d60"] > 0) or f["d60"] >= HOT:
        return "狂熱"
    if was == "發酵":
        return "發酵"
    buy = not rule["inst"] or bool(f["buy"] and f["buy"][0] >= 3 and f["buy"][1] > 0)
    rev = not rule["rev"] or (f["rev"] is not None and f["rev"] > 0)
    if f["high"] and buy and rev:
        return "發酵"
    return "醞釀" if f["up20"] and f["lead20"] > 0 else "沒有"


def pick_leader(db, days, codes):
    amt = lambda c: sum((db["days"][s].get(c) or [0, 0])[1] or 0 for s in days[-60:])
    return max(codes, key=amt)


def fill_index(db, days):
    idx = db.setdefault("idx", {})
    for m in sorted({s[:7] for s in days if not idx.get(s)}):
        j = P.get(f"{P.T}TAIEX/MI_5MINS_HIST?date={m.replace('-', '')}01&response=json")
        idx.update({P.roc(r["日期"]): P.num(r["收盤指數"]) for r in P.table(j, "日期", "收盤指數")})
        time.sleep(3)


def add_day(log, db, days, groups, cos):
    """記下 days 最後一天的判斷"""
    s, first, out = days[-1], not log["days"], {}
    past = sorted(log["days"])[-60:]
    for name, codes in groups:
        codes = [c for c in codes if c in db["days"][s]]
        if len(codes) < 3:
            continue
        lead = log["leader"].get(name, {})
        if lead.get("month") != s[:7] or lead.get("code") not in codes:
            lead = log["leader"][name] = {"month": s[:7], "code": pick_leader(db, days, codes)}
        f = facts(db, days, codes, lead["code"], cos)
        if not f:
            print("::warning::", s, name, "資料不夠，今天不判斷")
            continue
        st = {}
        for r, rule in RULES.items():
            seen = [log["days"][d][name]["stage"].get(r) for d in past if name in log["days"][d]]
            was = seen[-1] if seen else None
            recent = False
            for z in seen:                                     # 60 個交易日內發酵或狂熱過，龍頭在 20 日線下就一直算退潮
                recent = True if z in ("發酵", "狂熱") else recent if z == "退潮" else recent
            st[r] = judge(f, rule, was, recent)
            busy = any(c["name"] == name and c["rule"] == r and c["stage"] == st[r] and "ret" not in c for c in log["calls"])
            if not first and was is not None and st[r] != was and st[r] != "沒有" and not busy:
                log["calls"].append(dict(date=s, name=name, rule=r, stage=st[r], leader=lead["code"], codes=codes, facts=f))
        out[name] = dict(leader=lead["code"], stage=st, facts=f)
    log["days"][s] = out


def settle(log, db):
    """隔天收盤買、抱 20 個交易日，時間到就對答案"""
    days = sorted(db["days"]); lv = None
    for c in log["calls"]:
        if "ret" in c or c["date"] not in days or days.index(c["date"]) + 1 + HOLD >= len(days):
            continue
        i = days.index(c["date"]) + 1; j = i + HOLD
        if not (db["idx"].get(days[i]) and db["idx"].get(days[j])):
            continue
        if lv is None:
            full = P.series(db, days)[0]
            lv = {k: [None] * (len(days) - len(v)) + v for k, v in full.items()}
        chg = lambda k: lv[k][j] / lv[k][i] - 1 if lv.get(k) and lv[k][i] else None
        own = [x for x in map(chg, c["codes"]) if x is not None]
        now = db["days"][c["date"]]; win = days[max(0, i - 20):i]
        pool = [k for k in now if now[k][0] >= 10 and sum((db["days"][s].get(k) or [0, 0])[1] or 0 for s in win) / len(win) >= 1e8]
        rest = [x for x in map(chg, pool) if x is not None]
        if len(own) < 3 or not rest:
            continue
        mkt = db["idx"][days[j]] / db["idx"][days[i]] - 1
        c.update(buy=days[i], sell=days[j], ret=round(mean(own) * 100, 2), mkt=round(mkt * 100, 2), avg=round(mean(rest) * 100, 2),
                 net=round((mean(own) - COST - mkt) * 100, 2))
    missed = [c for c in log["calls"] if "ret" not in c and c["date"] < days[0]]
    if missed:
        print("::warning::有", len(missed), "筆太久沒對答案，股價已經不在暫存裡")


def low_end(diff, seed=1):
    """差距的保守估計：以月份為單位重抽樣，取第 5 百分位"""
    ks = sorted(diff); rnd = random.Random(seed); out = []
    for _ in range(3000):
        v = [x for k in rnd.choices(ks, k=len(ks)) for x in diff[k]]
        out.append(mean(v))
    return sorted(out)[150]


def report(log):
    done = [c for c in log["calls"] if "ret" in c]
    sel = lambda r, st="發酵": [c for c in done if c["rule"] == r and c["stage"] == st]
    one = lambda v: dict(n=len(v), beat=round(mean(c["net"] > 0 for c in v) * 100), net=round(mean(c["net"] for c in v), 2)) if v else dict(n=0)
    rep = dict(main=MAIN, rules={r: one(sel(r)) for r in RULES}, stages={s: one(sel(MAIN, s)) for s in ("醞釀", "發酵", "狂熱", "退潮")}, why={}, advice=[])
    base = sel(MAIN)
    for name, ok in {"大盤站上 20 日線": lambda f: f["mkt_up"], "60 天漲不到 20%": lambda f: f["gain60"] < 20, "龍頭 20 天贏大盤 10 點以上": lambda f: f["lead20"] >= 10}.items():
        rep["why"][name] = {"是": one([c for c in base if ok(c["facts"])]), "否": one([c for c in base if not ok(c["facts"])])}
    for r in RULES:
        new = sel(r)
        if r == MAIN:
            continue
        if min(len(base), len(new)) < MIN_CALLS or len({c["date"][:7] for c in base} & {c["date"][:7] for c in new}) < 12:
            rep["advice"].append(f"{r}：次數還不夠，不能換（{MAIN} {len(base)} 次、{r} {len(new)} 次，各要 {MIN_CALLS} 次、同時有 12 個月）")
            continue
        both = {}
        for m in {c["date"][:7] for c in base} & {c["date"][:7] for c in new}:
            both[m] = [mean(c["net"] for c in new if c["date"][:7] == m) - mean(c["net"] for c in base if c["date"][:7] == m)]
        rep["advice"].append(f"{r}：{'可以考慮換，請 Mark 決定' if low_end(both) > 0 else '沒有明顯比較好，不換'}")
    return rep


def run(db, groups, cos, log):
    days = sorted(db["days"])
    last = max(log["days"], default="")
    todo = [s for s in days[59:] if s > last]
    todo = todo[-1:] if not last else todo                      # 第一次只記最新一天當起點，不補過去
    inst = db.get("inst", {})
    todo = [s for s in todo if s in inst or s != days[-1]]       # 當天法人還沒公布就先不判斷
    fill_index(db, days[-45:])
    for s in todo:
        add_day(log, db, days[:days.index(s) + 1], groups, cos)
    settle(log, db)
    return todo


if __name__ == "__main__":
    if not P.STORE.exists():
        raise SystemExit("沒有股價暫存檔，先跑 prices.py")
    db = json.loads(gzip.decompress(P.STORE.read_bytes()))
    cos = json.loads((P.ROOT / "data/revenue.json").read_text("utf-8"))["cos"]
    log = json.loads(LOG.read_text("utf-8")) if LOG.exists() else {"days": {}, "leader": {}, "calls": []}
    todo = run(db, [(g[0], g[1]) for g in P.group_codes()], cos, log)
    log["report"] = report(log)
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("題材階段新記", todo, {k: v["stage"][MAIN] for k, v in (log["days"][max(log["days"])] if log["days"] else {}).items()})
    print(json.dumps(log["report"], ensure_ascii=False))
