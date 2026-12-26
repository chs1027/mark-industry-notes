"""抓證交所、櫃買中心每天的收盤價，算出每個族群的強弱和位階，存到 data/strength/日期.json。
全市場股價只放在 GitHub 的暫存區（.cache/），不放進專案。抓不到時網站會沿用上一次的結果。

強弱分數（規則怎麼選出來的見 backtest/v2/）：
  贏多少 = 代表股漲幅 − β × 一般股票漲幅的中位數，5 天和 20 天各算一次
  分數   = （5 天贏多少 ÷ 平常 5 天的波動 ＋ 20 天贏多少 ÷ 平常 20 天的波動）÷ 2，族群取代表股的中位數，再取最近 3 天平均
  所以平常就跳來跳去的族群，要漲得比平常多很多才算強。
一般股票：20 日平均成交 1 億元以上、股價 10 元以上的上市櫃股票，每檔算一票。
位階：看代表股離 20 日、60 日均線多遠（中位數）。"""
import gzip, json, pathlib, re, sys, threading, time, urllib.request
from statistics import median
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).parent
STORE, OUT = ROOT / ".cache/prices.json.gz", ROOT / "data/strength"
KEEP, NEED = 70, 64  # 保留幾個交易日、至少要幾天才算
T, P = "https://www.twse.com.tw/rwd/zh/", "https://www.tpex.org.tw/www/zh-tw/"
LEVELS = ((.45, "a"), (.10, "b"), (-.35, "c"))  # 分數多少以上算最強、偏強、普通，其餘最弱（用 2021～2024 年的資料定的）
# 首頁「這幾天的漲跌」用的代表股，每檔算一票
SECTORS = {"半導體": "2330 2303 2454 3711", "記憶體": "2408 2344 8299 2337", "ABF 載板／PCB": "3037 8046 3189 2368 2383",
           "AI 伺服器／散熱／電源／光通訊": "2317 2382 3231 6669 3017 3324 2308 2301 3081 4979"}
FAR = 20  # 站上兩條均線，而且比 60 日均線高幾 % 以上算漲多


# ---------- 抓資料 ----------
def get(url, tries=3):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (mark-industry-notes; study project)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except Exception as e:
            err = e
            time.sleep(5 * (k + 1))
    raise err


def num(s):
    try:
        return float(re.sub(r"<[^>]+>|,", "", str(s)).strip())
    except ValueError:
        return None


def table(j, *need):
    """找出含有指定欄位的表，一列回傳一個 dict"""
    for t in j.get("tables") or [j]:
        f = [re.sub(r"<[^>]+>|\s", "", x) for x in (t or {}).get("fields") or []]
        if all(n in f for n in need):
            return [dict(zip(f, r)) for r in t.get("data") or []]
    return []


def roc(s):
    y, m, d = map(int, re.findall(r"\d+", s)[:3])
    return f"{y + 1911}-{m:02d}-{d:02d}"


def twse(day):
    j = get(f"{T}afterTrading/MI_INDEX?date={day.replace('-', '')}&type=ALLBUT0999&response=json")
    return {r["證券代號"]: (num(r["收盤價"]), num(r["成交金額"])) for r in table(j, "證券代號", "收盤價", "成交金額")}


def tpex(day):
    j = get(f"{P}afterTrading/otc?date={day.replace('-', '%2F')}&type=EW&response=json")
    if j.get("date") != day.replace("-", ""):  # 休市日會回傳別天的資料
        return {}
    return {r["代號"]: (num(r["收盤"]), num(r["成交金額(元)"])) for r in table(j, "代號", "收盤", "成交金額(元)")}


def exright(a, b):
    """除權息當天的參考價：{(日期, 代號): 參考價}"""
    out = {}
    j = get(f"{T}exRight/TWT49U?startDate={a.replace('-', '')}&endDate={b.replace('-', '')}&response=json")
    for r in table(j, "股票代號", "除權息參考價"):
        out[roc(r["資料日期"]), r["股票代號"].strip()] = num(r["除權息參考價"])
    j = get(f"{P}bulletin/exDailyQ?startDate={a.replace('-', '%2F')}&endDate={b.replace('-', '%2F')}&response=json")
    for r in table(j, "代號", "除權息參考價"):
        out[roc(r["除權息日期"]), r["代號"].strip()] = num(r["除權息參考價"])
    return out


