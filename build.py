"""把「族群追蹤表」Google 文件轉成網頁。
用法：python build.py            從已發布的 Google 文件抓最新內容
      python build.py 檔案.html  用本機檔案測試
解析失敗時會直接報錯停下來，網站會保留上一版，不會變成空白頁。"""
import html, json, pathlib, re, sys, urllib.request
from urllib.parse import parse_qs, urlparse
from bs4 import BeautifulSoup

DOC = ("https://docs.google.com/document/d/e/2PACX-1vSiewRwIKVfTW1uNAx_mUVn57uyHRZo0PZQb6gsosBwTpmck1"
       "PNvpLFal7D7-AEeXW_7DFQNbzl9GdX/pub?embedded=true")
OLD = "https://sites.google.com/view/mark-industry-notes"
ROOT = pathlib.Path(__file__).parent
HEAD = ["族群", "為什麼熱", "代表股", "法人動向", "熱度", "位階", "風險", "觀察重點", "Mark 的看法"]
STAGE = {"剛起漲": "up", "漲多整理": "flat", "回檔中": "down"}
esc = html.escape


def text(el):
    return re.sub(r"\s+", " ", el.get_text().replace("\xa0", " ")).strip()


def link(el):
    a = el.find("a", href=True)
    if not a:
        return ""
    url = a["href"]
    p = urlparse(url)
    if p.netloc.endswith("google.com") and p.path == "/url":
        url = parse_qs(p.query).get("q", [""])[0]
    return url if urlparse(url).scheme in ("http", "https") else ""


def cells(table):
    return [r.find_all(["td", "th"]) for r in table.find_all("tr")]


def parse(src):
    soup = BeautifulSoup(src, "html.parser")
    for t in soup(["style", "script"]):
        t.decompose()
    d = dict(date="", updated="", headline="", background=[], cards=[], groups=[], watch=[], rules=[], sources=[])
    section = ""
    for el in soup.find_all(["h1", "h2", "h3", "p", "table"]):
        if el.name != "table" and el.find_parent("table"):
            continue
        if el.name == "table":
            rows = cells(el)
            head = [text(c) for c in rows[0]]
            if head == HEAD:
                for r in rows[1:]:
                    v = [text(c) for c in r]
                    d["groups"].append(dict(name=v[0], url=link(r[0]), why=v[1], stocks=v[2], flow=v[3],
                                            heat=v[4].count("🔥"), stage=v[5], risk=v[6], watch=v[7], view=v[8]))
            elif head[:1] == ["族群"] and len(head) == 3:
                d["watch"] = [w for w in ([text(c) for c in r] for r in rows[1:]) if w[0] not in ("", "—")]
            continue
        t = text(el)
        if len(t) < 2:
            continue
        if el.name == "h2":
            section = t
        elif "資料日期" in t and not d["date"]:
            m = re.search(r"(\d{4})/(\d{1,2})/(\d{1,2})", t)
            d["date"] = "%s-%02d-%02d" % (m[1], int(m[2]), int(m[3])) if m else ""
        elif t.startswith("📌"):
            d["headline"] = t.split("：", 1)[-1]
        elif "盤勢背景" in section:
            d["background"].append(t)
        elif "族群追蹤表" in section:
            if t[0] in "🔥❄📅" and "：" in t:
                d["cards"].append(t.split("：", 1))
            else:
                m = re.search(r"資料更新到.*", t)
                d["updated"] = m[0] if m else d["updated"]
        elif "怎麼看" in section:
            d["rules"].append(("h" if el.name == "h3" else "p", t))
        elif "資料來源" in section and link(el):
            d["sources"].append((t, link(el)))
    bad = [g["name"] or "?" for g in d["groups"] if not (g["name"] and 1 <= g["heat"] <= 3 and g["stage"] in STAGE)]
    if not d["date"] or not d["headline"] or len(d["groups"]) < 4 or bad:
        raise SystemExit(f"文件格式和預期不同，停止更新：date={d['date']!r} groups={len(d['groups'])} bad={bad}")
    return d


def history(d):
    folder = ROOT / "data/history"
    now = {g["name"]: g["heat"] for g in d["groups"]}
    for w in d["watch"]:  # 移入觀察名單那一次，熱度是 1
        if w[1].replace("/", "-") == d["date"]:
            now.setdefault(w[0], 1)
    (folder / f"{d['date']}.json").write_text(json.dumps(now, ensure_ascii=False, indent=1) + "\n", "utf-8")
    files = [f for f in sorted(folder.glob("*.json")) if f.stem <= d["date"]][-8:]
    return [(f.stem, json.loads(f.read_text("utf-8"))) for f in files]


TIERS = [("a", "最強", "🔥🔥🔥，而且剛起漲"), ("b", "偏強", "🔥🔥🔥 但回檔中或漲多整理；或 🔥🔥 而且剛起漲"),
         ("c", "普通", "其他 🔥🔥"), ("d", "最弱", "只有 🔥，或已移到觀察名單")]


