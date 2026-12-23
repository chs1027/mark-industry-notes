# 估值區間：現在的股價，比這家公司自己過去 5 年貴還是便宜
# 執行：python valuation_range.py 2330 2412 2881 2603 1301
# 核對用（只看到某一天為止）：最後加上 --until 2026-12-23
# 結果存在 valuation_range.json。只用 Python 內建功能，不用安裝套件。
import datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request

OUT = "valuation_range.json"
RULE = {"drop": 0.5, "jump": 4.0, "pb_spread": 3.0, "bps_drop": 0.4, "bps_jump": 1.5}
# 減資、分割要人工查過才填：股票代號 -> [(日期, 1 股變成幾股)]
SHARE = {"2603": [("2022-09-19", 0.40)]}          # 長榮現金減資六成

def finmind(dataset, code, start):
    q = urllib.parse.urlencode({"dataset": dataset, "data_id": code, "start_date": start})
    with urllib.request.urlopen("https://api.finmindtrade.com/api/v4/data?" + q, timeout=60) as r:
        js = json.load(r)
    if js.get("status") != 200:
        raise RuntimeError(js.get("msg"))
    time.sleep(1)
    return js["data"]

def pct(values, q):                               # 百分位（線性內插，和 pandas 相同）
    s = sorted(values)
    k = (len(s) - 1) * q
    i = int(k)
    return s[i] + (s[min(i + 1, len(s) - 1)] - s[i]) * (k - i)

def next_report(month):                           # 股數變動後，下一次財報公布的月份
    y, m = int(month[:4]), int(month[5:7])
    return next((f"{y}-{r:02d}" for r in (3, 5, 8, 11) if r > m), f"{y + 1}-03")

def drop(s):                                      # 從之前高點最多掉多少
    return max(1 - x / max(s[:i + 1]) for i, x in enumerate(s))

def jump(s):                                      # 從之前低點最多變幾倍
    return max(x / min(s[:i + 1]) for i, x in enumerate(s))

def strange(price, known):                        # 單日漲跌超過 12%，又不是除權息或已知減資
    p = [r for r in price if r["close"] > 0]
    for a, b in zip(p, p[1:]):
        if abs(b["close"] / a["close"] - 1) > 0.12 and b["date"] not in known:
            return b["date"]
    return None

def monthly(price, ratio):                        # 每月最後一個有本益比資料的交易日
    pr = {r["date"]: r for r in ratio}
    out = {}
    for r in sorted(price, key=lambda x: x["date"]):
        if r["close"] > 0 and r["date"] in pr:
            out[r["date"][:7]] = (r["date"], r["close"], pr[r["date"]]["PER"], pr[r["date"]]["PBR"])
    return [out[k] for k in sorted(out)]