def taiex(db):
    """補上最近幾天的加權指數收盤，回傳有沒有新增"""
    idx, days = db.setdefault("idx", {}), sorted(db["days"])[-8:]
    miss = [s for s in days if s not in idx]
    for m in sorted({s[:7] for s in miss}):
        j = get(f"{T}TAIEX/MI_5MINS_HIST?date={m.replace('-', '')}01&response=json")
        idx.update({roc(r["日期"]): num(r["收盤指數"]) for r in table(j, "日期", "收盤指數")})
        time.sleep(3)
    return any(s in idx for s in miss)


def value(db):
    """最近一個交易日的本益比、股價淨值比：{代號: [本益比, 淨值比]}，虧損的公司沒有本益比（None）"""
    s = max(db["days"])
    if (db.get("pe") or {}).get("date") == s:
        return False
    v = {}
    for url, code in ((f"{T}afterTrading/BWIBBU_d?date={s.replace('-', '')}&selectType=ALL&response=json", "證券代號"),
                      (f"{P}afterTrading/peQryDate?date={s.replace('-', '%2F')}&response=json", "股票代號")):
        j = get(url)
        if str(j.get("date", "")).replace("/", "") != s.replace("-", ""):
            raise ValueError(f"本益比日期不對：{j.get('date')}")
        rows = table(j, code, "本益比", "股價淨值比")
        v.update({r[code].strip(): [num(r["本益比"]), num(r["股價淨值比"])] for r in rows})
        time.sleep(3)
    if len(v) < 1200:
        raise ValueError(f"本益比只有 {len(v)} 檔")
    db["pe"] = {"date": s, "v": v}
    return True


def insti(db):
    """補上最近 5 個交易日外資、投信的買賣超（股數）：{日期: {代號: [外資, 投信]}}

    投信的數字下午先公布一次，晚上還會更正。所以當天 22 點以前抓的先用著，之後每次更新都重抓，到 22 點以後抓到的才算定案"""
    box, final, new = db.setdefault("inst", {}), db.setdefault("inst_final", []), False
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H")
    for s in sorted(db["days"])[-5:]:
        if s in box and s in final:
            continue
        a = get(f"{T}fund/T86?date={s.replace('-', '')}&selectType=ALLBUT0999&response=json")
        rows = {x["證券代號"].strip(): [num(x["外陸資買賣超股數(不含外資自營商)"]), num(x["投信買賣超股數"])]
                for x in table(a, "證券代號", "投信買賣超股數")} if a.get("date") == s.replace("-", "") else {}
        b = get(f"{P}insti/dailyTrade?type=Daily&sect=EW&date={s.replace('-', '%2F')}&response=json")
        t = (b.get("tables") or [{}])[0]
        ok = b.get("date") == s.replace("-", "") and len(t.get("fields") or []) == 24  # 欄名重複，照位置取：4 外資、13 投信
        otc = {x[0].strip(): [num(x[4]), num(x[13])] for x in t.get("data") or []} if ok else {}
        if len(rows) > 500 and len(otc) > 300:
            got = {c: v for c, v in {**rows, **otc}.items() if re.fullmatch(r"[1-9]\d{3}", c)}
            done = now >= s + " 22"
            new = new or done or got != box.get(s); box[s] = got
            if done:
                final.append(s)
        time.sleep(3)
    for s in sorted(box)[:-8]:
        del box[s]
    final[:] = [s for s in final if s in box]
    return new


def update(db, budget=1500):
    """補上缺的交易日。db = {"days": {日期: {代號: [收盤, 成交金額]}}, "off": [休市日], "ex": {"日期 代號": 參考價}}"""
    now = datetime.now(timezone(timedelta(hours=8)))
    today = now.strftime("%Y-%m-%d")
    last = now if now.hour >= 14 else now - timedelta(days=1)
    want, d = [], last
    while len(want) < KEEP and (last - d).days < 160:
        s = d.strftime("%Y-%m-%d")
        if d.weekday() < 5 and s not in db["off"]:
            want.append(s)
        d -= timedelta(days=1)
    miss = [s for s in want if s not in db["days"]]
    if not miss:
        return False
    got, t0 = ({}, {}), time.time()

    def run(fn, box):
        for s in miss:  # 從最近的開始補
            if time.time() - t0 > budget:
                return
            try:
                box[s] = fn(s)
            except Exception as e:
                print(f"::warning::{fn.__name__} {s} 沒抓到：{e!r}")
            time.sleep(3)

    th = [threading.Thread(target=run, args=a) for a in ((twse, got[0]), (tpex, got[1]))]
    [t.start() for t in th], [t.join() for t in th]
    new = []
    for s in miss:
        a, b = got[0].get(s), got[1].get(s)
        if a and b and len(a) > 800 and len(b) > 500:
            db["days"][s] = {c: v for c, v in {**a, **b}.items() if re.fullmatch(r"[1-9]\d{3}", c) and v[0]}
            new.append(s)
        elif a == {} and b == {} and s < today:
            db["off"].append(s)
        else:
            print(f"{s} 還沒有完整資料，下次再抓")
    if new:
        for (s, c), v in exright(min(new), max(new)).items():
            db["ex"][f"{s} {c}"] = v
        print("新增", len(new), "個交易日，最新", max(new))
    keep = sorted(db["days"])[-KEEP:]
    db["days"] = {s: db["days"][s] for s in keep}
    db["ex"] = {k: v for k, v in db["ex"].items() if k[:10] >= keep[0]} if keep else {}
    return bool(new)


