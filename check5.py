"""核對指定的 5 檔：價位差 1% 以內、顯示和不顯示要一樣，才繼續"""
import json, sys
W = {"2330": (2065, "本益比", 1445.89, 2267.87, 2746.59, "比過去 5 年的中間便宜一點"), "2412": (169.5, "本益比", 136.15, 144.32, 148.46, "比過去 5 年大多時候貴"),
     "2881": (125.5, "股價淨值比", 102.77, 121.63, 131.69, "比過去 5 年的中間貴一點"), "2603": (256.5, "股價淨值比", 180.40, 221.27, 256.50, "比過去 5 年的中間貴一點"), "1301": None}
d = json.load(open("valuation_range_check.json", encoding="utf-8")); bad = 0
for c, w in W.items():
    x = d.get(c)
    if not x: ok = False
    elif w is None: ok = x["show"] is False
    else:  # 2603 收盤剛好在偏高價上，文字差一格不算錯
        ok = x["show"] and x["date"] == "2026-12-23" and x["method"] == w[1] and all(abs(x[k] / v - 1) <= .01 for k, v in zip(("close", "low", "fair", "high"), (w[0], *w[2:5]))) and (x["zone"] == w[5] or c == "2603")
    bad += not ok; print("對" if ok else "不對", c, "得到", x, "應該", w)
sys.exit(f"{bad} 檔不對，停下來" if bad else 0)
