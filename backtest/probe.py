import json, time, urllib.request, pathlib, re
UA = {"User-Agent": "Mozilla/5.0 (mark-industry-notes; study project)"}
P = "https://www.tpex.org.tw/www/zh-tw/"
urls = {"rev_now_sii": "https://openapi.twse.com.tw/v1/opendata/t187ap05_L", "rev_now_otc": "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O",
        "inst_otc_openapi": "https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading",
        "inst_otc_web": P + "insti/dailyTrade?type=Daily&sect=EW&date=2026%2F12%2F22&response=json",
        "inst_sii": "https://www.twse.com.tw/rwd/zh/fund/T86?date=20261222&selectType=ALLBUT0999&response=json"}
for h in ("mopsov.twse.com.tw", "mops.twse.com.tw"):
    for k in ("sii", "otc"):
        urls[f"hist_{h.split('.')[0]}_{k}_114_12"] = f"https://{h}/nas/t21/{k}/t21sc03_114_12_0.html"
res = {}
for k, u in urls.items():
    t0 = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=100) as r:
            b = r.read(); res[k] = {"http": r.status, "bytes": len(b), "type": r.headers.get("Content-Type")}
        try:
            j = json.loads(b); L = j if isinstance(j, list) else (j.get("tables") or [j])
            res[k]["n"] = len(L); res[k]["sample"] = L[0] if isinstance(j, list) else {x: (L[0].get(x) if x != "data" else [r for r in L[0]["data"] if r[0] in ("2330", "3081")][:3]) for x in ("title", "date", "fields", "data") if x in L[0]}
        except ValueError:
            t = b.decode("big5", "replace"); i = t.find("2330" if "sii" in k else "3081"); res[k]["html"] = re.sub(r"\s+", " ", t[max(0, i - 200):i + 700])
    except Exception as e:
        res[k] = {"error": repr(e)[:200]}
    res[k]["sec"] = round(time.time() - t0, 1); time.sleep(3)
pathlib.Path("backtest/probe.json").write_text(json.dumps(res, ensure_ascii=False), "utf-8")
