"""用 data/docs/ 裡的內容產生整個網站（site/）。
先跑 fetch.py 抓最新內容，再跑這支。文件格式不對時會報錯停下來，網站保留上一版。"""
import html, json, pathlib, re, subprocess
from urllib.parse import quote, unquote
from bs4 import BeautifulSoup

ROOT = pathlib.Path(__file__).parent
SITE = "https://chs1027.github.io/mark-industry-notes/"
GA = "G-WC5Y2M69XX"
esc = html.escape
HEAD = ["族群", "為什麼熱", "代表股", "法人動向", "熱度", "位階", "風險", "觀察重點", "Mark 的看法"]
# 代號: (頁面名稱, 供應鏈上的短名, 對應族群追蹤表的關鍵字)
INDUSTRY = {"asic": ("IC 設計／ASIC", "IC 設計", None), "semi": ("半導體", "晶圓代工", None), "osat": ("先進封裝／測試", "封裝測試", None),
            "memory": ("記憶體", "記憶體", "記憶體"), "pcb": ("ABF 載板與 PCB", "載板／PCB", "載板"), "cooling": ("散熱", "散熱", "散熱"),
            "power": ("電源", "電源", "電源"), "optical": ("光通訊", "光通訊", "光通訊"), "passive": ("被動元件", "被動元件", None),
            "connector": ("連接器", "連接器", None), "chassis": ("機殼／滑軌", "機殼滑軌", None),
            "server": ("AI 伺服器", "伺服器組裝", None), "cloud": ("雲端大廠", "雲端大廠", None), "sox": ("費半", "", None),
            "robot": ("機器人", "", "機器人"), "security": ("資安", "", "資安"), "leo": ("低軌衛星", "", "低軌衛星"), "drone": ("無人機", "", "無人機")}
THEME = ("robot", "security", "leo", "drone")  # 不在 AI 伺服器供應鏈上的題材，產業頁分開放
OLD = {"族群追蹤": "groups/", "半導體": "industry/semi/", "記憶體": "industry/memory/", "abf載板與pcb": "industry/pcb/",
       "費半": "industry/sox/", "ai伺服器": "industry/server/", "ai伺服器/散熱": "industry/cooling/", "ai伺服器/電源": "industry/power/",
       "ai伺服器/光通訊": "industry/optical/", "產業地圖": "map/", "參考資料/名詞小辭典": "glossary/", "參考資料/重要日子": "calendar/", "參考資料": "chips/", "": ""}
NAV = [("", "首頁"), ("groups/", "熱度"), ("industry/", "產業"), ("chips/", "課程"), ("calendar/", "工具")]
TABS = {"industry/": [("industry/", "產業列表"), ("map/", "產業地圖")], "chips/": [("chips/", "晶片課"), ("trade/", "交易課")],
        "calendar/": [("calendar/", "重要日子"), ("glossary/", "名詞")]}  # 選單點進去後，同一組的頁面
TIERS = [("a", "目前最熱", "分數 0.45 以上，而且 5 天、20 天都贏"), ("b", "偏熱", "分數 0.10～0.45，而且 5 天、20 天都贏"), ("c", "普通", "分數在中間，或 5 天和 20 天一贏一輸"), ("d", "目前最冷", "分數低於 −0.35，而且 5 天、20 天都輸")]
REPORT = "https://github.com/chs1027/mark-industry-notes/blob/main/backtest/v2/REPORT.md"
STAGE_HOW = [("上漲中", "站上 20 日和 60 日均線"), ("漲多", "站上兩條均線，而且比 60 日均線高 20% 以上"), ("反彈中", "站上 20 日均線，但還在 60 日均線下面"),
             ("回檔中", "跌破 20 日均線，但還在 60 日均線上面"), ("下跌中", "兩條均線都在上面壓著")]


# ---------- 讀文件 ----------
def text(el):
    return re.sub(r"\s+", " ", el.get_text()).strip()


def load(name):
    """回傳 (副標題, [(標題, [元素…])…])"""
    soup = BeautifulSoup((ROOT / f"data/docs/{name}.html").read_text("utf-8"), "html.parser")
    for a in soup("a"):  # 舊網站的連結換成新網站的頁面
        m = re.match(r"https://sites\.google\.com/view/mark-industry-notes/?([^?#]*)", a["href"])
        if m:
            a["href"] = "{R}" + OLD.get(unquote(m[1]).strip("/"), "")
    sub, secs = "", [("", [])]
    for el in soup.find_all(["h1", "h2", "h3", "p", "table"]):
        if "subtitle" in el.get("class", []):
            sub = text(el)
        elif el.name == "h2":
            secs.append((text(el), []))
        elif el.name == "table" or len(text(el)) > 1:
            secs[-1][1].append(el)
    return sub, [s for s in secs if s[0] or s[1]]


def day(s):
    m = re.search(r"(\d{4})/(\d{1,2})/(\d{1,2})", s)
    return "%s-%02d-%02d" % (m[1], int(m[2]), int(m[3])) if m else ""


def md(iso):
    return "%d/%d" % (int(iso[5:7]), int(iso[8:]))


def soft(s):
    return esc(s).replace("／", "／<wbr>").replace("：", "：<wbr>")


def inner(el):
    return re.sub(r"^((?:<b>)?)・", r"\1", el.decode_contents().strip())


def slug(name):
    return quote(name, safe="")


# ---------- 共用版型 ----------
def page(path, title, desc, body, head="", sources="", updated=""):
    root = "../" * path.count("/")
    group = next((h for h, t in TABS.items() if any(path == x for x, _ in t)), "")
    cur = group or next((h for h, _ in reversed(NAV) if h and path.startswith(h)), "")
    if group:
        head = ('<nav class=tabs aria-label="同一組的頁面">' + "".join(f'<a href="{{R}}{h}"{" aria-current=page" if h == path else ""}>{t}</a>' for h, t in TABS[group]) + "</nav>") + head
    nav = "".join(f'<a href="{{R}}{h}"{" aria-current=page" if h == cur else ""}>{t}</a>' for h, t in NAV)
    full = title if path == "" else f"{title}｜Mark 的產業觀察"
    src = f'<details class=src><summary>🔗 資料來源</summary><ul>{sources}</ul></details>' if sources else ""
    doc = LAYOUT
    for k, v in dict(FULL=esc(full), DESC=esc(desc), URL=SITE + path, SITE=SITE, GA=GA, VER=VER, NAV=nav, HEAD=head, BODY=body,
                     SRC=src, UPDATED=esc(updated)).items():
        doc = doc.replace("{" + k + "}", v)
    out = ROOT / "site" / path / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    # 負號統一用「−」，只改看得到的文字
    doc = "".join(x if x.startswith("<") else re.sub(r"(?<![\w.%\-/])-(?=\d)", "−", x) for x in re.split(r"(<script.*?</script>|<[^>]+>)", doc, flags=re.S))
    out.write_text(doc.replace("{R}", root or "./"), "utf-8")


