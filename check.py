"""用官方資料核對產業頁寫的數字：公司名稱、代號、月營收、月增率、年增率、累計、連續創新高。
結果存到 data/check.json，並印出不一致的地方。看起來是累計營收、但沒辦法核對的句子也會列出來。"""
import json, pathlib, re
import build

ROOT = pathlib.Path(__file__).parent
COS = json.loads((ROOT / "data/revenue.json").read_text("utf-8"))["cos"]
ALIAS = {"京元電": "2449", "旺矽": None}
clean = lambda s: re.sub(r"\*|＊|-KY創?|投控|投資控股|\s", "", s)

CN = {w: i for i, w in enumerate("一 二 三 四 五 六 七 八 九 十 十一 十二".split(), 1)}
TO = "(?:到|至|~|～|-|–|—)"
# 認得的累計寫法：前 N 月、1 到 N 月、全年，後面接金額，可以再接年增或年減
CUM = re.compile(r"(?:(?<!\d)(20\d\d|1\d\d) ?年? ?)?(?:前 ?(\d{1,2}|十[一二]?|[一二三四五六七八九]) ?個?月|(?<!\d)1 ?月? ?" + TO + r" ?(\d{1,2}) ?月|(全年))"
                 r"(?:合併|累計|營收)* ?([\d,.]*\d) ?(億|兆)元(?:，(?:累計)?年(增|減) ?([\d.]+)%)?")
# 看起來像累計的字，不一定認得出金額
LOOK = re.compile(r"累計|全年|[上下]半年|前 ?[\d一二三四五六七八九十兩]+ ?個?[月季]|(?<![\d/])\d{1,2} ?月? ?" + TO + r" ?\d{1,2} ?月")
GUESS = re.compile("預估|預期|預測|預計|估計|目標|上看|可望|有望|法人估")
OTHER = re.compile("獲利|淨利|盈餘|資本支出|出口|訂單")


def cumulative(part, t, who, m, months):
    """核對一句話裡的累計營收。回傳 (要比的數字, 沒辦法核對的原因, 拿掉累計之後的句子)。"""
    todo, unsure = [], []
    hits = list(CUM.finditer(part))
    for i, c in enumerate(hits):
        said = c[0].strip("， ")
        n = 12 if c[4] else CN.get(c[2]) or int(c[2] or c[3])
        before = part[:c.start()]
        year = c[1] or (re.findall(r"(?<!\d)(20\d\d|1\d\d) ?年", before) or [None])[-1]
        y = int(year) + (1911 if year and len(year) == 3 else 0) if year else max((int(q[:4]) for q in months if int(q[5:]) == n), default=None)
        why = ("認不出是哪家公司" if not who else "這是預估，不是公布的數字" if GUESS.search(part) else "不確定是不是營收" if "營收" not in t or OTHER.search(before)
               else "寫的是去年或前年，看不出是哪一年" if not year and re.search("去年|前年", before) else "月份不對" if not 1 <= n <= 12 else "官方資料沒有這個月份" if not y else "")
        if why:
            unsure.append((said, why)); continue
        now, ago = ([f"{v}-{q:02d}" for q in range(1, n + 1)] for v in (y, y - 1))
        lack = [q for q in now if q not in m]
        if lack:
            unsure.append((said, "官方資料少了 " + "、".join(lack))); continue
        s1 = sum(m[q][0] for q in now)
        name = "全年" if c[4] else f"前 {n} 月"
        todo.append((c[5], s1 / (1e9 if c[6] == "兆" else 1e5), f"{name}累計（{c[6]}）", 1))
        tail = part[c.end():hits[i + 1].start() if i + 1 < len(hits) else len(part)]
        if c[8]:
            lack = [q for q in ago if q not in m]; s0 = sum(m[q][0] for q in ago if q in m)
            if lack or not s0:
                unsure.append((said, "算不出累計年增率，官方資料少了 " + "、".join(lack or ago)))
            else:
                todo.append((c[8], (s1 / s0 - 1) * 100, "累計年增率", 1 if c[7] == "增" else -1))
        elif re.search(r"\d ?%", tail):
            unsure.append(((said + tail).strip(), "累計金額有核對，後面的百分比沒有"))
    rest = CUM.sub("前0", part)  # 「前0」讓後面的單月核對跳過累計的數字
    if LOOK.search(rest) and ("營收" in part or who and "營收" in t) and re.search(r"\d ?(?:%|[萬億兆])", rest):
        unsure.append((part.strip(), "看起來是累計營收，但認不出寫法"))
    return todo, unsure, LOOK.sub("前0", rest)


def by_name():
    out = {clean(o["name"]): c for c, o in COS.items()}
    out |= {k: v for k, v in ALIAS.items() if v}
    return out


def run():
    names, good, bad, unsure = by_name(), [], [], []
    months = {q for o in COS.values() for q in o["m"]}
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
                    m = COS[names[who[1]]]["m"] if who else {}; ks = sorted(m); last = None
                    todo, no, rest = cumulative(part, t, who, m, months)
                    unsure += [(page, (who[1] + " " if who and who[1] not in a else "") + a, b) for a, b in no]
                    if not who:
                        continue
                    def near(say, real, step, what):
                        ok = real is not None and abs(say - real) <= step * 1.01
                        (good if ok else bad).append((page, f"{who[1]} {what} {say:g}", f"官方 {real:.2f}" if real is not None else "官方沒有資料"))
                    unit = lambda s: 10 ** -len(s.split(".")[1]) if "." in s else 1
                    x = re.search(r"(?<!前 )(?:(\d{1,2}) 月營收 ?|^(?:[^\d]+) )([\d,.]+) ?(億|兆)元", rest)
                    if x and ("營收" in part or "營收" in t) and "季" not in rest[:x.end()] and "前" not in rest[:x.start() + 1]:
                        mo = x[1] or (re.search(r"(\d{1,2}) 月營收", t) or [0, 0])[1]
                        ym = next((y for y in reversed(ks) if int(y[5:]) == int(mo or 0)), None)
                        if ym:
                            f = 1e9 if x[3] == "兆" else 1e5
                            near(float(x[2].replace(",", "")), m[ym][0] / f, unit(x[2]), f"{mo} 月營收（{x[3]}）")
                            last = ym
                            pv = ks[ks.index(ym) - 1] if ks.index(ym) else None
                            for sign, v in re.findall(r"月(增|減) ?([\d.]+)%", rest):
                                near(float(v) * (1 if sign == "增" else -1), (m[ym][0] / m[pv][0] - 1) * 100, unit(v), "月增率")
                            for sign, v in re.findall(r"年(增|減) ?([\d.]+)%", rest):
                                near(float(v) * (1 if sign == "增" else -1), m[ym][1], unit(v), "年增率")
                    for say, real, what, sign in todo:
                        near(float(say.replace(",", "")) * sign, real, unit(say), what)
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
    return good, bad, list(dict.fromkeys(unsure))


if __name__ == "__main__":
    good, bad, unsure = run()
    (ROOT / "data/check.json").write_text(json.dumps({"ok": len(good), "bad": bad, "unsure": unsure}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("相符", len(good), "項，不符", len(bad), "項，沒辦法核對", len(unsure), "項")
    for b in bad:
        print("::warning::" + "｜".join(b))
    for u in unsure:  # 只提醒，不會讓網站停止更新
        print("::notice::沒辦法核對｜" + "｜".join(u))