def calc(rows, events):
    """rows = [(日期, 收盤, 本益比, 淨值比)]，由舊到新，每月一筆。"""
    g, shares = [], 1.0
    for d, close, per, pbr in rows:
        m = d[:7]
        shares, gap = 1.0, 1.0
        for day, n in events:
            if m >= day[:7]:
                shares *= n
                if m < next_report(day[:7]):
                    gap *= n                      # 證交所還沒換成新股數，先自己換算
        eps = close / per / gap if per > 0 else None
        bps = close / pbr / gap if pbr > 0 else None
        g.append({"close": close, "eps": eps, "bps": bps, "sh": shares,
                  "pe": close / eps if eps else None, "pb": close / bps if bps else None})
    now = g[-1]
    res = {"date": rows[-1][0], "close": now["close"], "show": False}
    def no(why):
        return {**res, "reason": why}
    if len(g) < 36:
        return no("資料不到 36 個月")
    near = g[-36:]
    eps = [x["eps"] and x["eps"] * x["sh"] / now["sh"] for x in near]
    bps = [x["bps"] and x["bps"] * x["sh"] / now["sh"] for x in near]
    if not now["bps"]:
        return no("沒有股價淨值比")
    if bps[-13] and bps[-1] / bps[-13] >= RULE["bps_jump"]:
        return no(f"每股淨值一年變成 {bps[-1] / bps[-13]:.2f} 倍")
    if None in eps:
        why = "近 3 年曾經虧損"
    elif drop(eps) >= RULE["drop"]:
        why = f"近 3 年 EPS 曾從高點掉 {drop(eps):.0%}"
    elif jump(eps) >= RULE["jump"]:
        why = f"近 3 年 EPS 曾從低點變成 {jump(eps):.1f} 倍"
    else:
        why = ""
    key, base, name = ("pb", "bps", "股價淨值比") if why else ("pe", "eps", "本益比")
    past = [x[key] for x in g[-60:] if x[key]]
    if why:
        if len(past) < 36:
            return no(why + "；可用的淨值比不到 36 個月")
        if pct(past, 0.9) / pct(past, 0.1) > RULE["pb_spread"]:
            return no(why + "；股價淨值比高低也差太多")
        if drop([x for x in bps if x]) >= RULE["bps_drop"]:
            return no(why + "；每股淨值也掉太多")
    low, fair, high = (pct(past, q) * now[base] for q in (0.2, 0.5, 0.8))
    c = now["close"]
    zone = ("比過去 5 年大多時候便宜" if c < low else "比過去 5 年的中間便宜一點" if c < fair
            else "比過去 5 年的中間貴一點" if c <= high else "比過去 5 年大多時候貴")
    return {**res, "show": True, "method": name, "reason": why or "近 3 年都有賺錢，也沒有大起大落",
            "low": round(low, 2), "fair": round(fair, 2), "high": round(high, 2), "zone": zone,
            "times": [round(pct(past, q), 2) for q in (0.2, 0.5, 0.8)], "per_share": round(now[base], 2)}

def one(code, start, until):
    price = [r for r in finmind("TaiwanStockPrice", code, start) if r["date"] <= until]
    ratio = [r for r in finmind("TaiwanStockPER", code, start) if r["date"] <= until]
    if not price or not ratio:
        raise RuntimeError("FinMind 沒有這檔的資料")
    known, events = {d for d, _ in SHARE.get(code, [])}, list(SHARE.get(code, []))
    for r in finmind("TaiwanStockDividend", code, start):
        known.add(r["CashExDividendTradingDate"])
        day = r["StockExDividendTradingDate"]
        n = float(r["StockEarningsDistribution"]) + float(r["StockStatutorySurplus"])
        known.add(day)
        if day and n > 0 and day <= price[-1]["date"]:
            events.append((day, 1 + n / 10))      # 每 1 元股票股利 = 多 10% 股數
    rows = monthly(price, ratio)
    bad = strange(price, known)
    if bad:
        return {"date": rows[-1][0], "close": rows[-1][1], "show": False,
                "reason": f"{bad} 股價突然大變，可能是減資、分割或剛上市，要先人工確認"}
    return calc(rows, events)

def main(codes, until=None):
    out = "valuation_range_check.json" if until else OUT      # 核對的結果另外存
    old = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {}
    today = datetime.date.fromisoformat(until) if until else datetime.date.today()
    # 從 5 年前的同一個月底開始抓；多抓 1 個月，程式只用最近 60 個月
    start = f"{today.year - 5}-{today.month:02d}-01"
    failed = []
    for code in codes:
        if old.get(code, {}).get("checked") == str(today):
            continue                              # 當天算過就跳過，中斷後可以接著跑
        try:
            old[code] = {**one(code, start, str(today)), "checked": str(today)}
        except Exception as e:                    # 失敗就保留舊資料，不補數字
            failed.append((code, repr(e)))
            if isinstance(e, urllib.error.HTTPError) and e.code in (402, 429):
                print("超過 FinMind 每小時次數，一小時後用同一個指令接著跑")
                break
        with open(out, "w", encoding="utf-8") as f:
            json.dump(old, f, ensure_ascii=False, indent=1)
    for code in codes:
        print(code, old.get(code, "沒有資料"))
    done = [old[c] for c in codes if c in old]
    print(f"可以顯示 {sum(x['show'] for x in done)} 家，不顯示 {sum(not x['show'] for x in done)} 家，抓不到 {len(failed)} 家", failed)

if __name__ == "__main__":
    args = sys.argv[1:]
    day = args.pop(args.index("--until") + 1) if "--until" in args else None
    main([a for a in args if a != "--until"], day)
