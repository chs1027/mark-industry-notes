"""融資提醒：融資餘額從 FinMind 抓，股價用 prices.py 已經扣掉除權息的官方收盤價，判斷交給 margin_flag.py。
一天只抓一次。抓不到的股票就不顯示，不補數字。這裡的結果只當提醒，不影響產業熱度。"""
import datetime, gzip, json, sys, time
import pandas as pd
import prices
from margin_flag import finmind, margin_flag

OUT = prices.ROOT / "data/margin.json"
NAME = "TaiwanStockMarginPurchaseShortSale"


def codes():
    known = json.loads((prices.ROOT / "data/revenue.json").read_text("utf-8"))["cos"]
    return sorted(set(known) | {c for _, cs, _ in prices.group_codes() for c in cs} | weekly())


def weekly():
    """產業熱度頁「每週觀察」裡，由程式挑的代表股"""
    from build import HEAT, WEEKLY
    return {x[0] for v in WEEKLY.values() for w in v for x in HEAT.get("細節", {}).get(w, {}).get("stocks", [])}


def balance(code, end):
    start = (datetime.date.fromisoformat(end) - datetime.timedelta(days=60)).isoformat()
    m = finmind(NAME, code, start, end)
    return dict(zip(m["date"], m["MarginPurchaseTodayBalance"]))


def flag(bal, days, lv, rt):
    """連續 2 個交易日都符合同一種標記才算，免得今天亮明天滅。數字用最新一天的。
    bal 是 {日期: 融資張數}；lv、rt 是還原後的股價和每天漲跌，最後一筆對到 days 的最後一天"""
    n = len(lv); close = dict(zip(days[-n:], lv)); jump = dict(zip(days[-n:], rt[-n:]))
    d = [x for x in sorted(bal) if x in close]
    if len(d) < 22 or any(abs(jump[x]) > .11 for x in d[-21:]):  # 天數不夠，或有減資、分割，就不顯示
        return None
    df = pd.DataFrame({"date": d, "margin_bal": [float(bal[x]) for x in d], "close": [close[x] for x in d]})
    now, before = margin_flag(df), margin_flag(df.iloc[:-1])
    return now if now and before and now["flag"] == before["flag"] else None


def main():
    db = json.loads(gzip.decompress(prices.STORE.read_bytes()))
    days = sorted(db["days"]); lv, rt = prices.series(db, days)
    old = json.loads(OUT.read_text("utf-8"))["date"] if OUT.exists() else ""
    new = max(balance("2330", days[-1]))  # 先問一檔，沒有新的一天就不用抓
    if new <= old:
        return print("融資已經是最新的", old)
    out, bad = {}, []
    for c in codes():
        try:
            time.sleep(1.5)
            r = flag(balance(c, new), days, lv[c], rt[c])
            if r and r["date"] == new and r["flag"]:
                out[c] = r
        except Exception as e:  # 一檔失敗就跳過，不影響其他檔
            bad.append(f"{c} {str(e)[:60]}")
    if len(bad) > 20:
        sys.exit(f"融資有 {len(bad)} 檔沒抓到，這次不更新：{bad[:3]}")
    OUT.write_text(json.dumps({"date": new, "v": out}, ensure_ascii=False) + "\n", "utf-8")
    print("融資到", new, "除權息紀錄", len(db["ex"]), "筆，有標記", {c: x["flag"] for c, x in out.items()}, "沒抓到", bad)


if __name__ == "__main__":
    main()