def top(title, note):
    return f"<div class=top><h1>{title}</h1><p>{note}</p></div>"


def links(els):
    return "".join(f"<li>{inner(e)}</li>" for e in els if e.find("a"))


# ---------- 產業熱度（價格算出來的）；文件裡的「熱度 🔥」是多少人在關注，網站上叫「關注度」 ----------
def read_groups():
    sub, secs = load("groups")
    d = dict(date=day(sub), groups=[], watch=[], cards=[], bg=[], rules=[], sources="", headline="")
    for title, els in secs:
        for el in els:
            t = text(el)
            if el.name == "table":
                rows = [r.find_all("td") for r in el.find_all("tr")]
                head = [text(c) for c in rows[0]]
                if head == HEAD:
                    for r in rows[1:]:
                        v = [text(c) for c in r]
                        a = r[0].find("a")
                        d["groups"].append(dict(name=v[0], url=a["href"] if a else "", why=v[1], stocks=v[2], flow=v[3],
                                                heat=v[4].count("🔥"), stage=v[5], risk=v[6], watch=v[7], view=v[8]))
                elif head[:1] == ["族群"]:
                    d["watch"] = [w for w in ([text(c) for c in r] for r in rows[1:]) if w[0] not in ("", "—")]
            elif t.startswith("📌"):
                d["headline"] = t.split("：", 1)[-1]
            elif "盤勢背景" in title:
                d["bg"].append(t)
            elif "族群追蹤表" in title and t[0] in "🔥❄📅" and "：" in t:
                d["cards"].append(t.split("：", 1))
            elif "怎麼看" in title:
                d["rules"].append((el.name, t))
        if "資料來源" in title:
            d["sources"] = links(els)
    bad = [g["name"] or "?" for g in d["groups"] if not (g["name"] and 1 <= g["heat"] <= 3)]
    if not d["date"] or not d["headline"] or len(d["groups"]) < 4 or bad:
        raise SystemExit(f"族群追蹤表格式和預期不同，停止更新：date={d['date']!r} groups={len(d['groups'])} bad={bad}")
    # 強弱和位階是 prices.py 用收盤價算的，不看文件裡寫的
    f = max((ROOT / "data/strength").glob("*.json"))
    d["st"] = json.loads(f.read_text("utf-8"))
    for g in d["groups"]:
        g["st"] = d["st"]["groups"].get(g["name"])
        g["tier"] = g["st"]["tier"] if g["st"] else ""
    rank = lambda g: -(g["st"].get("score", 0) * 100 + g["st"]["ex"] / 1000)
    d["order"] = {k: sorted((g for g in d["groups"] if g["tier"] == k), key=rank) for k, _, _ in TIERS}
    seen = [dict(name=w[0], stocks=w[2].partition("；")[0], st=d["st"]["groups"][w[0]]) for w in d["watch"] if w[0] in d["st"]["groups"]]  # 觀察名單也算
    d["all"] = {k: sorted(d["order"][k] + [g for g in seen if g["st"]["tier"] == k], key=rank) for k, _, _ in TIERS}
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


def pct(v):
    return f'<span class={"pu" if v > 0 else "pd" if v < 0 else "pz"}>{"+" if v > 0 else "−" if v < 0 else ""}{abs(v):.1f}%</span>'


def sign(v):
    return f'{"+" if v > 0 else "−" if v < 0 else ""}{abs(v):.1f}%'


def versus(st):
    return f'5 天 {sign(st["ex"])}<br>20 天 {sign(st.get("ex20", 0))}'


def stocks(s, st):
    out = ""
    for x in filter(None, (p.strip() for p in s.split("、"))):
        m = re.match(r"(★?)\s*(.+?)\s*(\d{4,6})?$", x)
        got = st["stocks"].get(m[3]) if st else None
        out += (f'<li{" class=key" if m[1] else ""}>{"<i>★</i>" if m[1] else ""}{esc(m[2])}'
                f'{f" <b>{m[3]}</b>" if m[3] else ""}{" " + pct(got[1]) if got else ""}</li>')
    return out


def measure(st, base):
    """展開後最上面那行：這個族群的實際數字"""
    side = lambda v, n: f"比 {n} 日均線{'高' if v >= 0 else '低'} {abs(v):.0f}%"
    more = lambda v: f"{'多漲' if v >= 0 else '少漲'} <b>{abs(v):.1f}%</b>"
    n = len(st["stocks"])
    return (f"<p class=nums>跟一般股票比，5 天{more(st['ex'])}，20 天{more(st.get('ex20', 0))}，{n} 檔有 {st.get('win', 0)} 檔贏。"
            f"<span class=pos><b>熱度分數 {st.get('score', 0):+.2f}</b>：扣掉它平常的波動之後，還贏多少。</span>"
            f"<span class=pos><b>{st['stage']}</b>：代表股{side(st['d20'], 20)}、{side(st['d60'], 60)}。</span></p>")


def movers(d, hist):
    """誰變熱、誰變冷：每個有變動的族群一張小長條圖"""
    if len(hist) < 2:
        return ""
    prev, now = hist[-2][1], hist[-1][1]
    ch = sorted(((now[n] - prev[n], n) for n in now if n in prev), key=lambda x: (-x[0], x[1]))
    moved = [c for c in ch if c[0]] + [(None, n) for n in now if n not in prev]
    same = [n for c, n in ch if not c]
    cards = ""
    for c, n in moved:
        label, cls = ("新加入", "up") if c is None else (f"升 {c} 級", "up") if c > 0 else (f"降 {-c} 級", "down")
        vals = [h.get(n) for _, h in hist]
        bars = "".join(f'<i class="{"now" if k == len(vals) - 1 else ""}" style="--v:{v or 0};--k:{k}"><b>{md(hist[k][0])}</b></i>'
                       for k, v in enumerate(vals))
        cards += (f'<li class={cls}><div><strong>{soft(n)}</strong><span>{label}</span></div>'
                  f'<p class=bars role=img aria-label="關注度：{"、".join(f"{md(k)} {h.get(n) or "無資料"}" for k, h in hist)}">{bars}</p></li>')
    tail = f'<p class=same><b>沒變的：</b>{"、".join(map(esc, same))}</p>' if same else ""
    body = f"<ul class=movers>{cards}</ul>" if cards else "<p>這次每個產業的關注度都跟上次一樣。</p>"
    return (f'<section class=block data-seen><h2>👀 誰的關注度變了</h2><p class=note>{md(hist[-1][0])} 跟 {md(hist[-2][0])} 比。'
            f"關注度是新聞和市場討論得多不多，不是漲跌。長條越高越多人關注，最高 3 級。</p>{body}{tail}</section>")


def lots(v):
    n = abs(v)
    return "沒有買賣" if not n else f'{"買" if v > 0 else "賣"}超 {f"{n / 10000:.1f} 萬" if n >= 10000 else f"{n:,}"} 張'