# ---------- 計算 ----------
def series(db, days):
    """每檔股票的還原走勢（第一天是 1）、每天漲跌"""
    lv, rt, prev = {}, {}, {}
    for i, s in enumerate(days):
        px = db["days"][s]
        for c in set(px) | set(prev):
            p = px.get(c, [None])[0]
            r = 0.0
            if p and prev.get(c):
                r = p / (db["ex"].get(f"{s} {c}") or prev[c]) - 1
            lv.setdefault(c, []).append((lv[c][-1] if lv.get(c) else 1.0) * (1 + r))
            rt.setdefault(c, []).append(r)
            if p:
                prev[c] = p
    return lv, rt


def fair(lv, rt, pool, k):
    """k 天前收盤後，每檔股票的公平分數：{代號: 分數}。只用到那一天為止的資料。"""
    end = lambda x: x[:len(x) - k] if k else x
    L, R = {c: end(lv[c]) for c in lv}, {c: end(rt[c]) for c in rt}
    gain = lambda c, n: L[c][-1] / L[c][-1 - n] - 1
    mkt = [median([R[c][-t] for c in pool if len(R[c]) >= t]) for t in range(60, 0, -1)]  # 一般股票每天漲跌的中位數
    base = {n: median([gain(c, n) for c in pool if len(L[c]) > n]) for n in (5, 20)}

    def one(c):
        x = R[c][-60:]; m = mkt[-len(x):]; n = len(x)
        if n < 25:
            return None
        mx, mm = sum(x) / n, sum(m) / n
        slope = sum((a - mx) * (b - mm) for a, b in zip(x, m)) / sum((b - mm) ** 2 for b in m)
        beta = min(2, max(.3, slope / 2 + .5))  # 和 1 各取一半，避免估過頭
        d = [a - b for a, b in zip(x, m)]; md = sum(d) / n
        sig = max(.01, (sum((v - md) ** 2 for v in d) / (n - 1)) ** .5)  # 平常一天的波動
        return sum((gain(c, w) - beta * base[w]) / (sig * w ** .5) for w in (5, 20)) / 2
    return one


def tier_name(score, ex5, ex20):
    t = next((k for v, k in LEVELS if score >= v), "d")
    if t in "ab" and not (ex5 > 0 and ex20 > 0):  # 5 天和 20 天都贏一般股票，才能叫最強或偏強
        return "c"
    if t == "d" and not (ex5 < 0 and ex20 < 0):  # 兩段都輸，才能叫最弱
        return "c"
    return t


def stage_name(d20, d60):
    if d20 >= 0:
        return "反彈中" if d60 < 0 else "漲多" if d60 > FAR else "上漲中"
    return "回檔中" if d60 >= 0 else "下跌中"


