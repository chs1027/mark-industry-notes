"""上櫃股票的歷史融資餘額，從 FinMind 抓，一檔一次，慢慢抓（免費額度一小時 300 次）。只留 grid.txt 那些日子。"""
import base64, gzip, json, time, urllib.request
grid = set(open("grid.txt").read().split()); codes = open("otc.txt").read().split(); fail = 0
U = "https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockMarginPurchaseShortSale&data_id={}&start_date=2020-10-01&end_date=2025-12-16"
for i, c in enumerate(codes):
    try:
        with urllib.request.urlopen(U.format(c), timeout=60) as r: j = json.loads(r.read())
        v = {x["date"]: x["MarginPurchaseTodayBalance"] for x in j["data"] if x["date"] in grid}; fail = 0
        print("@P", c, base64.b64encode(gzip.compress(json.dumps(v, separators=(",", ":")).encode(), 9)).decode(), flush=True)
    except Exception as e:
        fail += 1; print("BAD", c, repr(e)[:150], flush=True); time.sleep(600 if "402" in repr(e) else 20)
        if fail >= 5: raise SystemExit("連續失敗，停")
    time.sleep(13)