def flow(g, st):
    """★ 指標股的外資、投信 5 天買賣超；還沒抓到就用文件寫的"""
    inst = (g["st"] or {}).get("inst")
    if not inst:
        return f"<dd>{'官方資料這次沒抓到，下次更新再補。' if g['flow'].strip() == '看網站' else esc(g['flow'])}</dd>"
    names = {m[2]: m[1] for m in re.finditer(r"([^、★\s][^、★]*?)\s*(\d{4})", g["stocks"])}
    return f"<dd>{md(st['since'])}～{md(st['date'])} 合計：" + "；".join(
        f"{esc(names.get(c, c))} 外資{lots(a)}、投信{lots(t)}" for c, (a, t) in inst.items()) + "。</dd>"


def groups_page(d, hist):
    prev, st = (hist[-2][1] if len(hist) > 1 else {}), d["st"]
    def panel(g):
        p = prev.get(g["name"])
        mv = "新加入" if p is None else "比上次高" if g["heat"] > p else "比上次低" if g["heat"] < p else "跟上次一樣"
        view = f'<div class=view><h4>Mark 的看法</h4><p>{esc(g["view"])}</p></div>' if g["view"] else ""
        url = g["url"] or next((f"{{R}}industry/{k}/" for k, v in INDUSTRY.items() if v[2] and v[2] in g["name"]), "")
        more = f'<p class=more><a href="{esc(url)}">看這個產業的詳細頁</a></p>' if url else ""
        return ((measure(g["st"], st["base"]) if g["st"] else "") + f'<ul class=stk>{stocks(g["stocks"], g["st"])}</ul>{margin_box(g["stocks"])}{view}<dl>'
                f'<div><dt>為什麼受關注 {"👀" * g["heat"]}</dt><dd>{esc(g["why"])}（關注度{mv}）</dd></div>'
                f'<div><dt>法人動向</dt>{flow(g, st)}</div><div><dt>風險</dt><dd>{esc(g["risk"])}</dd></div>'
                f'<div><dt>觀察重點</dt><dd>{esc(g["watch"])}</dd></div></dl><p class=note>文字整理到 {md(d["date"])}。</p>{more}')
    items = {k: [(g["name"], f'{versus(g["st"])}<br>{g["st"]["stage"]}', panel(g)) for g in d["order"][k]] for k, _, _ in TIERS}
    for w in d["watch"]:  # 觀察名單：有代表股就一起算
        s_ = st["groups"].get(w[0])
        if s_:
            codes, _, why = w[2].partition("；")
            items[s_["tier"]].append((w[0], f'{versus(s_)}<br>觀察名單', measure(s_, st["base"]) +
                                      f"<ul class=stk>{stocks(codes, s_)}</ul>{margin_box(codes)}<p>{esc(why.replace("熱度", "關注度").replace("🔥", "👀"))}</p><p class=note>{esc(w[1])} 移到觀察名單。</p>"))
    late = [(g["name"], "還沒算出來", panel(g)) for g in d["groups"] if not g["st"]]
    board, n = "", 0
    for k, label in [(k, v) for k, v, _ in TIERS] + ([("d", "還沒算")] if late else []):
        tiles = panels = ""
        for name, sub, body in late if label == "還沒算" else items[k]:
            tiles += (f'<button class=tile style="--i:{n}" aria-expanded=false aria-controls=g{n}>'
                      f"<span>{soft(name)}</span><small>{sub}</small></button>")
            panels += f"<article class=panel id=g{n}><h3>{esc(name)}</h3>{body}</article>"
            n += 1
        board += (f'<section class="tier {k}" aria-label="{label}"><h2>{label}</h2><div class=tiles>{tiles or "<p class=none>這次沒有</p>"}</div>'
                  f"<div class=panels>{panels}</div></section>")
    word = lambda t: t.replace("❄️ 降溫最多", "❄️ 關注降最多").replace("🔥 最熱", "👀 最多人關注").replace("🔥", "👀").replace("降溫", "關注度下降")
    pts = "".join(f"<p><b>{esc(word(a))}</b>：{esc(word(b))}</p>" for a, b in d["cards"])
    bg = "".join(f"<p>{esc(s.strip())}。</p>" for p in d["bg"] for s in p.rstrip("。").split("。") if s.strip())
    how = ("<h3>產業熱度怎麼算</h3>"
           "<p><b>第一步，贏多少</b>：代表股的漲幅，減掉一般股票的漲幅。平常就跟大盤連動大的股票，要多減一點。5 天和 20 天各算一次。</p>"
           "<p><b>第二步，扣掉波動</b>：除以這檔股票平常的波動。平常一天跳 4% 的股票，漲 5% 不稀奇；平常一天只動 1% 的，漲 5% 就很強。這樣比才公平。</p>"
           "<p><b>第三步，合起來</b>：5 天和 20 天各佔一半，取代表股排在中間那檔，再取最近 3 天平均，避免一天就翻來翻去。</p>" +
           "".join(f"<p><b>{label}</b>：{t}</p>" for _, label, t in TIERS) +
           f"<p><b>一般股票</b>：每天平均成交 1 億元以上、股價 10 元以上的上市櫃股票，目前 {st['pool']} 檔，取漲跌排在中間那檔。它和加權指數不一樣，加權指數受台積電影響很大。</p>"
           f'<p>這套規則是用 2021 到 2026 年的資料，從 6 套裡比出來的。<a href="{REPORT}">看規則、公式和回測結果</a></p>'
           "<h3>位階</h3><p>看代表股離均線多遠。</p>" + "".join(f"<p><b>{a}</b>：{b}</p>" for a, b in STAGE_HOW))
    keep = True
    for k, t in d["rules"]:  # 文件裡只拿「熱度 🔥」的說明，網站上叫關注度
        keep = "熱度" in t if k == "h3" else keep
        t = t.replace("熱度", "關注度").replace("🔥", "👀")
        how += (f"<h3>{esc(t)}</h3>" if k == "h3" else f"<p>{esc(t)}</p>") if keep else ""
    body = (board + f'<p class=note>這是現在的熱度，<a href="{REPORT}">看規則和回測結果</a>。不是投資建議。</p>' + movers(d, hist) +
            f"<div class=folds><details><summary>📌 {md(d['date'])} 的重點與盤勢</summary><p><b>一句話</b>：{esc(d['headline'])}</p>{pts}{bg}</details>"
            f"<details><summary>📏 產業熱度怎麼算</summary>{how}</details></div>")
    page("groups/", "產業熱度", "、".join(g["name"] for g in d["order"]["a"] + d["order"]["b"]) + " 目前比一般股票熱。點一格看原因。", body,
         top("現在哪個產業最熱", f"{md(st['date'])} 收盤。數字是比一般股票多漲或少漲幾 %，點一格看原因。"),
         d["sources"], f"股價到 {st['date'].replace('-', '/')} 收盤，來源是證交所和櫃買中心。")


