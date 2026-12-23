# -*- coding: utf-8 -*-
# 融資提醒：標出「資增價跌」和「融資過熱」
# 安裝：pip install requests pandas
# 執行：python margin_flag.py 2026-12-21 2891 2049 2359 3596
import sys, time, datetime
import pandas as pd

URL = "https://api.finmindtrade.com/api/v4/data"   # FinMind 公開資料
HOT, WARM, MIN_BALANCE = 30, 15, 500   # 過熱門檻%、資增價跌門檻%、最少融資張數


def finmind(dataset, code, start, end):
    """抓一檔股票的一段資料；失敗就報錯，不自己補數字。"""
    import requests
    r = requests.get(URL, timeout=30, params={
        "dataset": dataset, "data_id": code, "start_date": start, "end_date": end})
    r.raise_for_status()
    js = r.json()
    if js.get("status") != 200 or not js.get("data"):
        raise RuntimeError(f"沒有資料：{js.get('msg')}")
    return pd.DataFrame(js["data"])


def load(code, end):
    """合併融資餘額和收盤價。往前抓 90 天，才夠算 20 個交易日。"""
    start = (datetime.date.fromisoformat(end) - datetime.timedelta(days=90)).isoformat()
    m = finmind("TaiwanStockMarginPurchaseShortSale", code, start, end)
    time.sleep(2)   # 抓太快可能被擋
    p = finmind("TaiwanStockPrice", code, start, end)
    time.sleep(2)
    m = m.rename(columns={"MarginPurchaseTodayBalance": "margin_bal"})[["date", "margin_bal"]]
    return m.merge(p[["date", "close"]], on="date").sort_values("date").reset_index(drop=True)


def margin_flag(df):
    """算最新一天的 m20、p20 和標記。df 要有 date, margin_bal, close。"""
    if len(df) < 21:
        return None                       # 資料不夠就不顯示
    now, old = df.iloc[-1], df.iloc[-21]  # 今天、20 個交易日前
    if old["margin_bal"] < MIN_BALANCE:
        return None                       # 融資太少，百分比會亂跳
    m20 = (now["margin_bal"] / old["margin_bal"] - 1) * 100
    p20 = (now["close"] / old["close"] - 1) * 100
    flag = ""
    if m20 >= WARM and p20 < 0:
        flag = "資增價跌"
    elif m20 >= HOT and p20 > 0:
        flag = "融資過熱"
    return {"date": now["date"], "m20": round(float(m20), 2), "p20": round(float(p20), 2), "flag": flag}


if __name__ == "__main__":
    end, codes = sys.argv[1], sys.argv[2:]
    for code in codes:
        try:
            print(code, margin_flag(load(code, end)))
        except Exception as e:            # 一檔失敗就跳過，不影響其他檔
            print(code, "抓不到資料，不顯示：", e)
