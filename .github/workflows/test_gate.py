"""python test_gate.py timer.yml：把檢查程式從檔案裡拿出來，用假時間、假紀錄測。"""
import base64, datetime as dt, pathlib, re, sys, textwrap
sys.stdout.reconfigure(encoding="utf-8")
y = pathlib.Path(sys.argv[1]).read_bytes().decode("utf-8")
code = textwrap.dedent(re.search(r"        run: \|\n(.*?)\n  update:", y, re.S)[1])
ns = {"__name__": "gate"}; exec(compile(code, "gate", "exec"), ns); decide = ns["decide"]
fail = 0
at = dt.datetime.fromisoformat
OLD = "<p class=\"subtitle\">最後更新：2026/12/28</p><h2>📊 本週回顧（12/21–12/25）</h2><h2><b>2026/12/24（四）盤前</b></h2><p>2026/12/28 盤前</p>"
NEW = OLD + "<h2>2026/12/28（一）盤前</h2>"


def ok(name, good, info=""):
    global fail
    fail += not good
    print("過 " if good else "錯 ", name, info)


def fake(deploys=(), runs=(), page=NEW, broken=""):
    """deploys：(台灣時間, 狀態)，最新的在前面；runs：update.yml 的狀態；broken：哪一種查詢會壞掉"""
    def api(path):
        if broken and path.startswith(broken):
            raise OSError("連不上")
        if "statuses" in path:
            return [{"state": deploys[int(path.split("/")[1])][1]}]
        if path.startswith("deployments"):
            return [{"id": i, "created_at": (at(d) - dt.timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%SZ")} for i, (d, _) in enumerate(deploys)]
        if path.startswith("contents"):
            return {"content": base64.encodebytes(page.encode()).decode()}
        return {"workflow_runs": [{"status": r} for r in runs]}
    return api


def t(name, when, want, *a, **k):
    go, why = decide(at(when), fake(*a, **k)); ok(name, go == want, f"→ {'更新' if go else '不更新'}｜{why}")


M = "2026-12-28T"; S, F, R = "success", "failure", "in_progress"
print("— 原本的時間測試")
for x, w in (("08:09:59", False), ("08:10:00", True), ("08:59:30", True), ("09:00:00", True), ("09:01:00", False), ("03:00:00", False), ("14:09:00", False)):
    t(x, M + x, w)
t("週六", "2026-12-26T08:30:00", False); t("週日", "2026-12-27T08:30:00", False); t("週五", "2027-01-08T08:30:00", True)
t("更新過、盤前也有了", M + "08:30:00", False, [(M + "08:12:00", S)]); t("成功後被新的蓋過", M + "08:50:00", False, [(M + "08:12:00", "inactive")])
t("08:12 那次還在跑", M + "08:14:00", False, [(M + "08:12:00", R)]); t("08:12 那次失敗", M + "08:24:00", True, [(M + "08:12:00", F)])
t("失敗後又成功", M + "08:44:00", False, [(M + "08:24:00", S), (M + "08:12:00", F)])
t("只有 08:05 更新過", M + "08:14:00", True, [(M + "08:05:00", S)]); t("只有昨天更新過", M + "08:14:00", True, [("2026-12-27T13:09:00", S)])
t("有 push 更新在排隊", M + "08:14:00", False, (), ["queued", "completed"]); t("push 更新跑完了", M + "08:14:00", True, (), ["completed"])
t("半夜查不到也不更新", M + "03:14:00", False, broken="dep")
print("— 新的條件")
t("更新成功，但還沒有當天的盤前", M + "08:24:00", True, [(M + "08:12:00", S)], page=OLD)
t("盤前寫好了，但最新那次更新失敗", M + "08:34:00", True, [(M + "08:22:00", F), (M + "08:12:00", S)])
t("沒有盤前，正在更新中", M + "08:24:00", False, [(M + "08:22:00", R), (M + "08:12:00", S)], page=OLD)
t("沒有盤前，等著開始", M + "08:24:00", False, [(M + "08:22:00", "waiting")], page=OLD)
t("沒有盤前，push 更新在排隊", M + "08:24:00", False, [(M + "08:12:00", S)], ["pending"], page=OLD)
t("沒有盤前，更新過 2 次", M + "08:34:00", True, [(M + "08:22:00", S), (M + "08:12:00", "inactive")], page=OLD)
t("沒有盤前，更新過 3 次", M + "08:44:00", False, [(M + "08:32:00", S), (M + "08:22:00", "inactive"), (M + "08:12:00", "inactive")], page=OLD)
t("昨天的 3 次不算今天的", M + "08:14:00", True, [("2026-12-27T08:32:00", S)] * 3, page=OLD)
for b, n in (("dep", "更新紀錄"), ("actions", "排隊狀況"), ("contents", "文件")):
    t("查不到" + n, M + "08:24:00", True, [(M + "08:12:00", S)], broken=b)
W = ns["written"]
for day, page, want in (("2026-12-28", NEW, True), ("2026-12-28", OLD, False), ("2027-01-04", "<h2>2027/1/4（一）盤前</h2>", True), ("2027-01-04", "<h2>2026/01/04（日）盤前</h2>", False),
                        ("2027-01-04", "<h2>2027/01/04 本週回顧</h2>", False), ("2027-01-14", "<h2>2027/01/4（一）盤前</h2>", False), ("2027-01-04", "", False)):
    ok(f"找 {day} 的盤前標題", W(at(day + "T08:30:00"), fake(page=page)) == want, "→ 有" if want else "→ 沒有")

print("— 模擬整個早上（每 10 分鐘來一次，更新一次要 1 到 5 分鐘）")
def morning(ready, first, mins, day="2026-12-28", bad=0):
    """ready：文件幾點寫好（None 是休市）。回傳 (更新的時間, 盤前上網的時間)"""
    log, page, online = [], OLD, None
    now = at(day + "T07:00:00") + dt.timedelta(minutes=first)
    while now < at(day + "T09:30:00"):
        dep = []
        for k, (a, b, st) in enumerate(log):
            dep.insert(0, (a.isoformat(), st if b <= now else R))
        shown = OLD if not any(b <= now and got for a, b, st, got in [(*l, ready and at(f"{day}T{ready}") <= l[0]) for l in log]) else NEW
        if decide(now, fake(dep, page=shown))[0]:
            st = F if len(log) < bad else S; end = now + dt.timedelta(minutes=mins); log.append((now, end, st))
            if st == S and ready and at(f"{day}T{ready}") <= now and not online:
                online = end
        now += dt.timedelta(minutes=10)
    return [l[0].strftime("%H:%M") for l in log], online and online.strftime("%H:%M")
bad = 0
for ready, limit in (("08:00:00", 1), ("08:10:00", 2), ("08:20:00", 3), ("08:30:00", 3), (None, 3)):
    seen = []
    for first in range(10):
        for mins in range(1, 6):
            runs, on = morning(ready, first, mins); seen.append((len(runs), on, runs))
            bad += len(runs) > limit or (ready is None) != (on is None) or (ready is None and len(runs) != 3)
    print("    ", f"文件 {ready[:5]} 寫好" if ready else "休市日，整個早上都沒有", "→ 更新", "到".join(map(str, sorted({min(x[0] for x in seen), max(x[0] for x in seen)}))), "次", f"，盤前上網 {min(x[1] for x in seen)}～{max(x[1] for x in seen)}" if ready else "", "｜例", seen[0][2])
ok("50 種來的時間和快慢，都有上網，也都沒有超過 3 次", not bad, f"不對的 {bad}")
late = [r for r in range(30, 60) if all(morning(f"08:{r}:00", f, 3)[1] for f in range(10))]
print("     文件最晚幾點寫好還一定趕得上：", f"08:{max(late)}" if late else "無")
print("全部通過" if not fail else f"有 {fail} 項沒過"); sys.exit(bool(fail))
