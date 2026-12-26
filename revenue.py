"""從公開資訊觀測站抓月營收，存到 data/revenue.json。只留網站上有提到的公司，最近 26 個月。
每家公司 {"name": 名稱, "m": {"2026-11": [當月營收（千元）, 年增率 %]}}"""
import json, pathlib, re, time, urllib.request
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).parent
OUT, KEEP = ROOT / "data/revenue.json", 26
MORE, SHORT = ROOT / "data/revenue_more.json", 13  # 其他產業頁的代表股，只留 13 個月。分開存，核對和融資提醒只看 OUT 那一份
ROW = re.compile(r"<td align=center>\s*(\d{4})\s*</td>\s*<td align=left>(.*?)</td>((?:\s*<td nowrap>.*?</td>){8})", re.S | re.I)


def codes():
    """網站上所有提到的台股代號"""
    text = "".join(p.read_text("utf-8") for p in (ROOT / "data/docs").glob("*.html"))
    out = set(re.findall(r"（(\d{4})(?:）|、|,)", re.sub(r"<[^>]+>", "", text)))
    out |= {i[1] for s in json.loads((ROOT / "map.json").read_text("utf-8"))["steps"] for b in s["boxes"] for i in b["items"] if i[1]}
    import prices
    out |= {c for g in prices.group_codes() for c in g[1]}  # 題材的代表股也要，stage.py 會用到
    return out


def more_codes():
    """熱度牆上每個產業的代表股，OUT 那份已經有的不用重複"""
    f = max((ROOT / "data/heat").glob("*.json"), default=None)
    return {s[0] for x in json.loads(f.read_text("utf-8")).get("細節", {}).values() for s in x["stocks"]} if f else set()


def month(ym):
    """回傳 (抓到的公司, 四頁是不是都有內容)。有一頁是空的，就不能說那些公司沒有資料"""
    y, m = map(int, ym.split("-"))
    got, full = {}, True
    for kind in ("sii", "otc"):
        for part in (0, 1):  # 0 國內公司、1 外國公司（KY）
            u = f"https://mopsov.twse.com.tw/nas/t21/{kind}/t21sc03_{y - 1911}_{m}_{part}.html"
            for k in range(3):
                try:
                    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (mark-industry-notes; study project)"})
                    t = urllib.request.urlopen(req, timeout=60).read().decode("cp950", "replace")
                    break
                except urllib.error.HTTPError as e:
                    if e.code == 404:
                        t = ""; break
                    time.sleep(5)
                except Exception:
                    time.sleep(5)
            else:
                raise RuntimeError(f"{u} 抓不到")
            rows = ROW.findall(t)
            full = full and bool(rows)
            for c, name, rest in rows:
                v = [re.sub(r"<[^>]+>|,|\s|&nbsp;", "", x) for x in re.findall(r"<td nowrap>(.*?)</td>", rest, re.S | re.I)]
                try:
                    got[c] = (re.sub(r"\s|<[^>]+>", "", name), int(v[0]), float(v[4]) if v[4] else None)
                except ValueError:
                    pass
            time.sleep(3)
    return got, full


if __name__ == "__main__":
    db = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"cos": {}}
    ex = json.loads(MORE.read_text("utf-8")) if MORE.exists() else {"cos": {}}
    now = datetime.now(timezone(timedelta(hours=8)))
    y, m, months = now.year, now.month, []
    while len(months) < KEEP:
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        months.append(f"{y}-{m:02d}")
    want = codes(); also = more_codes() - want
    for i, ym in enumerate(months):
        miss_in = lambda d, cs: [c for c in cs if ym not in d["cos"].get(c, {}).get("m", {}) and c not in d.get("none", {}).get(ym, [])]
        if not miss_in(db, want) and not (i < SHORT and miss_in(ex, also)):
            continue
        try:
            got, full = month(ym)
        except Exception as e:
            print(f"::warning::{ym} 月營收沒抓到：{e!r}"); continue
        for d, cs in ((db, want), (ex, also if i < SHORT else set())):
            for c in cs & set(got):
                o = d["cos"].setdefault(c, {"name": got[c][0], "m": {}})
                o["m"][ym] = list(got[c][1:])
                if "\ufffd" not in got[c][0]:
                    o["name"] = got[c][0]
        miss = sorted(want - set(got))
        if not full:  # 可能是官網暫時沒給，下次再抓
            print(f"::warning::{ym} 有一頁月營收是空的，下次再補")
        elif i or now.day > 15:  # 過了公布期限還沒有的，就是沒有（例如還沒上市），不用一直抓
            db.setdefault("none", {})[ym] = miss
            if i < SHORT:
                ex.setdefault("none", {})[ym] = sorted(also - set(got))
        print(ym, "公司", len(want & set(got)), "沒有", miss)
    ex["cos"] = {c: o for c, o in ex["cos"].items() if c in also}  # 換掉的代表股不留
    for d, f, keep in ((db, OUT, KEEP), (ex, MORE, SHORT)):
        for o in d["cos"].values():
            o["m"] = {k: o["m"][k] for k in sorted(o["m"])[-keep:]}
        d["none"] = {k: v for k, v in d.get("none", {}).items() if k in months[:keep]}
        f.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace('},"', '},\n"') + "\n", "utf-8")
