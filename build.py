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
    (folder / f"{d['date']}.json").write_text(
        json.dumps({g["name"]: g["heat"] for g in d["groups"]}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    files = [f for f in sorted(folder.glob("*.json")) if f.stem <= d["date"]][-8:]
    return [(f.stem, json.loads(f.read_text("utf-8"))) for f in files]


def md(iso):
    return "%d/%d" % (int(iso[5:7]), int(iso[8:]))


def stocks(s):
    out = []
    for x in filter(None, (p.strip() for p in s.split("、"))):
        m = re.match(r"(★?)\s*(.+?)\s*(\d{4,6})?$", x)
        out.append(f'<li{" class=key" if m[1] else ""}>{"<i>★</i>" if m[1] else ""}{esc(m[2])}'
                   f'{f" <b>{m[3]}</b>" if m[3] else ""}</li>')
    return "".join(out)


def render(d, hist):
    order = sorted(range(len(d["groups"])), key=lambda i: -d["groups"][i]["heat"])
    board, cards = "", ""
    for n, i in enumerate(order):
        g = d["groups"][i]
        past = [(md(k), v.get(g["name"])) for k, v in hist]
        prev = past[-2][1] if len(past) > 1 else None
        move = ("new", "新加入") if prev is None else ("same", "持平") if prev == g["heat"] else \
               ("hot", "升溫") if g["heat"] > prev else ("cool", "降溫")
        bar = "".join(f'<i class="{"on" if k < g["heat"] else ""}" style="--k:{k}"></i>' for k in range(3))
        board += (f'<li><a href="#g{i}" style="--n:{n}"><span class=bn>{esc(g["name"])}</span>'
                  f'<span class=bar role=img aria-label="熱度 {g["heat"]}，滿分 3">{bar}</span>'
                  f'<span class="mv {move[0]}">{move[1]}</span>'
                  f'<span class="st {STAGE[g["stage"]]}">{esc(g["stage"])}</span></a></li>')
        trend = "".join(f'<li><span>{"🔥" * v if v else "—"}</span><small>{k}</small></li>' for k, v in past)
        name = f'<a href="{esc(g["url"])}">{esc(g["name"])}</a>' if g["url"] else esc(g["name"])
        view = f'<div class=view><h4>Mark 的看法</h4><p>{esc(g["view"])}</p></div>' if g["view"] else ""
        cards += f'''<article class="card rv" id="g{i}" data-stage="{STAGE[g["stage"]]}">
<header><h3>{name}</h3><span class="st {STAGE[g["stage"]]}">{esc(g["stage"])}</span></header>
<p class=heat aria-label="熱度 {g["heat"]}，滿分 3">{"🔥" * g["heat"]}</p>
<p class=why>{esc(g["why"])}</p><ul class=stk>{stocks(g["stocks"])}</ul>{view}
<details><summary>法人、風險、觀察重點</summary><dl><dt>法人動向</dt><dd>{esc(g["flow"])}</dd><dt>風險</dt><dd>{esc(g["risk"])}</dd>
<dt>觀察重點</dt><dd>{esc(g["watch"])}</dd><dt>熱度紀錄</dt><dd><ol class=trend>{trend}</ol></dd></dl></details></article>'''
    pts = "".join(f'<div class=rv><h3>{esc(a)}</h3><p>{esc(b)}</p></div>' for a, b in d["cards"])
    watch = "".join(f'<li class=rv><b>{esc(w[0])}</b><span>{esc(w[1])} 移入</span><p>{esc(w[2])}</p></li>' for w in d["watch"]) \
        or "<li><p>目前沒有族群在觀察名單。</p></li>"
    rules = "".join(f"<h3>{esc(t)}</h3>" if k == "h" else f"<p>{esc(t)}</p>" for k, t in d["rules"])
    src = "".join(f'<li><a href="{esc(u)}">{esc(t)}</a></li>' for t, u in d["sources"])
    bg = "".join(f"<p>{esc(s.strip())}。</p>" for p in d["background"] for s in p.rstrip("。").split("。") if s.strip())
    stages = "".join(f'<button data-f="{c}" aria-pressed=false>{s}</button>' for s, c in STAGE.items()
                     if any(g["stage"] == s for g in d["groups"]))
    v = {"HEADLINE": esc(d["headline"]), "DATE": d["date"].replace("-", "/"), "UPDATED": esc(d["updated"]), "OLD": OLD,
         "POINTS": pts, "BOARD": board, "CARDS": cards, "WATCH": watch, "RULES": rules, "SOURCES": src, "BG": bg,
         "STAGES": stages, "COUNT": str(len(d["groups"]))}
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