def tier_of(d, key):
    """用關鍵字找族群，回傳 (名稱, 層級代號, 層級名稱)"""
    if key:
        label = {k: v for k, v, _ in TIERS}
        for g in d["groups"]:
            if key in g["name"] and g["tier"]:
                return g["name"], g["tier"], label[g["tier"]]
    return None


# ---------- 產業頁 ----------
NUM = re.compile(r"(?<![\d/])([+-]?\d[\d,.]*(?:[–～-]\d[\d,.]*%?)?\s*(?:%|兆元|億美元|億元|美元|億個|萬個|元|倍)|(?<![\d/])[+-]?\d[\d,.]*%)")


def numbers(h):
    return "".join(p if p.startswith("<") else NUM.sub(r"<em>\1</em>", p) for p in re.split(r"(<[^>]+>)", h))


def chain(cur):
    out = ""
    for k, (name, short, _) in INDUSTRY.items():
        if short:
            out += f'<li{" class=next" if k in ("memory", "server") else ""}><a href="{{R}}industry/{k}/"{" aria-current=page" if k == cur else ""}>{soft(short)}</a></li>'
    return f'<nav class=chain aria-label="AI 供應鏈"><ol>{out}</ol></nav>'


MARGIN_HOW = {"資增價跌": "股價跌、融資還在加，表示有人借錢買進，但股價沒有跟著漲。這只是描述現在，不代表接下來會漲或會跌。",
              "融資過熱": "融資增加很快、股價也在漲。這只是描述現在，不代表接下來會漲或會跌。"}


def margin():
    """融資提醒 {代號: {date, m20, p20, flag}}，由 margin.py 產生，和產業熱度無關。資料太舊就不顯示"""
    f = ROOT / "data/margin.json"
    if not f.exists():
        return {}
    d = json.loads(f.read_text("utf-8")); g = ROOT / "data/daily.json"
    recent = [x["date"] for x in json.loads(g.read_text("utf-8"))][-3:] if g.exists() else [d["date"]]
    return d["v"] if d["date"] >= recent[0] else {}  # 融資晚上才公布，慢股價一天是正常的


def margin_nums(x):
    return f'<span>融資 <b>{sign(x["m20"])}</b></span><span>股價 <b>{sign(x["p20"])}</b></span>'


def margin_card(x):
    """公司卡片裡的一小塊"""
    return f'<p class=mg><em>{x["flag"]}</em><small>{md(x["date"])}</small>{margin_nums(x)}</p>' if x else ""


def margin_box(s):
    """產業熱度面板裡：同一種標記放一起，日期和說明只寫一次"""
    mg = margin(); got = [(n, mg[c]) for n, c in re.findall(r"★?\s*([^、★\d]+?)\s*(\d{4})", s) if c in mg]
    out = ""
    for k, how in MARGIN_HOW.items():
        li = "".join(f'<li><strong>{esc(n)}</strong>{margin_nums(x)}</li>' for n, x in got if x["flag"] == k)
        if li:
            day = next(x["date"] for _, x in got if x["flag"] == k)
            out += f'<div><h4><em>{k}</em><small>20 個交易日的變化，資料到 {md(day)}，來自 FinMind</small></h4><ul>{li}</ul><p>{how}</p></div>'
    return f"<section class=mgbox aria-label=融資提醒>{out}</section>" if out else ""


def worth(v):
    """本益比那一行。v 是 [本益比, 股價淨值比]，虧損的公司沒有本益比"""
    if not v:
        return ""
    a = f"本益比 <b>{v[0]:,.1f}</b> 倍" if v[0] else "近四季虧損，沒有本益比"
    return f'<div class=yoy>{a}{f"，股價淨值比 {v[1]:.1f}" if v[1] else ""}</div>'


def revenue_block(codes):
    """每家公司近 13 個月的月營收長條圖，資料來自公開資訊觀測站"""
    f = ROOT / "data/revenue.json"
    cos = json.loads(f.read_text("utf-8"))["cos"] if f.exists() else {}
    f = ROOT / "data/pe.json"
    pe = json.loads(f.read_text("utf-8")) if f.exists() else {"date": "", "v": {}}
    mg = margin(); shown = {mg[c]["flag"] for c in codes if c in mg and len(cos.get(c, {}).get("m", {})) >= 3}
    how = "".join(f"<p><em>{k}</em>{v}</p>" for k, v in MARGIN_HOW.items() if k in shown)
    how = f'<div class=mghow>{how}<p>連續 2 個交易日都符合才會標。融資和股價都是跟 20 個交易日前比，股價已扣掉除息。融資資料來自 FinMind。</p></div>' if how else ""
    li, newest = "", max((max(cos[c]["m"]) for c in codes if c in cos and cos[c]["m"]), default="")
    for c in codes:
        m = cos.get(c, {}).get("m", {})
        if len(m) < 3:
            continue
        ks = sorted(m)[-13:]; big = max(m[x][0] for x in ks) or 1; last = ks[-1]; v, y = m[last]
        e = v / 1e5
        val = f"{e / 1e4:.2f} 兆元" if e >= 1e4 else f"{e:,.0f} 億元" if e >= 1000 else f"{e:,.1f} 億元" if e >= 10 else f"{e:.2f} 億元"
        top = len(ks) == 13 and v == big
        bars = "".join(f'<i class="{"now" if x == last else ""}" style="--v:{m[x][0] / big:.3f};--k:{i}" title="{x.replace("-", "/")}：{m[x][0] / 1e5:,.2f} 億元"></i>' for i, x in enumerate(ks))
        li += (f'<li data-seen><div><strong>{esc(cos[c]["name"])} <b>{c}</b></strong><span>{int(last[5:])} 月 {val}</span>'
               f'<div class=yoy>年增率 {pct(y) if y is not None else "—"}{"，近 13 個月最高" if top else ""}</div>{worth(pe["v"].get(c))}{margin_card(mg.get(c))}</div>'
               f'<p class=rev role=img aria-label="近 {len(ks)} 個月營收，最高 {big / 1e5:,.1f} 億元">{bars}</p>'
               f'<small><b>{ks[0][2:].replace("-", "/")}</b><b>{last[2:].replace("-", "/")}</b></small></li>')
    return (f'<section class=block><h2>📈 營收和本益比</h2><p class=note>月營收到 {newest.replace("-", " 年 ")} 月{f"，本益比到 {md(pe['date'])}" if pe["date"] else ""}，來自公開資訊觀測站、證交所和櫃買中心。'
            f"每家的長條各自比高低，不同公司不能互比。</p><ul class=revs>{li}</ul>{how}</section>") if li else ""


