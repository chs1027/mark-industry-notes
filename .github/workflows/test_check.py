"""python test_check.py 舊資料夾 新資料夾：真實文件逐項比對，再用假資料測跨年。"""
import importlib.util, pathlib, sys
sys.stdout.reconfigure(encoding="utf-8")


def load(folder, tag):
    folder = pathlib.Path(folder).resolve()
    sys.path.insert(0, str(folder))
    for n in ("build", "check"):
        sys.modules.pop(n, None)
    import build
    spec = importlib.util.spec_from_file_location(tag, folder / "check.py"); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
    sys.path.pop(0)
    return c


fail = 0
def ok(name, cond, info=""):
    global fail
    fail += not cond
    print("過 " if cond else "錯 ", name, info)


old, new = load(sys.argv[1], "old_check"), load(sys.argv[2], "new_check")
g0, b0 = old.run(); g1, b1, u1 = new.run()
ok("真實文件：相符的項目逐項一樣", sorted(g0) == sorted(g1), f"{len(g0)} → {len(g1)}")
ok("真實文件：不符的項目一樣", sorted(b0) == sorted(b1), f"{len(b0)} → {len(b1)}")
for a in sorted(set(g0) ^ set(g1)):
    print("   差異", a)
for u in u1:
    print("   提醒", u)


class E:  # 假的文件元素
    name = "p"
    def __init__(self, t): self.t = t
    def get_text(self): return self.t


def make(first, last, skip=()):
    m, y, q = {}, *first
    while (y, q) <= last:
        if (y, q) not in skip:
            m[f"{y}-{q:02d}"] = [(100 + q) * 100000 * (2 if y == 2026 else 3 if y == 2027 else 1), 0.0]  # 仟元，(100+月) 億
        y, q = (y + 1, 1) if q == 12 else (y, q + 1)
    return m


def run(t, m, other=None):
    new.COS = {"2330": {"name": "台積電", "m": m}, "2317": {"name": "鴻海", "m": other or m}}
    for v in m.values():
        pass
    new.build.INDUSTRY = {"x": ("測試頁", "", None)}
    new.build.load = lambda k: ("", [("📊 關鍵數字", [E(t)])])
    return new.run()


tot = lambda n, k=1: sum(100 + i for i in range(1, n + 1)) * k
f = lambda v: f"{v:,}"
A = make((2024, 11), (2026, 12)); B = make((2024, 12), (2027, 1)); C = make((2025, 1), (2027, 2))


def case(name, t, m, good, bad, unsure, other=None):
    g, b, u = run(t, m, other)
    ok(name, (len(g), len(b), len(u)) == (good, bad, unsure), f"相符 {len(g)} 不符 {len(b)} 沒辦法核對 {len(u)}" + ("" if (len(g), len(b), len(u)) == (good, bad, unsure) else f"\n     {g}\n     {b}\n     {u}"))
    return g, b, u


case("前 12 月", f"台積電前 12 月營收 {f(tot(12, 2))} 億元，年增 100%", A, 2, 0, 0)
case("全年，沒寫年份", f"台積電全年營收 {f(tot(12, 2))} 億元，年增 100.0%", A, 2, 0, 0)
case("全年，2027/1 資料進來後還是 2026", f"台積電全年營收 {f(tot(12, 2))} 億元", B, 1, 0, 0)
case("寫 2025 年全年，前一年缺月份", f"台積電 2025 年全年營收 {f(tot(12))} 億元，年增 5%", A, 1, 0, 1)
case("寫 2025 年前 11 月，不拿 2026", f"台積電 2025 年前 11 月營收 {f(tot(11))} 億元", A, 1, 0, 0)
case("年份寫在前面", f"2025 年台積電表現好，前 11 月營收 {f(tot(11))} 億元", A, 1, 0, 0)
case("民國年", f"台積電 115 年前 11 月營收 {f(tot(11, 2))} 億元", A, 1, 0, 0)
case("前 1 月，跨到 2027", f"台積電前 1 月營收 {f(tot(1, 3))} 億元，年增 50%", B, 2, 0, 0)
case("前 2 月，跨到 2027", f"台積電前 2 月營收 {f(tot(2, 3))} 億元，年增 50%", C, 2, 0, 0)
case("前 11 月，2027 還是比 2026", f"台積電前 11 月營收 {f(tot(11, 2))} 億元，年增 100%", B, 2, 0, 0)
for w in ("1 到 11 月", "1 至 11 月", "1–11 月", "1-11 月", "1～11 月", "1 月到 11 月", "前十一月", "前 11 個月", "前11月"):
    case("寫法 " + w, f"台積電{w}營收 {f(tot(11, 2))} 億元，年增 100%", A, 2, 0, 0)
case("兆元、年減", "台積電前 11 月累計營收 0.23 兆元，年減 5%", A, 1, 1, 0)
case("數字寫錯要抓到", f"台積電前 11 月營收 {f(tot(11, 2) + 9)} 億元，年增 90%", A, 0, 2, 0)
D = make((2024, 11), (2026, 12), {(2026, 5)}); F = make((2024, 11), (2026, 12), {(2025, 5)})
case("今年缺一個月，不硬加", f"台積電前 11 月營收 {f(tot(11, 2))} 億元，年增 100%", D, 0, 0, 1)
case("去年缺一個月，只核對金額", f"台積電前 11 月營收 {f(tot(11, 2))} 億元，年增 100%", F, 1, 0, 1)
case("別家已有 2027/1、這家還沒有", "台積電前 1 月營收 303 億元", A, 0, 0, 1, B)
case("單月和累計同一句，年增不混在一起", f"台積電 11 月營收 222 億元，月增 0.9%，前 11 月 {f(tot(11, 2))} 億元，年增 100%", A, 4, 0, 0)
case("單月照舊核對", "台積電 12 月營收 224 億元，月增 0.9%", A, 2, 0, 0)
case("前三季列提醒", "台積電前三季營收 1,890 億元", A, 0, 0, 1)
case("上半年列提醒", "台積電上半年營收 1,242 億元，年增 100%", A, 0, 0, 1)
case("只有年增率列提醒", "台積電前 11 月營收年增 45.3%", A, 0, 0, 1)
case("累計營收沒寫月份列提醒", "台積電累計營收 2,332 億元", A, 0, 0, 1)
case("約、外幣列提醒", "台積電全年營收約 900 億美元", A, 0, 0, 1)
case("預估列提醒", "台積電預估全年營收 3 兆元", A, 0, 0, 1)
case("認不出公司列提醒", "某某公司前 11 月營收 100 億元", A, 0, 0, 1)
case("去年列提醒", "台積電去年前 11 月營收 1,166 億元", A, 0, 0, 1)
case("9 到 11 月不會當成 11 月", "台積電 9 到 11 月營收 660 億元", A, 0, 0, 1)
case("年增率換寫法會提醒", f"台積電前 11 月營收 {f(tot(11, 2))} 億元，成長 100%", A, 1, 0, 1)
case("和營收無關不列", "台灣前 10 月無人機整機出口 102.1 億元", A, 0, 0, 0)
case("漲價累計不列", "研調預期 DDR4 價格累計漲約 40%", A, 0, 0, 0)
print("全部通過" if not fail else f"有 {fail} 項沒過"); sys.exit(bool(fail))
