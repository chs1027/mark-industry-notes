"""用官方資料核對產業頁寫的數字：公司名稱、代號、月營收、月增率、年增率、累計、連續創新高。
結果存到 data/check.json，並印出不一致的地方。"""
import json, pathlib, re
import build

ROOT = pathlib.Path(__file__).parent
COS = json.loads((ROOT / "data/revenue.json").read_text("utf-8"))["cos"]
ALIAS = {"京元電": "2449", "旺矽": None}
clean = lambda s: re.sub(r"\*|＊|-KY創?|投控|投資控股|\s", "", s)


def by_name():
    out = {clean(o["name"]): c for c, o in COS.items()}
    out |= {k: v for k, v in ALIAS.items() if v}
    return out


def run():
    names, good, bad = by_name(), [], []
    pat = re.compile("(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")(?:投控|-KY創?)?")
    for k, (page, _, _) in build.INDUSTRY.items():
        for title, els in build.load(k)[1]:
            if "資料來源" in title:
                continue
            for e in els:
                t = build.text(e).lstrip("・")
                for n, c in re.findall(r"([^、：；，（ ]+)（(\d{4})）", t):  # 名稱和代號
                    real = COS.get(c, {}).get("name")
                    if real:
                        (good if clean(n) in (clean(real), clean(real).rstrip("*")) or clean(real) in clean(n) else bad).append((page, f"{n}（{c}）", f"官方名稱 {real}"))
                for part in t.split("；"):
                    who = pat.search(part) or pat.search(t)
                    if not who:
                        continue
                    m = COS[names[who[1]]]["m"]; ks = sorted(m); last = None
                    def near(say, real, step, what):
                        ok = real is not None and abs(say - real) <= step * 1.01
                        (good if ok else bad).append((page, f"{who[1]} {what} {say:g}", f"官方 {real:.2f}" if real is not None else "官方沒有資料"))
                    unit = lambda s: 10 ** -len(s.split(".")[1]) if "." in s else 1
                    x = re.search(r"(?<!前 )(?:(\d{1,2}) 月營收 ?|^(?:[^\d]+) )([\d,.]+) ?(億|兆)元", part)
                    if x and ("營收" in part or "營收" in t) and "季" not in part[:x.end()] and "前" not in part[:x.start() + 1]:
                        mo = x[1] or (re.search(r"(\d{1,2}) 月營收", t) or [0, 0])[1]
                        ym = next((y for y in reversed(ks) if int(y[5:]) == int(mo or 0)), None)
                        if ym:
                            f = 1e9 if x[3] == "兆" else 1e5
                            near(float(x[2].replace(",", "")), m[ym][0] / f, unit(x[2]), f"{mo} 月營收（{x[3]}）")
                            last = ym
                            pv = ks[ks.index(ym) - 1] if ks.index(ym) else None
                            for sign, v in re.findall(r"月(增|減) ?([\d.]+)%", part):
                                near(float(v) * (1 if sign == "增" else -1), (m[ym][0] / m[pv][0] - 1) * 100, unit(v), "月增率")
                            for sign, v in re.findall(r"年(增|減) ?([\d.]+)%", part):
                                near(float(v) * (1 if sign == "增" else -1), m[ym][1], unit(v), "年增率")
                    y = re.search(r"前 11 月(?:累計|營收)? ?([\d,.]+) ?(億|兆)元(?:，年增 ?([\d.]+)%)?", part)
                    if y:
                        s1 = sum(m[f"2026-{i:02d}"][0] for i in range(1, 12)); s0 = sum(m[f"2025-{i:02d}"][0] for i in range(1, 12) if f"2025-{i:02d}" in m)
                        near(float(y[1].replace(",", "")), s1 / (1e9 if y[2] == "兆" else 1e5), unit(y[1]), f"前 11 月累計（{y[2]}）")
                        if y[3]:
                            near(float(y[3]), (s1 / s0 - 1) * 100, unit(y[3]), "累計年增率")
                    z = re.search(r"連續? ?(\d+) 個月(創新高|破兆)", part)
                    if z and ks:
                        v = [m[q][0] for q in ks]; run_ = 0
                        for i in range(len(v) - 1, 0, -1):
                            if (v[i] > max(v[:i])) if z[2] == "創新高" else v[i] >= 1e9:
                                run_ += 1
                            else:
                                break
                        # 只看得到近 26 個月，更早的高點可能更高，所以比寫的多不算錯
                        (good if run_ >= int(z[1]) else bad).append((page, f"{who[1]} 連續 {z[1]} 個月{z[2]}", f"近 26 個月算出 {run_} 個月"))
                    elif re.search(r"創(?:單月|歷史)?新高", part) and last:
                        (good if m[last][0] >= max(v[0] for v in m.values()) else bad).append((page, f"{who[1]} {last} 創新高", "近 26 個月比對"))
    return good, bad


if __name__ == "__main__":
    good, bad = run()
    (ROOT / "data/check.json").write_text(json.dumps({"ok": len(good), "bad": bad}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("相符", len(good), "項，不符", len(bad), "項")
    for b in bad:
        print("::warning::" + "｜".join(b))
