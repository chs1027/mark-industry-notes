"""測試 GitHub 抓不抓得到官方歷史資料。每次請求間隔 4 秒，避免造成對方負擔。"""
import json, time, urllib.request, pathlib
UA = {"User-Agent": "Mozilla/5.0 (mark-industry-notes; study project)", "Accept": "application/json"}
T, P = "https://www.twse.com.tw/rwd/zh/", "https://www.tpex.org.tw/www/zh-tw/"
urls = {}
for d in ("20250618", "20240103"):
    q = f"{d[:4]}%2F{d[4:6]}%2F{d[6:]}"
    urls[f"otc_EW_{d}"] = f"{P}afterTrading/otc?date={q}&type=EW&response=json"
    urls[f"otc_AL_{d}"] = f"{P}afterTrading/otc?date={q}&type=AL&response=json"
    urls[f"twse_price_{d}"] = f"{T}afterTrading/MI_INDEX?date={d}&type=ALLBUT0999&response=json"
    urls[f"twse_inst_{d}"] = f"{T}fund/T86?date={d}&selectType=ALLBUT0999&response=json"
    urls[f"tpex_inst_{d}"] = f"{P}insti/dailyTrade?type=Daily&sect=EW&date={q}&response=json"
urls["otc_stock_3081_202401"] = f"{P}afterTrading/tradingStock?code=3081&date=2024%2F01%2F01&response=json"
urls["taiex_202401"] = f"{T}TAIEX/MI_5MINS_HIST?date=20240101&response=json"
urls["tpex_index_202401"] = f"{P}indexInfo/inx?date=2024%2F01%2F01&response=json"


def shape(j):
    if isinstance(j, list):
        return {"rows": len(j), "sample": j[0] if j else None}
    out = {k: j.get(k) for k in ("stat", "date", "title") if k in j}
    tb = j.get("tables") or [j]
    out["tables"] = [{"title": t.get("title"), "date": t.get("date"), "fields": t.get("fields"), "rows": len(t.get("data") or []),
                      "sample": (t.get("data") or [None])[0]} for t in tb if t and t.get("data")]
    return out


res = {}
for k, u in urls.items():
    t0 = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120) as r:
            b = r.read(); res[k] = {"http": r.status, "bytes": len(b)}
            try: res[k] |= shape(json.loads(b))
            except ValueError: res[k]["not_json"] = b[:200].decode("utf-8", "replace")
    except Exception as e:
        res[k] = {"error": repr(e)[:200]}
    res[k]["sec"] = round(time.time() - t0, 1)
    print(k, json.dumps(res[k], ensure_ascii=False)[:300], flush=True)
    time.sleep(4)
pathlib.Path("backtest/probe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
