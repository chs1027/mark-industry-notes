"""抓證交所、櫃買中心歷史融資餘額（張），給回測用。每 5 個交易日取一天。只在測試分支跑，不影響網站。"""
import base64, gzip, json, re, sys, threading, time, urllib.request
T = "https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={}&selectType=STOCK&response=json"
P = "https://www.tpex.org.tw/www/zh-tw/margin/balance?date={}&response=json"
days = open("grid.txt").read().split(); box = {"T": {}, "P": {}}; bad = []
if len(sys.argv) > 1: days = days[-int(sys.argv[1]):]
num = lambda s: int(str(s).replace(",", "").strip() or 0)
def get(u):
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (mark-industry-notes; study project)"}), timeout=60) as r: return json.loads(r.read())
        except Exception as e: err = e; time.sleep(15 * (k + 1))
    raise err
def one(m, d):
    j = get(T.format(d.replace("-", "")) if m == "T" else P.format(d.replace("-", "%2F")))
    if str(j.get("date")).replace("/", "") != d.replace("-", ""): raise ValueError(f"日期不對 {j.get('date')} {j.get('stat')}")
    t = [x for x in j["tables"] if "代號" in (x.get("fields") or [])][0]; f = [re.sub(r"\s|<[^>]+>", "", x) for x in t["fields"]]
    k = f.index("今日餘額") if m == "T" else f.index("資餘額")   # 今日餘額有兩個，第一個是融資
    if d == days[-1]: print(m, f, k, t["data"][0], flush=True)
    return {r[0].strip(): num(r[k]) for r in t["data"] if re.fullmatch(r"[1-9]\d{3}", r[0].strip())}
def run(m):
    for i, d in enumerate(reversed(days)):
        try: box[m][d] = one(m, d)
        except Exception as e: bad.append(f"{m} {d} {e!r}"[:150]); print("BAD", bad[-1], flush=True)
        if i % 25 == 0: print(m, i, d, len(box[m].get(d, {})), flush=True)
        if i >= 4 and not box[m]: return print(m, "連續失敗，停", flush=True)
        time.sleep(3)
th = [threading.Thread(target=run, args=(m,)) for m in "TP"]; [t.start() for t in th]; [t.join() for t in th]
if len(sys.argv) == 1:
    s = base64.b64encode(gzip.compress(json.dumps(box, separators=(",", ":")).encode(), 9)).decode()
    print("LEN", len(s), "BAD", len(bad), {m: len(v) for m, v in box.items()})
    for i in range(0, len(s), 8000): print(f"@@{i // 8000:05d}:{s[i:i + 8000]}")