def industry_page(k, d):
    name, _, key = INDUSTRY[k]
    sub, secs = load(k)
    intro = body = src = latest = ""
    nums, codes, first = "", [], ""
    for title, els in secs:
        if "在做什麼" in title or "是什麼" in title:
            intro = "".join(f"<p class=intro>{inner(e)}</p>" for e in els)
        elif "供應鏈的位置" in title:
            continue  # 上方的供應鏈選單就是這一段
        elif "關鍵數字" in title:
            first = text(els[0]).lstrip("・") if els else ""
            nums = f'<section class=block><h2>{esc(title)}</h2><ul class="cells num">' + "".join(
                f"<li>{numbers(inner(e))}</li>" for e in els) + "</ul></section>"
        elif "重點公司" in title:
            li = ""
            codes = list(dict.fromkeys(re.findall(r"（(\d{4})）", " ".join(text(e) for e in els))))
            for e in els:
                a, _, b = text(e).lstrip("・").partition("：")
                a = re.sub(r"（(\d{4,6})）", r" <b>\1</b>", soft(a))
                li += f"<li><strong>{a}</strong><p>{esc(b)}</p></li>"
            body += f'<section class=block><h2>{esc(title)}</h2><ul class="cells co">{li}</ul></section>'
        elif "最新動態" in title:
            weeks = []
            for e in els:
                if e.name == "h3":
                    weeks.append((text(e), []))
                elif weeks:
                    weeks[-1][1].append(e)
            if weeks:
                latest = text(weeks[0][1][0]).lstrip("・") if weeks[0][1] else ""
                body += f"<section class=block><h2>{esc(title)}</h2>"
                for i, (w, ls) in enumerate(weeks):
                    ul = "<ul class=news>" + "".join(f"<li>{numbers(inner(x))}</li>" for x in ls) + "</ul>"
                    w = esc(re.sub(r"^\d{4}/", "", w))
                    body += f"<h3 class=week>{w}</h3>{ul}" if i == 0 else f"<details><summary>{w}</summary>{ul}</details>"
                body += "</section>"
        elif "風險" in title:
            body += f'<section class=block><h2>{esc(title)}</h2><ul class="news risk">' + "".join(
                f"<li>{inner(e)}</li>" for e in els) + "</ul></section>"
        elif "資料來源" in title:
            src = links(els)
        else:
            li = ""
            for e in els:
                h = re.sub(r"（看「[^」]+」頁）|（本頁）", "", text(e).lstrip("・"))
                a, _, b = h.partition("：")
                li += f"<li><strong>{esc(a)}</strong><p>{esc(b)}</p></li>"
            body += f'<section class=block><h2>{esc(title)}</h2><ul class="cells co">{li}</ul></section>'
    if not nums or not intro:
        raise SystemExit(f"{name} 的文件缺少必要段落，停止更新")
    t = tier_of(d, key)
    badge = (f'<a class="badge {t[1]}" href="{{R}}groups/#{slug(t[0])}">產業熱度：<b>{t[2]}</b></a>') if t else ""
    page(f"industry/{k}/", name, re.sub("<[^>]+>", "", intro)[:90], nums + revenue_block(codes) + body,
         ("" if k in THEME else chain(k)) + f"<div class=top><h1>{esc(name)}</h1>{badge}</div>{intro}", src, "最後更新 " + day(sub).replace("-", "/") + "。")
    return re.sub("<[^>]+>", "", intro), first


def industry_index(info, d):
    li = ""
    for k, (name, _, key) in INDUSTRY.items():
        t = tier_of(d, key)
        li += (f'<li><a class="card {t[1] if t else ""}" href="{{R}}industry/{k}/"><strong>{soft(name)}</strong>'
               f'{f"<span>{t[2]}</span>" if t else ""}<p>{esc(info.get(k, ("", ""))[1])}</p></a></li>')
    body = f'<ul class="cards three">{li}</ul>'
    days = [day(load(k)[0]) for k in INDUSTRY if k in info] or [""]  # 頁尾寫最近更新的那一頁的日期
    page("industry/", "產業", f"從 IC 設計、記憶體、散熱到雲端大廠，再加機器人、資安、低軌衛星、無人機，共 {len(INDUSTRY)} 個產業，每週六更新。",
         body, top(f"{len(INDUSTRY)} 個產業", "每格是一個關鍵數字，點進去看營收、本益比、公司和風險。"), "", "最後更新 " + max(days).replace("-", "/") + "。")


# ---------- 產業地圖 ----------
def map_page(d):
    body = ""
    for s in json.loads((ROOT / "map.json").read_text("utf-8"))["steps"]:
        li = ""
        for b in s["boxes"]:
            key = {"PCB／載板": "載板", "記憶體": "記憶體", "AI 電源／散熱": "散熱", "光通訊／矽光子": "光通訊"}.get(b["group"])
            t = tier_of(d, key)
            it = "".join(f"<p>{esc(a)} <b>{c}</b>{f' <small>{esc(n)}</small>' if n else ''}</p>" for a, c, n in b["items"])
            to = {"IC 設計／ASIC": "asic", "晶圓代工": "semi", "先進封裝／測試": "osat", "被動元件（MLCC）": "passive", "連接器": "connector",
                  "機殼／滑軌": "chassis", "AI 伺服器組裝（ODM）": "server", "雲端資料中心（客戶）": "cloud"}.get(b["title"])
            href = f"{{R}}groups/#{slug(t[0])}" if t else f"{{R}}industry/{to}/" if to else "{R}groups/"
            li += (f'<li><a class="card {t[1] if t else ""}" href="{href}"><strong>{soft(b["title"])}</strong>'
                   f'{f"<span>{t[2]}</span>" if t else ""}<p class=ds>{esc(b["desc"])}</p><div class=it>{it}</div></a></li>')
        body += (f'<section class="block step"><h2>{esc(s["title"])}</h2>{f"<p class=note>{esc(s["note"])}</p>" if s["note"] else ""}'
                 f'<ul class="cards three">{li}</ul></section>')
    key = "".join(f'<span class="card {k}">{v}</span>' for k, v, _ in TIERS)
    body += "<p class=note>數字是台股代號，每格只列代表公司，不是全部；同一家公司可能出現在不只一格。</p>"
    page("map/", "AI 供應鏈產業地圖", "一台 AI 伺服器從晶片到雲端，台灣公司在哪些環節，現在哪一段最熱。", body,
         top("AI 供應鏈產業地圖", "顏色是目前的產業熱度，有顏色的點進去看原因，其他的看產業頁。") + f"<p class=legend>{key}<span class=card>沒有追蹤</span></p>")


# ---------- 重要日子、名詞 ----------
def calendar_events():
    sub, secs = load("calendar")
    ev = []
    for title, els in secs:
        y = re.search(r"(\d{4}) ?年", title)
        for e in els if y else []:
            when, _, what = text(e).lstrip("・").partition("：")
            ds = ["%s-%02d-%02d" % (y[1], int(a), int(b)) for a, b in re.findall(r"(?:^|、)(\d{1,2})/(\d{1,2})", when)]
            ev.append((when, what, ds))
    return sub, secs, ev


