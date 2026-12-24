"""python test_dates.py 新資料夾：單獨回測日期和時間。答案都用另一種算法獨立算出來再比。"""
import base64, calendar, contextlib, datetime as dt, io, os, pathlib, re, subprocess, sys, tempfile, textwrap
sys.stdout.reconfigure(encoding="utf-8")
root = pathlib.Path(sys.argv[1]).resolve()
yml = (root / ".github/workflows/timer.yml").read_bytes().decode("utf-8")
code = textwrap.dedent(re.search(r"        run: \|\n(.*?)\n  update:", yml, re.S)[1])
ns = {"__name__": "gate"}; exec(compile(code, "gate", "exec"), ns); decide = ns["decide"]
UTC = dt.timezone.utc
try:
    from zoneinfo import ZoneInfo
    TW = ZoneInfo("Asia/Taipei")
except Exception:
    TW = dt.timezone(dt.timedelta(hours=8))
print("台灣時區用", TW)
fail = 0


def ok(name, cond, info=""):
    global fail
    fail += not cond
    print("過 " if cond else "錯 ", name, info)


# 1. 時間檢查：從 2026/12/20 到 2027/1/16 每一分鐘都比，包含跨年和 UTC 換日
none = lambda p: {"workflow_runs": []} if p.startswith("actions") else []
u = dt.datetime(2026, 12, 19, 16, 0, tzinfo=UTC); end = dt.datetime(2027, 1, 16, 16, 0, tzinfo=UTC); n = bad = yes = 0
while u < end:
    t = u.astimezone(TW)
    want = calendar.weekday(t.year, t.month, t.day) in (0, 1, 2, 3, 4) and 490 <= t.hour * 60 + t.minute <= 540
    got = decide(u.replace(tzinfo=None) + dt.timedelta(hours=8), none)[0]
    n += 1; yes += got; bad += got != want; u += dt.timedelta(minutes=1)
ok("每一分鐘的判斷", not bad and yes == 20 * 51, f"{n:,} 分鐘，要更新的 {yes} 分鐘（20 個平日 × 51）")

# 2. 「這段時間更新過沒」：每一分鐘放一筆成功紀錄，看 08:30 會不會跳過
bad = n = 0
for day in ("2026-12-28", "2026-12-31", "2027-01-01", "2027-01-04"):
    now = dt.datetime.fromisoformat(day + "T08:30:00")
    for k in range(-3000, 31):
        made = now - dt.timedelta(minutes=30) + dt.timedelta(minutes=k)
        z = made.replace(tzinfo=TW).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        page = {"content": base64.b64encode(f"<h2><b>{now:%Y/%m/%d}（一）盤前</b></h2>".encode()).decode()}
        api = lambda p: page if p.startswith("contents") else [{"state": "success"}] if "statuses" in p else [{"id": 1, "created_at": z}] if p.startswith("dep") else {"workflow_runs": []}
        n += 1; bad += decide(now, api)[0] != (made < now.replace(hour=8, minute=10))
ok("前兩天到現在的更新紀錄，只算當天 08:10 以後的", not bad, f"{n:,} 種時間")

# 3. 真的執行檔案裡的程式，電腦時區換成 3 種，看印出來的台灣時間對不對
for tz in ("UTC", "EST5EDT", "CST-8"):
    f = pathlib.Path(tempfile.mkdtemp()) / "out"
    e = dict(os.environ, TZ=tz, GITHUB_OUTPUT=str(f), GITHUB_API_URL="http://127.0.0.1:9", GITHUB_REPOSITORY="a/b", TOKEN="x", PYTHONUTF8="1")
    a = dt.datetime.now(UTC).astimezone(TW); r = subprocess.run([sys.executable, "-c", code], env=e, capture_output=True, text=True, encoding="utf-8"); b = dt.datetime.now(UTC).astimezone(TW)
    ok(f"電腦時區 {tz}", r.returncode == 0 and any(x.strftime("%m/%d %H:%M") in r.stdout for x in (a, b)) and f.read_text() in ("go=true\n", "go=false\n"), r.stdout.strip() + r.stderr[-200:])

# 4. 排程換算成台灣時間，跨年那兩週逐一核對
crons = re.findall(r'- cron: "([^"]+)"', yml)
gated = [c for c in crons if c.endswith(" * * 0-4")]; olds = [c for c in crons if c not in gated]


def field(x, lo, hi):
    out = set()
    for p in x.split(","):
        a, _, b = p.partition("-")
        out |= set(range(lo, hi + 1)) if p == "*" else set(range(int(a), int(b or a) + 1))
    return out


def fires(c, a, b):
    mi, h, _, _, w = c.split(); mi, h, w = field(mi, 0, 59), field(h, 0, 23), field(w, 0, 6)
    d = a
    while d < b:
        if d.isoweekday() % 7 in w:
            yield from (d.replace(hour=x, minute=y) for x in h for y in mi)
        d += dt.timedelta(days=1)


A, B = dt.datetime(2026, 12, 20, tzinfo=UTC), dt.datetime(2027, 1, 16, tzinfo=UTC)
got = sorted(x.astimezone(TW).strftime("%Y-%m-%d %H:%M") for c in gated for x in fires(c, A, B))
want, d = [], dt.date(2026, 12, 21)
while d <= dt.date(2027, 1, 15):
    if d.weekday() < 5:
        want += [f"{d} {m // 60:02d}:{m % 60:02d}" for m in range(4, 8 * 60, 10)]
    d += dt.timedelta(days=1)