def tier(g):
    up = g["stage"] == "剛起漲"
    if g["heat"] == 3:
        return "a" if up else "b"
    if g["heat"] == 2:
        return "b" if up else "c"
    return "d"


def md(iso):
    return "%d/%d" % (int(iso[5:7]), int(iso[8:]))


def soft(name):
    """讓長名稱在「／」後面換行"""
    return esc(name).replace("／", "／<wbr>").replace("：", "：<wbr>")


def stocks(s):
    out = []
    for x in filter(None, (p.strip() for p in s.split("、"))):
        m = re.match(r"(★?)\s*(.+?)\s*(\d{4,6})?$", x)
        out.append(f'<li{" class=key" if m[1] else ""}>{"<i>★</i>" if m[1] else ""}{esc(m[2])}'
                   f'{f" <b>{m[3]}</b>" if m[3] else ""}</li>')
    return "".join(out)


def render(d, hist):
    prev = hist[-2][1] if len(hist) > 1 else {}
    items = {k: [] for k, _, _ in TIERS}
    for g in d["groups"]:
        p = prev.get(g["name"])
        mv = "新加入" if p is None else "升溫" if g["heat"] > p else "降溫" if g["heat"] < p else "持平"
        view = f'<div class=view><h4>Mark 的看法</h4><p>{esc(g["view"])}</p></div>' if g["view"] else ""
        more = f'<p class=more><a href="{esc(g["url"])}">看這個產業的介紹</a></p>' if g["url"] else ""
        body = (f'<p class=why>{esc(g["why"])}</p><ul class=stk>{stocks(g["stocks"])}</ul>{view}<dl>'
                f'<div><dt>法人動向</dt><dd>{esc(g["flow"])}</dd></div><div><dt>風險</dt><dd>{esc(g["risk"])}</dd></div>'
                f'<div><dt>觀察重點</dt><dd>{esc(g["watch"])}</dd></div></dl>{more}')
        items[tier(g)].append((g["name"], f"{mv if mv == '新加入' else '熱度' + mv}，{g['stage']}", body))
    for w in d["watch"]:
        items["d"].append((w[0], "觀察名單", f"<p class=why>{esc(w[2])}</p><p class=note>{esc(w[1])} 移到觀察名單。</p>"))
    board, n, order = "", 0, []
    for k, label, _ in TIERS:
        tiles = panels = ""
        for name, sub, body in items[k]:
            order.append(name)
            tiles += (f'<button class=tile style="--i:{n}" aria-expanded=false aria-controls=g{n}>'
                      f'<span>{soft(name)}</span><small>{esc(sub)}</small></button>')
            panels += f'<article class=panel id=g{n}><h3>{esc(name)}</h3>{body}</article>'
            n += 1
        tiles = tiles or "<p class=none>這次沒有</p>"
        board += (f'<section class="tier {k}" aria-label="{label}"><h2>{label}</h2>'
                  f'<div class=tiles>{tiles}</div><div class=panels>{panels}</div></section>')
    names = order + [x for _, h in reversed(hist) for x in h if x not in order]
    names = list(dict.fromkeys(names))
    heads = "".join(f"<th scope=col>{md(k)}</th>" for k, _ in hist)
    rows = ""
    for name in names:
        tds = "".join(f'<td><i class=h{h.get(name, 0)} style="--c:{c}">{h.get(name) or "–"}</i></td>' for c, (_, h) in enumerate(hist))
        rows += f"<tr><th scope=row>{soft(name)}</th>{tds}</tr>"
    pts = "".join(f"<p><b>{esc(a)}</b>：{esc(b)}</p>" for a, b in d["cards"])
    how = "".join(f"<p><b>{label}</b>：{esc(t)}</p>" for _, label, t in TIERS)
    rules = "".join(f"<h3>{esc(t)}</h3>" if k == "h" else f"<p>{esc(t)}</p>" for k, t in d["rules"])
    src = "".join(f'<li><a href="{esc(u)}">{esc(t)}</a></li>' for t, u in d["sources"])
    bg = "".join(f"<p>{esc(s.strip())}。</p>" for p in d["background"] for s in p.rstrip("。").split("。") if s.strip())
    v = {"HEADLINE": esc(d["headline"]), "DATE": d["date"].replace("-", "/"), "DAY": md(d["date"]), "OLD": OLD, "BOARD": board,
         "HEADS": heads, "ROWS": rows, "POINTS": pts, "HOW": how, "RULES": rules, "SOURCES": src, "BG": bg}
    page = (ROOT / "template.html").read_text("utf-8")
    page = re.sub(r"\{\{(\w+)\}\}", lambda m: v[m[1]], page)
    out = ROOT / "site/groups"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page, "utf-8")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        src = pathlib.Path(sys.argv[1]).read_text("utf-8")
    else:
        req = urllib.request.Request(DOC, headers={"User-Agent": "Mozilla/5.0 (mark-industry-notes)"})
        src = urllib.request.urlopen(req, timeout=60).read().decode("utf-8")
    data = parse(src)
    render(data, history(data))
    print("完成：", data["date"], len(data["groups"]), "個族群")