def calendar_page():
    sub, secs, ev = calendar_events()
    body = src = ""
    for title, els in secs:
        if "資料來源" in title:
            src = links(els)
            continue
        li = ""
        for e in els:
            when, sep, what = text(e).lstrip("・").partition("：")
            ds = next((x[2] for x in ev if x[0] == when and x[1] == what), [])
            li += (f'<li data-d="{",".join(ds)}"><strong>{esc(when if sep else "")}</strong><p>{esc(what or when)}</p><span class=left></span></li>')
        body += f"<section class=block><h2>{esc(title)}</h2><ul class=dates>{li}</ul></section>"
    if not any(x[2] for x in ev):
        raise SystemExit("重要日子的文件讀不到日期，停止更新")
    page("calendar/", "重要日子", "台積電法說會、聯準會利率會議、台股休市日，看還有幾天。", '<div id=next hidden></div>' + body,
         top("重要日子", "日期以官方公告為準。"), src, "最後更新 " + day(sub).replace("-", "/") + "。")


def glossary_page():
    sub, secs = load("glossary")
    chips = body = ""
    for i, (title, els) in enumerate(secs):
        t = re.sub(r"^\W+", "", title)
        chips += f"<a href=#s{i}>{esc(t)}</a>"
        li = ""
        for e in els:
            a, _, b = text(e).lstrip("・").partition("：")
            li += f"<div><dt>{soft(a)}</dt><dd>{esc(b)}</dd></div>"
        body += f"<section class=block id=s{i}><h2>{esc(title)}</h2><dl class=terms>{li}</dl></section>"
    find = ('<div class=find><label for=q>找名詞</label><input id=q type=search placeholder="例如 CoWoS、除息" autocomplete=off>'
            '<p id=qn aria-live=polite></p></div>')
    page("glossary/", "名詞小辭典", "看不懂的財經和半導體名詞，用白話解釋。", body,
         top("名詞小辭典", "看不懂的詞來這裡查。") + find + f"<nav class=chips aria-label=分類>{chips}</nav>")


# ---------- 課程（PDF 在 site/chips/pdf/ 和 site/trade/pdf/，數字是單課，all 是完整版） ----------
LESSONS = [("矽晶圓", "做出超純、超平的矽圓片", 3), ("光罩", "把電路圖做成「底片」", 4), ("氧化與薄膜沉積", "在晶圓上鋪一層層材料", 4),
           ("光阻", "塗上感光的化學品", 4), ("微影", "用光把電路圖投影上去", 4), ("蝕刻", "照圖案把材料刻掉", 4),
           ("離子植入與退火", "改變矽的導電性", 4), ("清洗", "去除每一步的殘留", 3), ("CMP 研磨", "把表面磨到原子級平整", 3),
           ("電晶體結構", "「開關」本身的設計", 4), ("金屬連線", "蓋城市的道路", 4), ("量測與檢測", "每一步都要檢查有沒有做對", 3),
           ("晶圓測試與良率", "挑出好的晶片", 4), ("切割與薄化", "切成一顆顆晶片", 3), ("傳統封裝", "裝外殼、接電路", 3),
           ("先進封裝", "把多顆晶片組合在一起", 5)]


TRADE = [("風險控制", "先決定看錯時最多賠多少，再決定買幾股", 3), ("停損與停利", "買進之前，就先寫好在哪裡賣", 3), ("心理與日誌", "把「知道卻做不到」變成看得見", 3),
         ("K 線", "一天裡買賣雙方誰贏", 3), ("成交量", "量大只代表熱鬧，不等於會漲", 2), ("均線", "看趨勢方向，不能預測轉折", 2),
         ("支撐與壓力", "突破之後能不能站穩，比突破重要", 3), ("三大法人", "看連續幾天、占成交量多少", 2), ("融資與當沖比", "籌碼在誰手上", 3),
         ("營收與財報", "營收成長而且創新高，最站得住腳", 3), ("族群與題材", "先判斷現在是第幾個階段", 2), ("交易系統", "把前面 11 課變成固定的規則", 3)]


def course_page(path, title, desc, note, lessons, full, extra=None):
    """課程頁：最上面是完整版，下面一課一格。PDF 放在 site/<path>pdf/。"""
    def card(f, name, tag, say, cls="card", wide=False, label=""):
        if not (ROOT / "site" / path / "pdf" / f).exists():
            raise SystemExit(f"{title} 缺少 {f}")
        return (f'<li{" class=wide" if wide else ""}><a class="{cls}" href="pdf/{f}" target=_blank rel=noopener{label}><strong>{soft(name)}</strong>'
                f'<span>{tag}</span><p>{esc(say)}</p></a></li>')
    li = card("all.pdf", "完整版", full[0], full[1], "card lead", True)
    for i, (t, say, n) in enumerate(lessons, 1):
        li += card(f"{i:02d}.pdf", t, f"{i:02d}", say, label=f' aria-label="第 {i} 課 {t}，PDF {n} 頁"')
    if extra:
        li += card(*extra, wide=True)
    page(path, title, desc, f'<ul class="cards course">{li}</ul>', top(title, note))


def courses():
    course_page("chips/", "晶片製造 16 堂課", "從矽晶圓到先進封裝，用生活比喻看懂晶片怎麼做，還有每一段有哪些公司。",
                "從矽晶圓到先進封裝。點一格，開那一課的 PDF。", LESSONS, ("65 頁", "16 課加上學習地圖、推薦影片和資料來源，想從頭讀就開這份。"))
    course_page("trade/", "台股波段交易入門", "12 堂課，從不賠大錢開始：風控、技術面、籌碼面、營收和題材，附練習題和台股統計。",
                "12 堂課，從不賠大錢開始。點一格，開那一課的 PDF。", TRADE, ("39 頁", "12 課加上練習題解答、名詞速查和統計方法，想從頭讀就開這份。"),
                ("appendix.pdf", "附錄", "4 頁", "練習題解答、名詞速查、統計方法與資料來源。"))


# ---------- 首頁 ----------
def tone(v, main=False):
    """漲跌幅 → 顏色深淺。接近 0 用灰色，漲跌越多越深"""
    if abs(v) < (.2 if main else .5):
        return "flat"
    a = abs(v) * (1.6 if main else 1)
    return ("up" if v > 0 else "down") + (" l3" if a >= 5 else " l2" if a >= 2 else " l1")


ARROW = {"↑": ("up", "上漲"), "→": ("flat", "持平"), "↓": ("down", "下跌")}


def arrow(v):
    return "↑" if v > 0 else "↓" if v < 0 else "→"


def closing(name, now):
    """收盤後首頁每一格的說明，全部由收盤價算"""
    if name == "大盤":
        c = now.get("close")
        return f"加權指數收 {c[0]:,.2f} 點，{'漲' if c[1] >= 0 else '跌'} {abs(c[1]):,.2f} 點。" if c else ""
    f = ROOT / "data/revenue.json"
    cos = json.loads(f.read_text("utf-8"))["cos"] if f.exists() else {}
    st = sorted(((v, cos.get(c, {}).get("name", c)) for c, v in now["stk"].get(name, {}).items()), reverse=True)
    say = lambda x: f"{x[1]}\u00a0{x[0]:+.1f}%" if x[0] else f"{x[1]}平盤"
    return f"最好的是{say(st[0])}，最差的是{say(st[-1])}。" if len(st) > 1 else ""