ok("密集排程都落在台灣平日 00:04～07:54", got == want, f"{len(gated)} 行，{len(got)} 次，{got[0]} 到 {got[-1]}")
ok("一個時間一行，沒有重複", len(set(crons)) == len(crons) and all(re.fullmatch(r"\d+ \d+ \* \* 0-4", c) for c in gated))
say = {"19 0 * * 1-5": "08:19", "47 0 * * 1-5": "08:47", "33 7 * * 1-5": "15:33", "37 9 * * *": "17:37", "37 10 * * 5": "18:37", "7 3 * * 6,0": "11:07", "9 5 * * 6,0": "13:09"}
ok("原本 7 個排程都在，時間和註解一樣，不會被檢查", set(olds) == set(say) and all({x.astimezone(TW).strftime("%H:%M") for x in fires(c, A, B)} == {t} for c, t in say.items()))

# 5. 用 GitHub 過去實際晚到的時間推算（排定的台灣時間 → 實際開始的 UTC）
real = [("12-22 17:37", "2026-12-22T17:13:01"), ("12-23 08:19", "2026-12-23T06:04:08"), ("12-23 08:47", "2026-12-23T06:35:31"), ("12-23 15:33", "2026-12-23T15:07:47"), ("12-23 17:37", "2026-12-23T16:51:24"),
        ("12-24 08:19", "2026-12-24T06:09:52"), ("12-24 08:47", "2026-12-24T06:46:26"), ("12-24 15:33", "2026-12-24T15:02:58"), ("12-24 17:37", "2026-12-24T16:49:57")]
late = []
for a, b in real:
    x = (dt.datetime.fromisoformat(b + "+00:00") - dt.datetime.strptime("2026-" + a, "%Y-%m-%d %H:%M").replace(tzinfo=TW)).total_seconds() / 60
    late.append(x); print(f"     排 {a} 晚了 {int(x // 60)} 小時 {int(x % 60)} 分")
day = [x for x in got if x.startswith("2026-12-28")]
T = [int(x[11:13]) * 60 + int(x[14:]) for x in day]
hit = lambda late_by, ts: sum(490 <= t + late_by < 541 for t in ts)
ok("過去 9 次的晚到時間，每一種都至少有一次落在 08:10～09:00", all(hit(x, T) for x in late), "落在裡面的次數 " + "、".join(str(hit(x, T)) for x in late))
old_two = [499, 527]
cover = [m for m in range(0, 12 * 60) if hit(m, T) or hit(m, old_two)]
gap = [m for m in range(0, max(cover) + 1) if m not in cover]
ok("晚 0 分到最多，中間沒有漏掉", not gap, f"最多可以晚 {max(cover) // 60} 小時 {max(cover) % 60} 分")
worst = [m for m in range(0, max(cover) + 1) if hit(m, T) + hit(m, old_two) < 2]
print(f"     只有 1 次機會的情況：晚 {min(worst)}～{max(worst)} 分之間共 {len(worst)} 種" if worst else "     每一種都有 2 次以上機會")

# 6. 累計營收：假裝在 2026/12 到 2028/3 每個月都跑一次，資料像真的一樣只留 26 個月
sys.path.insert(0, str(root)); import build, check


class E:
    name = "p"
    def __init__(self, t): self.t = t
    def get_text(self): return self.t


rev = lambda y, m: (y - 2020) * 1000 + m * 37  # 億
build.INDUSTRY = {"x": ("測試頁", "", None)}; n = bad = 0
for k in range(16):
    ly, lm = divmod(2026 * 12 + 10 + k, 12); keep = [divmod(ly * 12 + lm - i, 12) for i in range(26)]
    m = {f"{y}-{q + 1:02d}": [rev(y, q + 1) * 100000, 0.0] for y, q in keep}
    check.COS = {"2330": {"name": "台積電", "m": m}}
    for N in range(1, 13):
        y = ly if N <= lm + 1 else ly - 1
        for yy, words in [(y, [f"前 {N} 月", f"1 到 {N} 月"] + ["全年"] * (N == 12)), (y - 1, [f"{y - 1} 年前 {N} 月"] + [f"{y - 1} 全年"] * (N == 12))]:
            s1, s0 = (sum(rev(v, q) for q in range(1, N + 1)) for v in (yy, yy - 1))
            full1, full0 = (all(f"{v}-{q:02d}" in m for q in range(1, N + 1)) for v in (yy, yy - 1))
            for w in words:
                build.load = lambda _: ("", [("數字", [E(f"台積電{w}營收 {s1:,} 億元，年增 {(s1 / s0 - 1) * 100:.2f}%")])])
                g, b, x = check.run()
                n += 1; exp = (2, 0, 0) if full1 and full0 else (1, 0, 1) if full1 else (0, 0, 1)
                if (len(g), len(b), len(x)) != exp:
                    bad += 1; print("     不對", f"資料到 {ly}-{lm + 1:02d}", w, exp, g, b, x)
ok("累計營收的年份和月份", not bad, f"資料到 2026/11～2028/2，共 {n} 種寫法")
print("全部通過" if not fail else f"有 {fail} 項沒過"); sys.exit(bool(fail))
