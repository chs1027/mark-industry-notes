"""python test_gate.py timer.yml：把檢查程式從檔案裡拿出來，用假時間、假紀錄測。"""
import datetime, pathlib, re, sys, textwrap
sys.stdout.reconfigure(encoding="utf-8")
y = pathlib.Path(sys.argv[1]).read_bytes().decode("utf-8")
code = textwrap.dedent(re.search(r"        run: \|\n(.*?)\n  update:", y, re.S)[1])
ns = {"__name__": "gate"}; exec(compile(code, "gate", "exec"), ns); decide = ns["decide"]
fail = 0


def t(name, when, want, deploys=(), runs=(), broken=False):
    """deploys：(台灣時間, 狀態)；runs：update.yml 的狀態"""
    global fail
    asked = []
    def api(path):
        asked.append(path)
        if broken:
            raise OSError("連不上")
        if "statuses" in path:
            return [{"state": deploys[int(path.split("/")[1])][1]}]
        if path.startswith("deployments"):
            return [{"id": i, "created_at": (datetime.datetime.fromisoformat(d) - datetime.timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%SZ")} for i, (d, _) in enumerate(deploys)]
        return {"workflow_runs": [{"status": r} for r in runs]}
    go, why = decide(datetime.datetime.fromisoformat(when), api)
    good = go == want; fail += not good
    print("過 " if good else "錯 ", name, "→", "更新" if go else "不更新", "｜", why, "｜查詢", len(asked), "次")


M = "2026-12-28T"  # 週一
t("08:09", M + "08:09:59", False); t("08:10", M + "08:10:00", True); t("08:59", M + "08:59:30", True)
t("09:00", M + "09:00:00", True); t("09:01", M + "09:01:00", False); t("凌晨 03:00", M + "03:00:00", False); t("下午 14:09", M + "14:09:00", False)
t("週六 08:30", "2026-12-26T08:30:00", False); t("週日 08:30", "2026-12-27T08:30:00", False); t("週五 08:30", "2027-01-08T08:30:00", True)
t("08:12 更新成功過", M + "08:30:00", False, [(M + "08:12:00", "success")]); t("成功後被新的蓋過", M + "08:50:00", False, [(M + "08:12:00", "inactive")])
t("08:12 那次還在跑", M + "08:14:00", False, [(M + "08:12:00", "in_progress")]); t("08:12 那次失敗", M + "08:24:00", True, [(M + "08:12:00", "failure")])
t("失敗後又成功", M + "08:44:00", False, [(M + "08:24:00", "success"), (M + "08:12:00", "failure")])
t("只有 08:05 更新過", M + "08:14:00", True, [(M + "08:05:00", "success")]); t("只有昨天更新過", M + "08:14:00", True, [("2026-12-27T13:09:00", "success")])
t("有 push 更新在排隊", M + "08:14:00", False, (), ["queued", "completed"]); t("push 更新跑完了", M + "08:14:00", True, (), ["completed"])
t("查不到紀錄", M + "08:14:00", True, broken=True); t("半夜查不到也不更新", M + "03:14:00", False, broken=True)

print("全部通過" if not fail else f"有 {fail} 項沒過"); sys.exit(bool(fail))