def code_pages():
    """股票代號 → 有介紹這家公司的產業頁"""
    out = {}
    for k in INDUSTRY:
        for title, els in load(k)[1]:
            if "重點公司" in title:
                for i, c in enumerate(re.findall(r"（(\d{4})）", " ".join(text(x) for x in els))):
                    out.setdefault(c, []).append((i, k))
    return out


def tags(g, pages):
    """族群旁邊的 ★ 代表股，點了到介紹它的產業頁"""
    own = [k for k, v in INDUSTRY.items() if v[2] and v[2] in g["name"]]
    out = ""
    for n, c in re.findall(r"★\s*([^、★\d]+?)\s*(\d{4})", g["stocks"])[:2]:
        ks = sorted(pages.get(c, []))  # 同一家公司出現在好幾頁時，先選這個族群的頁，再選排最前面的
        k = next((x for _, x in ks if x in own), ks[0][1] if ks else own[0] if own else "")
        out += f'<a class=tag href="{f"{{R}}industry/{k}/" if k else "{R}groups/#" + slug(g["name"])}">{esc(n)}</a>'
    return out


def breadth(want):
    """首頁「市場寬度」，由 breadth.py 產生，只描述現在。資料日期和首頁收盤日不同就不顯示"""
    f = ROOT / "data/breadth.json"
    if not f.exists():
        return ""
    b = json.loads(f.read_text("utf-8"))
    if b["date"] != want:
        return ""
    say = {"普漲": "七成以上的股票都在自己的 20 日線上，是大家一起強。",
           "過半偏強": "有一半以上的股票站上 20 日線。",
           "少數撐盤": "加權指數在 20 日線上，但一半以上的股票在線下，是少數股票撐著。",
           "過半偏弱": "加權指數在 20 日線下，一半以上的股票也在線下。",
           "普遍偏弱": "加權指數在 20 日線下，七成以上的股票也在線下。"}[b["grade"]]
    past = "、".join(f'{md(h["date"])} {h["pct"]:.0f}%' for h in b["hist"])
    return (f'<section class="block breadth"><h2>📊 市場寬度</h2><p class=note>看是大家都漲，還是少數在撐。{md(b["date"])} 收盤，用證交所、櫃買中心收盤價計算。</p>'
            f'<p class=bnum><em>{b["grade"]}</em><b>{b["pct"]:.0f}%</b> 的股票站上 20 日線（{b["n"]} 檔裡有 {b["above"]} 檔）</p>'
            f'<div class=bbar aria-hidden=true><i style="width:{b["pct"]:.1f}%"></i></div><p>{say}當天上漲 {b["up"]} 檔、下跌 {b["down"]} 檔。</p>'
            f'<p class=note>最近 5 個交易日：{past}。只算 20 日平均成交 1 億元以上、股價 10 元以上的上市櫃股票。這只說明現在，不預測之後漲跌。</p></section>')


