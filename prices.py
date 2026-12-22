"""抓證交所、櫃買中心每天的收盤價，算出每個族群的強弱和位階，存到 data/strength/日期.json。
全市場股價只放在 GitHub 的暫存區（.cache/），不放進專案。抓不到時網站會沿用上一次的結果。

強弱：代表股最近 5 個交易日漲跌的中位數，減掉大盤同期的中位數（中位數是排在中間那檔，不會被一檔暴漲帶歪）。
大盤：20 日平均成交 1 億元以上、股價 10 元以上的上市櫃股票，每檔算一票。
位階：看 ★ 指標股平均離 20 日、60 日均線多遠。"""
import gzip, json, pathlib, re, sys, threading, time, urllib.request
from statistics import median
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).parent
STORE, OUT = ROOT / ".cache/prices.json.gz", ROOT / "data/strength"
KEEP, NEED = 70, 60  # 保留幾個交易日、至少要幾天才算
T, P = "https://www.twse.com.tw/rwd/zh/", "https://www.tpex.org.tw/www/zh-tw/"
LEVELS = ((8, "a"), (3, "b"), (-3, "c"))  # 贏大盤幾 % 以上算最強、偏強、普通，其餘最弱
# 首頁「這幾天的漲跌」用的代表股，每檔算一票
SECTORS = {"半導體": "2330 2303 2454 3711", "記憶體": "2408 2344 8299 2337", "ABF 載板／PCB": "3037 8046 3189 2368 2383",
           "AI 伺服器／散熱／電源／光通訊": "2317 2382 3231 6669 3017 3324 2308 2301 3081 4979"}
FAR, DROP = 20, -15  # 比 60 日均線高幾 % 算漲多；從 20 日高點回落幾 % 算回檔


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


def insti(db):
    """補上最近 5 個交易日外資、投信的買賣超（股數）：{日期: {代號: [外資, 投信]}}"""
    box, new = db.setdefault("inst", {}), False
    for s in sorted(db["days"])[-5:]:
        if s in box:
            continue
        a = get(f"{T}fund/T86?date={s.replace('-', '')}&selectType=ALLBUT0999&response=json")
        rows = {x["證券代號"].strip(): [num(x["外陸資買賣超股數(不含外資自營商)"]), num(x["投信買賣超股數"])]
                for x in table(a, "證券代號", "投信買賣超股數")} if a.get("date") == s.replace("-", "") else {}
        b = get(f"{P}insti/dailyTrade?type=Daily&sect=EW&date={s.replace('-', '%2F')}&response=json")
        t = (b.get("tables") or [{}])[0]
        ok = b.get("date") == s.replace("-", "") and len(t.get("fields") or []) == 24  # 欄名重複，照位置取：4 外資、13 投信
        otc = {x[0].strip(): [num(x[4]), num(x[13])] for x in t.get("data") or []} if ok else {}
        if len(rows) > 500 and len(otc) > 300:
            box[s], new = {c: v for c, v in {**rows, **otc}.items() if re.fullmatch(r"[1-9]\d{3}", c)}, True
        time.sleep(3)
    for s in sorted(box)[:-8]:
        del box[s]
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


def compute(db, groups, date=None):
    days = [s for s in sorted(db["days"]) if not date or s <= date]
    if len(days) < NEED:
        raise SystemExit(f"股價只有 {len(days)} 天，還不夠算")
    lv, rt = series(db, days)
    now = db["days"][days[-1]]
    ok = lambda c: c in now and len(lv[c]) >= 6 and max(map(abs, rt[c][-5:])) <= .11  # 減資、分割那幾天不算
    r5 = lambda c: (lv[c][-1] / lv[c][-6] - 1) * 100
    mean = lambda x: sum(x) / len(x)
    pool = [c for c in now if ok(c) and now[c][0] >= 10 and
            sum((db["days"][s].get(c) or [0, 0])[1] or 0 for s in days[-20:]) / 20 >= 1e8]
    base = median([r5(c) for c in pool])
    five = [db.get("inst", {}).get(s) for s in days[-5:]]
    out = {}
    for name, codes, stars in groups:
        have = [c for c in codes if ok(c)]
        if not have:
            print("::warning::", name, "沒有可以算的代表股")
            continue
        r = median([r5(c) for c in have]); ex = r - base
        st = [c for c in stars if c in have] or have
        ma = lambda c, n: (lv[c][-1] / mean(lv[c][-n:]) - 1) * 100
        d20, d60 = mean([ma(c, 20) for c in st]), mean([ma(c, 60) for c in st])
        dd = mean([(lv[c][-1] / max(lv[c][-20:]) - 1) * 100 for c in st])
        stage = "回檔中" if d20 < 0 or dd <= DROP else "漲多" if d60 > FAR else "剛起漲"
        out[name] = dict(tier=next((k for v, k in LEVELS if (ex >= v if v > 0 else ex > v)), "d"), ex=round(ex, 1), r5=round(r, 1), stage=stage,
                         d20=round(d20, 1), d60=round(d60, 1), drop=round(dd, 1), win=sum(r5(c) > base for c in have),
                         inst={c: [round(sum((f.get(c) or [0, 0])[k] or 0 for f in five) / 1000) for k in (0, 1)] for c in st} if all(five) else {}, stocks={c: [now[c][0], round(r5(c), 1)] for c in have})
    return dict(date=days[-1], since=days[-5], base=round(base, 1), pool=len(pool), groups=out)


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
    print("強弱算到", res["date"], "大盤", res["base"], {k: (v["tier"], v["ex"], v["stage"]) for k, v in res["groups"].items()})


if __name__ == "__main__":
    db = json.loads(gzip.decompress(STORE.read_bytes())) if STORE.exists() else {"days": {}, "off": [], "ex": {}}
    new = False
    if "--offline" not in sys.argv:
        new = update(db)
        for label, fn in (("加權指數", taiex), ("法人買賣超", insti)):
            try:
                new = fn(db) or new
            except Exception as e:
                print(f"::warning::{label}沒抓到，下次再補：{e!r}")
    if new:
        STORE.parent.mkdir(exist_ok=True)
        STORE.write_bytes(gzip.compress(json.dumps(db, separators=(",", ":")).encode()))
        (ROOT / ".cache/new").touch()
    save(compute(db, group_codes(), next((a for a in sys.argv[1:] if a[0] != "-"), None)))
    (ROOT / "data/daily.json").write_text(json.dumps(daily(db), ensure_ascii=False, indent=1) + "\n", "utf-8")