def compute(db, groups, date=None):
    days = [s for s in sorted(db["days"]) if not date or s <= date]
    if len(days) < NEED:
        raise SystemExit(f"股價只有 {len(days)} 天，還不夠算")
    cut = {**db, "days": {s: db["days"][s] for s in days}}
    lv, rt = series(cut, days)
    now = db["days"][days[-1]]
    ok = lambda c: c in now and len(lv[c]) >= 26 and max(map(abs, rt[c][-22:])) <= .11  # 減資、分割那幾天不算
    ret = lambda c, n: (lv[c][-1] / lv[c][-1 - n] - 1) * 100
    pool = [c for c in now if ok(c) and now[c][0] >= 10 and
            sum((db["days"][s].get(c) or [0, 0])[1] or 0 for s in days[-20:]) / 20 >= 1e8]
    base, base20 = median([ret(c, 5) for c in pool]), median([ret(c, 20) for c in pool])
    marks = [fair(lv, rt, pool, k) for k in range(3)]  # 今天、昨天、前天
    five = [db.get("inst", {}).get(s) for s in days[-5:]]
    out = {}
    for name, codes, stars in groups:
        have = [c for c in codes if ok(c)]
        if not have:
            print("::warning::", name, "沒有可以算的代表股")
            continue
        score = [median(v) for v in ([x for x in (f(c) for c in have) if x is not None] for f in marks) if v]
        score = sum(score) / len(score)
        r5, r20 = median([ret(c, 5) for c in have]), median([ret(c, 20) for c in have])
        ex, ex20 = r5 - base, r20 - base20
        ma = lambda c, n: (lv[c][-1] / (sum(lv[c][-n:]) / n) - 1) * 100
        d20, d60 = median([ma(c, 20) for c in have]), median([ma(c, 60) for c in have if len(lv[c]) >= 60] or [0])
        st = [c for c in stars if c in have] or have
        out[name] = dict(tier=tier_name(score, ex, ex20), score=round(score, 2), ex=round(ex, 1), ex20=round(ex20, 1), r5=round(r5, 1), r20=round(r20, 1),
                         stage=stage_name(d20, d60), d20=round(d20, 1), d60=round(d60, 1), win=sum(ret(c, 5) > base for c in have),
                         inst={c: [round(sum((f.get(c) or [0, 0])[k] or 0 for f in five) / 1000) for k in (0, 1)] for c in st} if all(five) else {},
                         stocks={c: [now[c][0], round(ret(c, 5), 1), round(ret(c, 20), 1)] for c in have})
    return dict(date=days[-1], since=days[-5], base=round(base, 1), base20=round(base20, 1), pool=len(pool), groups=out)


def daily(db, n=5):
    """最近 n 個交易日，加權指數和各產業代表股的當天漲跌幅"""
    days = sorted(db["days"]); _, rt = series(db, days); idx = db.get("idx", {}); out = []
    for k in range(-n, 0):
        a, b = idx.get(days[k - 1]), idx.get(days[k])
        row = {"大盤": round((b / a - 1) * 100, 2)} if a and b else {}
        for name, codes in SECTORS.items():
            v = [rt[c][k] for c in codes.split() if c in db["days"][days[k]] and len(rt.get(c, [])) >= n and abs(rt[c][k]) <= .11]
            if v:
                row[name] = round(sum(v) / len(v) * 100, 1)
        out.append({"date": days[k], "pct": row})
    if a and b:  # 最後一天多存收盤點數和每檔漲跌，給收盤後的首頁用
        out[-1]["close"] = [round(b, 2), round(b - a, 2)]
    out[-1]["stk"] = {name: {c: round(rt[c][-1] * 100, 1) for c in codes.split() if c in db["days"][days[-1]] and len(rt.get(c, [])) >= n and abs(rt[c][-1]) <= .11}
                      for name, codes in SECTORS.items()}
    return out


def group_codes():
    import build
    d = build.read_groups()
    pick = lambda s: (re.findall(r"(?<!\d)([1-9]\d{3})(?!\d)", s), re.findall(r"★\s*[^、★\d]*([1-9]\d{3})", s))
    return [(g["name"], *pick(g["stocks"])) for g in d["groups"]] + [(w[0], *pick(w[2].split("；")[0])) for w in d["watch"] if "★" in w[2]]


def save(res):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{res['date']}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("強弱算到", res["date"], "一般股票", res["base"], res["base20"], {k: (v["tier"], v["score"], v["ex"], v["ex20"], v["stage"]) for k, v in res["groups"].items()})


if __name__ == "__main__":
    db = json.loads(gzip.decompress(STORE.read_bytes())) if STORE.exists() else {"days": {}, "off": [], "ex": {}}
    new = False
    if "--offline" not in sys.argv:
        new = update(db)
        for label, fn in (("加權指數", taiex), ("法人買賣超", insti), ("本益比", value)):
            try:
                new = fn(db) or new
            except Exception as e:
                print(f"::warning::{label}沒抓到，下次再補：{e!r}")
    if new:
        STORE.parent.mkdir(exist_ok=True)
        STORE.write_bytes(gzip.compress(json.dumps(db, separators=(",", ":")).encode()))
        (ROOT / ".cache/new").touch()
    if db.get("pe"):  # 只存網站有介紹的公司
        f = ROOT / "data/revenue.json"
        known = json.loads(f.read_text("utf-8"))["cos"] if f.exists() else {}
        (ROOT / "data/pe.json").write_text(json.dumps({"date": db["pe"]["date"], "v": {c: x for c, x in sorted(db["pe"]["v"].items()) if c in known}}, ensure_ascii=False) + "\n", "utf-8")
    save(compute(db, group_codes(), next((a for a in sys.argv[1:] if a[0] != "-"), None)))
    (ROOT / "data/daily.json").write_text(json.dumps(daily(db), ensure_ascii=False, indent=1) + "\n", "utf-8")