def home(d, info):
    sub, secs = load("daily")
    entries, recap, past = [], None, ""
    f = ROOT / "data/daily.json"
    real_days = json.loads(f.read_text("utf-8")) if f.exists() else []
    real = {md(x["date"]): x["pct"] for x in real_days}
    for title, els in secs:
        if "過去的週回顧" in title:
            past = "".join(f"<h3>{esc(text(e))}</h3>" if e.name == "h3" else f"<p>{e.decode_contents()}</p>" for e in els)
        elif "本週回顧" in title:
            recap = (title, els)
        elif "盤前" in title:
            x = dict(date=day(title), title=title, head="", lines=[], more=[], src="")
            for e in els:
                t = text(e)
                m = re.match(r"(.+?) ?([↑→↓])：(.*)", t)
                if t.startswith("📌"):
                    x["head"] = t.lstrip("📌 ")
                elif t.startswith("來源"):
                    x["src"] = inner(e)
                elif m:
                    x["lines"].append((m[1], m[2], m[3]))
                elif "這週大事" not in t[:8]:  # 大事由程式從「重要日子」抓，不用文件寫的
                    x["more"].append(t.split("：", 1) if "：" in t else ["", t])
            m = re.search(r"(\d{1,2}/\d{1,2}) ?(?:早盤|收|盤)", x["lines"][0][2]) if x["lines"] else None
            if not x["head"] and x["lines"]:  # 文件沒寫重點時，用大盤那行的漲跌幅當標題
                g = re.search(r"[（(]([+＋\-−])?(\d+\.\d+)%", x["lines"][0][2])
                x["head"] = f"台股{'跌' if g[1] in ('-', '−') else '漲'} {g[2]}%" if g else ""
            x["trade"] = m[1] if m else md(x["date"])  # 箭頭說的是哪個交易日
            x["pct"] = real.get(x["trade"], {})  # 有真實漲跌幅就照它，不看文件寫的箭頭
            x["lines"] = [(a, arrow(x["pct"][a]) if a in x["pct"] else ar, t) for a, ar, t in x["lines"]]
            entries.append(x)
    if not entries or len(entries[0]["lines"]) < 4 or not entries[0]["date"]:
        raise SystemExit("每日產業觀察格式和預期不同，停止更新")
    e = entries[0]
    now = real_days[-1] if real_days else {}
    closed = bool(now.get("stk")) and now["date"] >= e["date"] and "大盤" in now["pct"]  # 今天已經收盤，就不再顯示早上寫的前一天
    show = now["pct"] if closed else e["pct"]
    tiles = ""
    for i, (a, ar, t) in enumerate(e["lines"]):
        v = show.get(a)
        if closed:
            t = closing(a, now)
            ar = arrow(v) if v is not None else "→"
        tiles += (f'<li class="mk {ARROW[ar][0] if v is None else tone(v, i == 0)}" style="--i:{i}"><strong>{soft(a)}</strong><span class=ar aria-label="{ARROW[ar][1]}">'
                  f'{ar if v is None else f"{v:+.2f}%" if i == 0 else f"{v:+.1f}%"}</span><p>{esc(t)}</p></li>')
    more = "".join(f"<p><b>{esc(a)}</b>{'：' if a else ''}{esc(b)}</p>" for a, b in e["more"])
    ev = [(ds, a, b) for a, b, ds in calendar_events()[2] if ds]
    week7 = '<p id=week7 hidden><b>📅 7 天內的大事</b>：<span></span></p>'
    if closed:
        v = show["大盤"]
        title = f"台股 {md(now['date'])} {'收漲' if v > 0 else '收跌' if v < 0 else '收平盤'}{f' {abs(v):.2f}%' if v else ''}"
        head = (f"<div class=top><h1>{title}</h1>"
                f"<p><b class=badge>{md(now['date'])} 收盤</b>證交所、櫃買中心收盤價</p></div>")
        body = f"<ul class=market>{tiles}</ul><div class=today>{week7}</div>"
    else:
        title = e["head"] or "台股盤前整理"
        head = (f"<div class=top><h1>{esc(title)}</h1><p><b class=badge>{md(e['date'])} 盤前</b>漲跌是 {e['trade']} 收盤的</p></div>")
        body = f"<ul class=market>{tiles}</ul><div class=today>{week7}{more}<p class=note>{e['src']}</p></div>"
    # 這幾天：全部用收盤價算，大盤一個比例尺，四個產業共用一個
    week, names = "", [a for a, _, _ in e["lines"] if any(a in x["pct"] for x in real_days)]
    top_of = lambda ns: max([abs(x["pct"][a]) for x in real_days for a in ns if a in x["pct"]] or [1]) or 1
    for a in names:
        main = a == "大盤"
        big, cols, way = top_of([a] if main else [n for n in names if n != "大盤"]), "", []
        for k, x in enumerate(real_days):
            v, dt = x["pct"].get(a), md(x["date"])
            c = "none" if v is None else ARROW[arrow(v)][0]
            lab = "" if v is None else f"{v:+.2f}%" if main else f"{v:+.1f}%"
            way.append("" if v is None else arrow(v))
            cols += (f'<li class="d-{c}" style="--h:{max(abs(v or 0) / big, .06):.3f};--k:{k}" aria-label="{dt} {lab or "沒有資料"}"><span><i></i>'
                     f'{f"<b>{lab}</b>" if lab else ""}</span><small>{dt}</small></li>')
        say = "、".join(f"{w} {way.count(z)} 天" for w, z in (("漲", "↑"), ("跌", "↓"), ("持平", "→")) if z in way)
        week += f'<li{" class=main" if main else ""} data-seen><div><strong>{soft(a)}</strong><span>{say}</span></div><ol>{cols}</ol></li>'
    old = "".join(f"<details><summary>{md(x['date'])} 盤前　{esc(x['head'] or '大盤 ' + x['lines'][0][1])}</summary>" + "".join(
        f"<p><b>{esc(a)} {ar}</b>：{esc(t)}</p>" for a, ar, t in x["lines"]) + "".join(
        f"<p><b>{esc(a)}</b>{'：' if a else ''}{esc(b)}</p>" for a, b in x["more"]) + (f"<p class=note>{x['src']}</p>" if x["src"] else "") + "</details>"
        for x in entries[0 if closed else 1:])
    # 族群
    pages = code_pages()
    strip = "".join(f'<li class="card {k}"><b>{label}</b><div>' + ("".join(
        f'<span class=grp><a href="{{R}}groups/#{slug(g["name"])}">{soft(g["name"])}<small>{sign(g["st"]["ex"])}</small></a>{tags(g, pages)}</span>'
        for g in d["all"][k]) or "<i>這次沒有</i>") + "</div></li>" for k, label, _ in TIERS)
    body += breadth(now.get("date"))
    body += (f"<section class=block><h2>🔥 產業熱度</h2><p class=note>{md(d['st']['date'])} 收盤。數字是最近 5 天比一般股票多漲或少漲幾 %，分級另外看 20 天和平常的波動。</p><ul class=strip>{strip}</ul></section>"
             f"<section class=block><h2>📈 這幾天的漲跌</h2><p class=note>紅色往上是漲，綠色往下是跌，長條越長漲跌越多。大盤是加權指數，產業是代表股的平均。</p><ul class=week>{week}</ul>"
             f"<div class=folds>{old}</div></section>")
    if recap:
        dl = ""
        rs = ""
        for x in recap[1]:
            t = text(x)
            if t.startswith("來源"):
                rs = f"<p class=note>{inner(x)}</p>"
            elif "：" in t and "族群追蹤" not in t[:8]:
                if t.startswith("最強"):
                    t = t.replace("最強", "最熱").replace("最弱", "最冷")
                a, b = t.split("：", 1)
                dl += f"<li><strong>{esc(a)}</strong><p>{numbers(esc(b))}</p></li>"
        body += f'<div class=folds><details class=wrap><summary>{esc(recap[0])}</summary><ul class="cells num recap">{dl}</ul>{rs}</details></div>'
    if past:
        body += f"<div class=folds><details><summary>🗂️ 過去的週回顧</summary>{past}</details></div>"
    data = json.dumps([[x, a, b] for ds, a, b in ev for x in ds], ensure_ascii=False).replace("<", "\\u003c")
    body += (f'<section class=block id=soon hidden><h2>📅 接下來的日子</h2><ul class=dates></ul><p class=more><a href="{{R}}calendar/">看全部日子</a></p>'
             f"<script type=application/json>{data}</script></section>")
    page("", "Mark 的產業觀察", title, body, head, "", "最後更新 " + max(day(sub), now.get("date", "")).replace("-", "/") + "。")


LAYOUT = (ROOT / "layout.html").read_text("utf-8")
VER = str(abs(sum(b * (i % 997 + 1) for f in ("style.css", "app.js") for i, b in enumerate((ROOT / "site/assets" / f).read_bytes()))) % 10**8)

PROBLEMS = []


def guard(label, docs, fn):
    """某一頁出錯時，先換回上一次正常的文件再試；還是不行就保留舊網頁。不影響其他頁。"""
    try:
        return fn()
    except (SystemExit, Exception) as err:
        PROBLEMS.append(f"{label}：{err!r}")
        print(f"::warning::{label} 這次的內容有問題，先用上一版：{err!r}")
    for n in docs:
        old = subprocess.run(["git", "show", f"HEAD:data/docs/{n}.html"], cwd=ROOT, capture_output=True)
        if old.returncode == 0:
            (ROOT / f"data/docs/{n}.html").write_bytes(old.stdout)
    try:
        return fn()
    except (SystemExit, Exception) as err:
        print(f"::warning::{label} 上一版也不行，保留舊網頁：{err!r}")


if __name__ == "__main__":
    data = guard("族群追蹤表", ["groups"], read_groups)
    if not data:
        raise SystemExit("族群追蹤表新舊兩版都讀不到，停止更新")
    guard("產業熱度頁", ["groups"], lambda: groups_page(data, history(data)))
    info = {k: guard(f"產業頁 {INDUSTRY[k][0]}", [k], lambda k=k: industry_page(k, data)) for k in INDUSTRY}
    info = {k: v for k, v in info.items() if v}
    guard("產業總覽", [], lambda: industry_index(info, data))
    guard("產業地圖", [], lambda: map_page(data))
    guard("重要日子", ["calendar"], calendar_page)
    guard("名詞", ["glossary"], glossary_page)
    guard("課程", [], courses)
    guard("首頁", ["daily", "calendar"], lambda: home(data, info))
    if PROBLEMS:
        with open(ROOT / "data/failed.txt", "a", encoding="utf-8") as f:
            f.write("\n" + "\n".join(PROBLEMS))
    print("完成：族群資料", data["date"], "，共", len(list((ROOT / "site").rglob("index.html"))), "頁，有問題的", len(PROBLEMS), "頁")
