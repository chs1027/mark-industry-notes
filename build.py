"""用 data/docs/ 裡的內容產生整個網站（site/）。
先跑 fetch.py 抓最新內容，再跑這支。文件格式不對時會報錯停下來，網站保留上一版。"""
import html, json, pathlib, re, subprocess
from urllib.parse import quote, unquote
from bs4 import BeautifulSoup
import heat, prices

ROOT = pathlib.Path(__file__).parent
SITE = "https://chs1027.github.io/mark-industry-notes/"
GA = "G-WC5Y2M69XX"
esc = html.escape
HEAD = ["族群", "為什麼熱", "代表股", "法人動向", "熱度", "位階", "風險", "觀察重點", "Mark 的看法"]
# 代號: (頁面名稱, 供應鏈上的短名, 熱度牆上對應的產業或題材)
INDUSTRY = {"asic": ("IC 設計／ASIC", "IC 設計", "矽智財與客製晶片"), "semi": ("半導體", "晶圓代工", "晶圓代工"), "osat": ("先進封裝／測試", "封裝測試", "封裝測試"),
            "memory": ("記憶體", "記憶體", "記憶體"), "pcb": ("ABF 載板與 PCB", "載板／PCB", "印刷電路板與載板"), "cooling": ("散熱", "散熱", "散熱"),
            "power": ("電源", "電源", "電源供應器"), "optical": ("光通訊", "光通訊", "光通訊與矽光子"), "passive": ("被動元件", "被動元件", "被動元件與石英元件"),
            "connector": ("連接器", "連接器", "連接器、線材與開關"), "chassis": ("機殼／滑軌", "機殼滑軌", "機殼、滑軌與機構件"),
            "server": ("AI 伺服器", "伺服器組裝", "AI 伺服器"), "cloud": ("雲端大廠", "雲端大廠", None), "sox": ("費半", "", None),
            "robot": ("機器人", "", "機器人"), "security": ("資安", "", "資安"), "leo": ("低軌衛星", "", "低軌衛星"), "drone": ("無人機", "", "無人機與軍工")}
PAGE_OF = {v[2]: k for k, v in INDUSTRY.items() if v[2]}  # 熱度牆的名稱 → 詳細頁
# 每週觀察的族群（名稱裡有這個字） → 熱度牆的名稱。找不到的就不顯示標籤
WEEKLY = {"記憶體": ["記憶體"], "光通訊": ["光通訊與矽光子"], "載板": ["印刷電路板與載板"], "電源": ["電源供應器", "散熱"], "網通": ["網通設備"], "面板": ["面板與電子紙"],
          "機器人": ["機器人"], "資安": ["資安"], "低軌衛星": ["低軌衛星"], "無人機": ["無人機與軍工"], "防禦": ["金控與銀行", "貨櫃與散裝航運"]}
THEME = ("robot", "security", "leo", "drone")  # 不在 AI 伺服器供應鏈上的題材，產業頁分開放
OLD = {"族群追蹤": "groups/", "半導體": "industry/semi/", "記憶體": "industry/memory/", "abf載板與pcb": "industry/pcb/",
       "費半": "industry/sox/", "ai伺服器": "industry/server/", "ai伺服器/散熱": "industry/cooling/", "ai伺服器/電源": "industry/power/",
       "ai伺服器/光通訊": "industry/optical/", "產業地圖": "map/", "參考資料/名詞小辭典": "glossary/", "參考資料/重要日子": "calendar/", "參考資料": "chips/", "": ""}
NAV = [("", "首頁"), ("groups/", "熱度"), ("industry/", "產業"), ("chips/", "課程"), ("calendar/", "工具")]
TABS = {"industry/": [("industry/", "產業列表"), ("map/", "產業地圖")], "chips/": [("chips/", "晶片課"), ("trade/", "交易課")],
        "calendar/": [("calendar/", "重要日子"), ("glossary/", "名詞")]}  # 選單點進去後，同一組的頁面
TIERS = [("a", "最熱", "分數 0.45 以上，而且 5 天、20 天都贏"), ("b", "偏熱", "分數 0.10～0.45，而且 5 天、20 天都贏"), ("c", "普通", "分數在中間，或 5 天和 20 天一贏一輸"), ("d", "最冷", "分數低於 −0.35，而且 5 天、20 天都輸")]
NAMES = {k: v for k, v, _ in TIERS}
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
        if re.match(r"https?://[^/]*yahoo\.com/", a["href"]) and "yahoo" not in text(a).lower():  # 連結其實是 Yahoo 轉載的，就寫清楚
            a.append("（Yahoo 轉載）")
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


def spot(name):
    """頁面裡的位置名稱，不能有空格"""
    return re.sub(r"\s", "", name)


# ---------- 共用版型 ----------
def page(path, title, desc, body, head="", sources="", updated="", cls=""):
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
                     SRC=src, UPDATED=esc(updated), CLS=f" class={cls}" if cls else "").items():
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


# ---------- 每週觀察（文件寫的）；文件裡的「熱度 🔥」是多少人在關注，網站上叫「關注度」 ----------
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
    # 位階、法人和代表股的漲跌是 prices.py 算的，不看文件裡寫的
    f = max((ROOT / "data/strength").glob("*.json"))
    d["st"] = json.loads(f.read_text("utf-8"))
    for g in d["groups"]:
        g["st"] = d["st"]["groups"].get(g["name"])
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


def stocks(s, st):
    out = ""
    for x in filter(None, (p.strip() for p in s.split("、"))):
        m = re.match(r"(★?)\s*(.+?)\s*(\d{4,6})?$", x)
        got = st["stocks"].get(m[3]) if st else None
        out += (f'<li{" class=key" if m[1] else ""}>{"<i>★</i>" if m[1] else ""}{esc(m[2])}'
                f'{f" <b>{m[3]}</b>" if m[3] else ""}{" " + pct(got[1]) if got else ""}</li>')
    return out


def stage_line(st):
    """位階：代表股離均線多遠"""
    side = lambda v, n: f"比 {n} 日均線{'高' if v >= 0 else '低'} {abs(v):.0f}%"
    return f"<p class=pos><b>{st['stage']}</b>：代表股{side(st['d20'], 20)}、{side(st['d60'], 60)}。</p>"


def volume(v):
    """買賣超張數，買紅賣綠"""
    n = abs(v); t = f"{n / 10000:.1f} 萬" if n >= 10000 else f"{n:,}"
    return f'<span class={"pu" if v > 0 else "pd" if v < 0 else "pz"}>{"+" if v > 0 else "−" if v < 0 else ""}{t}</span>'


def reps(walls, few=True):
    """每週觀察的代表股：和熱度牆同一組，由程式挑。每組一張小表加位階；還沒有資料就回傳空字串，改用文件寫的"""
    got = [(w, HEAT.get("細節", {}).get(w)) for w in walls]; out = ""
    for w, x in got:
        if not x:
            continue
        rows = "".join(f"<tr><th scope=row>{esc(n)} <b>{c}</b></th><td>{pct(r)}</td>" + ("".join(f"<td>{volume(v)}</td>" for v in io) or "<td>—</td><td>—</td>") + "</tr>"
                       for c, n, r, *io in x["stocks"])
        tell = f"<small>成交夠大的只有 {len(x['stocks'])} 家，所以只算參考</small>" if few and not tag_of(w) else ""
        head = f"<h4>{esc(spot(w)) if len(walls) > 1 else ''}{tell}</h4>" if len(walls) > 1 or tell else ""
        out += (f'<section class=rp>{head}<table><thead><tr><th scope=col>代表股</th><th scope=col>5 天</th><th scope=col>外資</th><th scope=col>投信</th></tr></thead><tbody>{rows}</tbody></table>'
                f"{stage_line(x) if len(x['stocks']) > 2 else ''}</section>")
    return out and f"<div class=rps>{out}</div>" + margin_box("、".join(f"{n} {c}" for _, x in got if x for c, n, *_ in x["stocks"]))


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
    return (f'<section class=block><h2>👀 誰的關注度變了</h2><p class=note>{md(hist[-1][0])} 跟 {md(hist[-2][0])} 比。'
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


# ---------- 熱度牆（heat.py 算好的，這裡只負責畫） ----------
def read_heat():
    """最新一份熱度牆。最新的壞掉就用前一份；一份都沒有就回傳空的，頁面照樣做得出來"""
    for f in sorted((ROOT / "data/heat").glob("*.json"), reverse=True):
        try:
            w = json.loads(f.read_text("utf-8"))
            if w["產業"] and w["題材"]:
                return w
        except (ValueError, KeyError) as err:
            print(f"::warning::{f.name} 讀不到，改用前一份：{err!r}")
    return {}


def read_notes():
    """產業內容.json：{名稱: {"做", "影響", "數據", "公司", "風險"}}。還沒寫的產業不用放，說明卡就不顯示那一段"""
    f = ROOT / "產業內容.json"
    return json.loads(f.read_text("utf-8"))["內容"] if f.exists() else {}


def tag_of(name):
    """熱度牆上的那一格。沒有排名（公司太少）或沒有對應就回傳 None，不顯示標籤"""
    return next((x for k in ("產業", "題材") for x in HEAT.get(k, []) if x["name"] == name), None) if name else None


def ref_of(name):
    """參考熱度：成交夠大的只有 1 到 4 家，同一個公式算，但不放進名次"""
    return next((x for k in ("參考產業", "參考題材") for x in HEAT.get(k, []) if x["name"] == name), None) if name else None


def mark_of(name):
    """(熱度, 標籤要寫的字, 卡片多加的樣式)。有排名的先用，沒有就用參考熱度"""
    t, x = tag_of(name), ref_of(name)
    return (t, NAMES[t["tier"]], "") if t else (x, "參考：" + NAMES[x["tier"]], " ref") if x else (None, "", "")


def tile_url(name):
    return f"groups/#t-{slug(spot(name))}"


# 兩頭重、中間淺：最熱是金色，偏熱淺金，普通淺藍，最冷深藍。每一級從左邊的顏色走到右邊的顏色，級和級之間跳一段
RAMP = {"a": ("#FFCF5C", "#F3AF37"), "b": ("#FADA96", "#FBE4B4"), "c": ("#DDE6F1", "#C3D2E6"), "d": ("#235080", "#102C4A")}
# 兩種版面：p 手機、d 電腦。fit 是要放得下字的最小寬度；top 是第一排（寬度 %, 高, 字級）；其他每級是（一排最多幾塊, 高, 字級）
VIEWS = {"p": dict(fit=344, top=[(100, 96, 34)], a=(3, 74, 23), b=(3, 60, 18), c=(4, 52, 15), d=(4, 48, 14)),
         "d": dict(fit=960, top=[(40, 124, 40), (30, 124, 34), (30, 124, 34)], a=(5, 92, 25), b=(6, 74, 20), c=(8, 62, 17), d=(8, 56, 16))}


def shades(tier, n):
    """這一級的 n 塊，從 RAMP 左邊到右邊的底色"""
    a, b = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in RAMP[tier])
    return ["#" + "".join(f"{round(x + (y - x) * k / max(n - 1, 1)):02x}" for x, y in zip(a, b)) for k in range(n)]


def paint(rows):
    """每一塊的顏色：{名稱: 底色和字色}"""
    out = {}
    for t in NAMES:
        v = [x for x in rows if x["tier"] == t]
        out.update({x["name"]: f"background:{c};color:{'#0A1F3B' if t in 'abc' else '#fff'}" for x, c in zip(v, shades(t, len(v)))})
    return out


def sizes(names, first, tier, v, room=9e9):
    """一級裡每一塊的（寬度 %, 高 px, 名稱字級），越前面越大。整面牆的第一級，最前面有特別大的位子。room 是上一級最小那塊的面積，不能超過"""
    wide = lambda s: sum(1 if ord(c) > 255 else .3 if c in " ." else .7 for c in s)  # 大約幾個字寬
    most, high, big = v[tier]; out, n = [], len(names)
    if first:
        head = v["top"][:n]
        if len(head) == n == 2 and len(v["top"]) == 3:
            head = [(55, *head[0][1:]), (45, *head[1][1:])]
        elif n == 1:
            head = [(100, *head[0][1:])]
        elif n == 2:  # 手機只有兩塊：一大一小放同一排
            head = [(56, 96, 26), (44, 96, 22)]
        out, n = list(head), n - len(head)
    k = -(-n // most); rows = [n // k] * (k - n % k) + [n // k + 1] * (n % k) if n else []  # 前面的排塊數少（比較寬）
    last = out[-1][0] * out[-1][1] if out else room
    if rows and 100 / rows[0] * high > last * 1.001:  # 塊數太少，撐滿會比前面的還大，所以照原本寬度排，後面留空
        out += [(100 / most, high, big)] * n
    else:
        for i, k in enumerate(rows):
            grow = 14 if first and k < most and i == 0 and 100 / k * (high + 14) <= last else 0
            out += [(100 / k, high + grow, big + grow / 4)] * k
    done = []
    for name, (w, h, f) in zip(names, out):
        f = min(f, (v["fit"] * w / 100 - 19) / wide(name))
        if f < 12:
            raise SystemExit(f"熱度牆的「{name}」放不下，要換短一點的短名")
        done.append((int(w * 100) / 100, h, round(f, 1)))
    return done


def moved(x):
    """跟幾個交易日前比升降幾級，換了級才算"""
    return "abcd".index(x["was"]) - "abcd".index(x["tier"]) if x["was"] else 0


def turns():
    if not HEAT["prev"]:
        return ""
    rows = HEAT["產業"] + HEAT["題材"]
    def side(sgn, mark, label):
        v = sorted((x for x in rows if moved(x) * sgn > 0), key=lambda x: (-abs(moved(x)), -abs(x["score"])))
        return f"<span>{mark} {label} <b>{'、'.join(esc(x['short']) for x in v[:2]) or '沒有'}</b>{f' 等 {len(v)} 個' if len(v) > 2 else ''}</span>"
    return f'<div class=turn>{side(1, "▲", "變熱")}{side(-1, "▼", "變冷")}</div>'


def chart(v):
    W, H, P = 480, 110, 8
    hi = max(max(v), 0); sp = max(hi - min(min(v), 0), 1)
    X, Y = lambda i: P + (W - 2 * P) * i / (len(v) - 1), lambda a: P + (H - 2 * P) * (hi - a) / sp
    pts, z = " ".join(f"{X(i):.1f},{Y(a):.1f}" for i, a in enumerate(v)), Y(0)
    return (f'<svg viewBox="0 0 {W} {H}" aria-hidden=true><polygon points="{X(0):.1f},{z:.1f} {pts} {X(len(v) - 1):.1f},{z:.1f}" fill="{"#F9DFA8" if v[-1] > 0 else "#DDE6F1"}"/>'
            f'<line x1="0" x2="{W}" y1="{z:.1f}" y2="{z:.1f}" stroke="#6F93BF" stroke-width="2" stroke-dasharray="4 5"/>'
            f'<polyline points="{pts}" fill="none" stroke="#0C2A4D" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{X(len(v) - 1):.1f}" cy="{Y(v[-1]):.1f}" r="6" fill="#0C2A4D"/></svg>')


def about(x):
    """說明卡上的文字：在做什麼、什麼會影響它、看什麼數據"""
    return (f"<div class=ab><h5>在做什麼</h5><p>{esc(x['做'])}</p><h5>什麼會影響它</h5><ul>{''.join(f'<li>{esc(v)}</li>' for v in x['影響'])}</ul>"
            f"<h5>看什麼數據</h5><ul>{''.join(f'<li><b>{esc(a)}</b>：{esc(b)}</li>' for a, b in x['數據'])}</ul></div>") if x else ""


def firms(st, x):
    """代表股一家一行，有寫說明的接在後面；再來是沒當上代表股、但說明裡有介紹的公司，和風險"""
    co = x.get("公司", {}); tell = lambda c: "<br>" + esc(co[c]["說明"]) + ("（待確認）" if co[c]["待確認"] else "") if c in co else ""
    now = {c for c, _, _ in st["stocks"]}
    li = "".join(f"<li><b>{esc(n)}</b> {c} {pct(v)}{tell(c)}</li>" for c, n, v in st["stocks"]) + "".join(f"<li><b>{esc(co[c]['名稱'])}</b> {c}{tell(c)}</li>" for c in co if c not in now)
    src = "、".join(f'<a href="{esc(co[c]["來源"][0]["來源"])}" target=_blank rel=noopener>{esc(co[c]["名稱"])}</a>' for c in co if co[c]["來源"])
    return (f"<ul class=firm>{li}</ul>" + (f"<h5>主要風險</h5><p class=rk>{esc(x['風險'])}</p>" if x.get("風險") else "") +
            (f"<p class=so>公司說明的來源：{src}</p>" if src else ""))


def verdict(st):
    """只看分數會是哪一級；和實際不同時說明原因"""
    t = st["tier"]; raw = next((a for v, a in prices.LEVELS if st["score"] >= v), "d")
    return "" if raw == t else f"分數夠高，但 5 天和 20 天沒有都贏，所以算{NAMES[t]}。" if raw < t else f"分數很低，但 5 天和 20 天沒有都輸，所以算{NAMES[t]}。"


def heat_card(kind, st, no, at, weekly):
    more = lambda v: "多漲" if v >= 0 else "少漲"
    k, s, t, name, x = len(st["stocks"]), st["short"], st["tier"], st["name"], NOTES.get(st["name"], {})
    then = f"，{md(HEAT['prev'])} 是{NAMES[st['was']]}" if moved(st) else ""
    why = verdict(st)
    go = ([f'<a href="{{R}}industry/{page_of(name)}/">看詳細頁</a>'] if page_of(name) else []) + ([f'<a href="#{slug(spot(weekly))}">看每週觀察</a>'] if weekly else [])
    return (f'<article class=hc id=h{no}><div><div class=r><div><h4>{soft(name)}</h4>{f"<p>方塊上寫「{esc(s)}」</p>" if s != name else ""}'
            f"<p>{st['big'] + '類，' if st['big'] else ''}{len(HEAT[kind])} 個{kind}排第 {at}</p><div class=dots>{'<i class=w></i>' * st['win']}{'<i></i>' * (k - st['win'])}</div><p>{k} 檔代表股，{st['win']} 檔贏一般股票</p></div>"
            f"<div><div class=big>{sign(st['ex'])}</div><p>5 天比一般股票{more(st['ex'])}</p></div></div>"
            f"<div class=plot>{chart(st['line'])}<div class=ax><span>20 天前</span><span>虛線是一般股票</span><span>最新 {sign(st['ex20'])}</span></div></div>"
            f"<p class=say>現在是<b>{NAMES[t]}</b>{then}，熱度分數 {'−' if st['score'] < 0 else '+'}{abs(st['score']):.2f}。{why}20 天比一般股票{more(st['ex20'])} {abs(st['ex20']):.1f}%。</p>"
            f"{about(x)}<details class=dt><summary>{'代表公司和風險' if x else '代表公司'}</summary>{firms(st, x)}"
            f"<p>公司後面是它自己 5 天的漲跌。成交夠大的有 {st['enough']} 家，取成交最大的 {k} 家當代表股。"
            f"到 {md(HEAT['base'])} 為止的 20 天，成交夠大的這些公司平均一天共成交 {st['money']:,} 億元。</p></details>"
            f"{f'<p class=go>{chr(32).join(go)}</p>' if go else ''}<button type=button>收起來</button></div></article>")


def mural(kind, start, week_of):
    """一面牆：從最熱排到最冷，分四級，每級一個小標題"""
    got, bg = HEAT[kind], paint(HEAT[kind])
    out, no, first, room = "", start, True, {}
    for t in NAMES:
        v = [x for x in got if x["tier"] == t]
        jump = f"<a href=#cold{start}>看最冷的 ↓</a>" if t == "a" and len(got) > 20 and got[-1]["tier"] == "d" else ""
        out += f'<h3 class=lv{f" id=cold{start}" if t == "d" else ""}>{NAMES[t]}<small>{f"{len(v)} 個" if v else "這次沒有"}</small>{jump}</h3>'
        if not v:
            continue
        lay = {k: sizes([x["short"] for x in v], first, t, a, room.get(k, 9e9)) for k, a in VIEWS.items()}; first = False
        room = {k: a[-1][0] * a[-1][1] for k, a in lay.items()}; btn = cards = ""
        for i, x in enumerate(v):
            no += 1; m = moved(x); mark = "▲" if m > 0 else "▼" if m else ""
            css = ";".join(f"--{k}w:{lay[k][i][0]};--{k}h:{lay[k][i][1]}px;--{k}f:{lay[k][i][2]}px" for k in VIEWS)
            btn += (f'<button type=button class=hb id="t-{esc(spot(x["name"]))}" style="{bg[x["name"]]};{css}" aria-expanded=false aria-controls=h{no} '
                    f'aria-label="第 {no - start}，{esc(x["name"])}，{NAMES[t]}{"，變熱" if m > 0 else "，變冷" if m else ""}">'
                    f"<span>{no - start}{f'<i>{mark}</i>' if mark else ''}</span><b>{esc(x['short'])}</b></button>")
            cards += heat_card(kind, x, no, no - start, week_of.get(x["name"]))
        out += f"<div class=wall>{btn}{cards}</div>"
    return out, no


def walls_of(group):
    """每週觀察的族群 → 熱度牆的名稱"""
    return next((v for k, v in WEEKLY.items() if k in group), [])


def how_heat():
    pool = f"，目前 {HEAT['pool']} 檔" if HEAT else ""
    vs = f"▲▼ 是跟 {md(HEAT['prev'])} 比，升級或降級才標。" if HEAT.get("prev") else ""
    base = f"（{md(HEAT['base'])}）" if HEAT else ""
    return ("<p><b>第一步，贏多少</b>：代表股的漲幅，減掉一般股票的漲幅。平常就跟大盤連動大的股票，要多減一點。5 天和 20 天各算一次。</p>"
            "<p><b>第二步，扣掉波動</b>：除以這檔股票平常的波動。平常一天跳 4% 的股票，漲 5% 不稀奇；平常一天只動 1% 的，漲 5% 就很強。這樣比才公平。</p>"
            "<p><b>第三步，合起來</b>：5 天和 20 天各佔一半，取代表股排在中間那檔，再取最近 3 天平均，避免一天就翻來翻去。</p>" +
            "".join(f"<p><b>{label}</b>：{t}</p>" for _, label, t in TIERS) +
            f"<p><b>一般股票</b>：每天平均成交 1 億元以上、股價 10 元以上的上市櫃股票{pool}，取漲跌排在中間那檔。它和加權指數不一樣，加權指數受台積電影響很大。</p>"
            f"<p><b>代表股</b>：看上個月最後一個交易日{base}往前 20 天，取平均成交金額最大的 5 家，一個月換一次，由程式挑。成交夠大的不到 5 家，就只算參考熱度，不放進名次。</p>"
            f"<p><b>排法</b>：先照分級，同一級再照熱度分數，分數一樣就看 5 天。排越前面，方塊越大。{vs}</p>"
            "<p><b>題材</b>：同一家公司可能同時有好幾個題材。</p>"
            f'<p>公式是用 2021 到 2026 年的資料，從 6 套裡比出來的。<a href="{REPORT}">看規則、公式和回測結果</a></p><p>這是描述現在，不是投資建議。</p>')


def groups_page(d, hist):
    prev, st = (hist[-2][1] if len(hist) > 1 else {}), d["st"]
    week_of = {w: g["name"] for g in reversed(d["groups"]) for w in walls_of(g["name"])}
    # 上半：兩面牆
    top_part = ""
    if HEAT:
        a, n = mural("產業", 0, week_of); b, _ = mural("題材", n, week_of)
        ref = HEAT.get("參考產業", []) + HEAT.get("參考題材", []); ref.sort(key=lambda x: (x["tier"], -x["score"], -x["ex"], x["name"])); bg = paint(ref)
        none = [soft_name(n) for k in ("產業", "題材") for n in HEAT["先不排" + k] if not ref_of(n)]
        tiles = "".join(f'<li><a href="{{R}}industry/{page_of(x["name"])}/" style="{bg[x["name"]]}"><b>{esc(x["short"])}</b><small>{NAMES[x["tier"]]}・{x["enough"]} 家</small></a></li>' for x in ref)
        few = (f'<h2 class=part id=ref>🔍 參考熱度</h2><p class=note>這 {len(ref)} 個成交夠大的公司不到 5 家，一檔股票就會影響整組，所以用同一個公式算，但不放進名次。點一塊看細節。</p><ul class=refs>{tiles}</ul>'
               + (f"<p class=note>{'、'.join(map(esc, none))}沒有一家成交夠大，算不出來。</p>" if none else "")) if ref else ""
        top_part = (f"{turns()}{a}<h2 class=part>🧩 題材</h2>{b}{few}<div class=folds>" +
                    f"<details><summary>📏 怎麼算、怎麼排</summary>{how_heat()}</details></div>")
    # 下半：每週寫的文字，一個族群一塊
    def tags(name):
        got = [x for x in (mark_of(w)[0] for w in walls_of(name)) if x]
        return "".join(f'<i class="badge {x["tier"]}">{esc(x["short"]) + "：" if len(got) > 1 else ""}{mark_of(x["name"])[1]}</i>' for x in got)
    def fold(name, note, body):
        return f'<details class=wk id="{esc(spot(name))}"><summary><strong>{soft(name)}</strong>{tags(name)}{note}</summary><div>{body}</div></details>'
    def panel(g):
        p = prev.get(g["name"])
        mv = "新加入" if p is None else "比上次高" if g["heat"] > p else "比上次低" if g["heat"] < p else "跟上次一樣"
        view = f'<div class=view><h4>Mark 的看法</h4><p>{esc(g["view"])}</p></div>' if g["view"] else ""
        page_ = next((PAGE_OF[w] for w in walls_of(g["name"]) if w in PAGE_OF), "")
        url = g["url"] or (f"{{R}}industry/{page_}/" if page_ else "")
        more = f'<p class=more><a href="{esc(url)}">看這個產業的詳細頁</a></p>' if url else ""
        new = reps(walls_of(g["name"]))  # 算不出來才用文件寫的代表股
        who = new or f'<ul class=stk>{stocks(g["stocks"], g["st"])}</ul>{stage_line(g["st"]) if g["st"] else ""}{margin_box(g["stocks"])}'
        return (f'{who}{view}<dl>'
                f'<div><dt>為什麼受關注 {"👀" * g["heat"]}</dt><dd>{esc(g["why"])}（關注度{mv}）</dd></div>'
                f'{"" if new else f"<div><dt>法人動向</dt>{flow(g, st)}</div>"}<div><dt>風險</dt><dd>{esc(g["risk"])}</dd></div>'
                f'<div><dt>觀察重點</dt><dd>{esc(g["watch"])}</dd></div></dl>{more}')
    span = (f"代表股和上面的熱度牆是同一組，由程式挑。漲跌、外資和投信買賣超都是 {md(HEAT['since'])}～{md(HEAT['date'])} 這 5 個交易日合計，買賣超的單位是張。" if HEAT.get("細節")
            else f"公司後面的漲跌是到 {md(st['date'])} 為止的 5 天。")
    weekly = "".join(fold(g["name"], "", panel(g)) for g in d["groups"])
    for w in d["watch"]:  # 觀察名單
        codes, _, why = w[2].partition("；") if "★" in w[2] else ("", "", w[2]); s_ = st["groups"].get(w[0])
        weekly += fold(w[0], "<small>觀察名單</small>", (reps(walls_of(w[0])) or (f"<ul class=stk>{stocks(codes, s_)}</ul>" if codes else "") + (stage_line(s_) if s_ else "") + margin_box(codes)) +
                       f'<p class=why>{esc(why.replace("熱度", "關注度").replace("🔥", "👀"))}</p><p class=note>{esc(w[1])} 移到觀察名單。</p>')
    word = lambda t: t.replace("❄️ 降溫最多", "❄️ 關注降最多").replace("🔥 最熱", "👀 最多人關注").replace("🔥", "👀").replace("降溫", "關注度下降")
    pts = "".join(f"<p><b>{esc(word(a))}</b>：{esc(word(b))}</p>" for a, b in d["cards"])
    bg = "".join(f"<p>{esc(s.strip())}。</p>" for p in d["bg"] for s in p.rstrip("。").split("。") if s.strip())
    how, keep = "<h3>位階</h3><p>看代表股離均線多遠。</p>" + "".join(f"<p><b>{a}</b>：{b}</p>" for a, b in STAGE_HOW), True
    for k, t in d["rules"]:  # 文件裡只拿「熱度 🔥」的說明，網站上叫關注度
        keep = "熱度" in t if k == "h3" else keep
        t = t.replace("熱度", "關注度").replace("🔥", "👀")
        how += (f"<h3>{esc(t)}</h3>" if k == "h3" else f"<p>{esc(t)}</p>") if keep else ""
    body = (f"{top_part}<section class=weekly><h2 class=part>📝 每週觀察</h2><p class=note>文字整理到 {md(d['date'])}，每週五更新。{span}名稱旁的標籤是上面算出來的產業熱度。</p>"
            f"<div class=wks>{weekly}</div>{movers(d, hist)}"
            f"<div class=folds><details><summary>📌 {md(d['date'])} 的重點與盤勢</summary><p><b>一句話</b>：{esc(d['headline'])}</p>{pts}{bg}</details>"
            f"<details><summary>📏 位階和關注度怎麼看</summary>{how}</details></div></section>")
    when = HEAT["date"] if HEAT else st["date"]
    hot = [x["short"] for x in HEAT.get("產業", [])[:5]]
    num = lambda k: f" {len(HEAT[k]) + len(HEAT['先不排' + k])} " if HEAT else "很多"
    page("groups/", "產業熱度", f"把台股分成{num('產業')}個產業和{num('題材')}個題材，從最熱排到最冷。{'現在最熱的是' + '、'.join(hot) + '。' if hot else ''}", body,
         "<style>@view-transition{navigation:none}</style>" + top("🔥 產業熱度", f"{md(when)} 收盤，從最熱排到最冷。點一塊看細節。" if HEAT else "這次沒有算出排名，先看每週觀察。"),
         d["sources"], f"股價到 {when.replace('-', '/')} 收盤，來源是證交所和櫃買中心。", "heat")


def heat_strip():
    """首頁的熱度條：產業最熱 5 個、最冷 3 個，題材最熱 3 個，點了到熱度頁的那一塊"""
    if not HEAT:
        return ""
    row = lambda label, kind, v: f"<li><b>{label}</b><div>" + "".join(
        f'<a href="{{R}}{tile_url(x["name"])}" style="{paint(HEAT[kind])[x["name"]]}" aria-label="第 {i}，{esc(x["name"])}，{NAMES[x["tier"]]}"><small>{i}</small>{esc(x["short"])}</a>' for i, x in v) + "</div></li>"
    a, b = list(enumerate(HEAT["產業"], 1)), list(enumerate(HEAT["題材"], 1))
    return (f"<section class=block><h2>🔥 產業熱度</h2><p class=note>{md(HEAT['date'])} 收盤。數字是名次，越金越熱、越藍越冷。{len(a)} 個產業和 {len(b)} 個題材分開排，點一塊看原因。</p>"
            f"<ul class=strip>{row('最熱的產業', '產業', a[:5])}{row('最冷的產業', '產業', a[5:][-3:])}{row('最熱的題材', '題材', b[:3])}</ul></section>")


HEAT, NOTES = read_heat(), read_notes()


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
            out += f'<div><h4><em>{k}</em><small>20 個交易日的變化，資料到 {md(day)}，來自 FinMind</small></h4><ul>{li}</ul><p>{how.replace("，不代表接下來會漲或會跌", "")}</p></div>'
    return f"<section class=mgbox aria-label=融資提醒>{out}</section>" if out else ""


def worth(v):
    """本益比那一行。v 是 [本益比, 股價淨值比]，虧損的公司沒有本益比"""
    if not v:
        return ""
    a = f"<span class=nb>本益比 <b>{v[0]:,.1f}</b> 倍</span>" if v[0] else "近四季虧損，沒有本益比"
    return f'<div class=yoy>{a}{f"，<span class=nb>股價淨值比 {v[1]:.1f}</span>" if v[1] else ""}</div>'


def both(name, key):
    """主要的一份加上 _more（其他產業頁的代表股）。同一家公司以主要的為準"""
    out = {}
    for f in (ROOT / f"data/{name}_more.json", ROOT / f"data/{name}.json"):
        if f.exists():
            out.update(json.loads(f.read_text("utf-8"))[key])
    return out


def money(v):
    e = v / 1e5
    return f"{e / 1e4:.2f} 兆元" if e >= 1e4 else f"{e:,.0f} 億元" if e >= 1000 else f"{e:,.1f} 億元" if e >= 10 else f"{e:.2f} 億元"


def revenue_block(codes):
    """每家公司近 13 個月的月營收長條圖，資料來自公開資訊觀測站"""
    cos = both("revenue", "cos")
    f = ROOT / "data/pe.json"
    pe = {"date": json.loads(f.read_text("utf-8"))["date"] if f.exists() else "", "v": both("pe", "v")}
    mg = margin(); shown = {mg[c]["flag"] for c in codes if c in mg and len(cos.get(c, {}).get("m", {})) >= 3}
    how = "".join(f"<p><em>{k}</em>{v}</p>" for k, v in MARGIN_HOW.items() if k in shown)
    how = f'<div class=mghow>{how}<p>連續 2 個交易日都符合才會標。融資和股價都是跟 20 個交易日前比，股價已扣掉除息。融資資料來自 FinMind。</p></div>' if how else ""
    li, newest = "", max((max(cos[c]["m"]) for c in codes if c in cos and cos[c]["m"]), default="")
    for c in codes:
        m = cos.get(c, {}).get("m", {})
        if len(m) < 3:
            continue
        ks = sorted(m)[-13:]; big = max(m[x][0] for x in ks) or 1; last = ks[-1]; v, y = m[last]
        val = money(v)
        top = len(ks) == 13 and v == big
        bars = "".join(f'<i class="{"now" if x == last else ""}" style="--v:{m[x][0] / big:.3f};--k:{i}" title="{x.replace("-", "/")}：{m[x][0] / 1e5:,.2f} 億元"></i>' for i, x in enumerate(ks))
        li += (f'<li data-seen><div><strong>{esc(cos[c]["name"])} <b>{c}</b></strong><span>{int(last[5:])} 月 {val}</span>'
               f'<div class=yoy>年增率 {pct(y) if y is not None else "—"}{"，<span class=nb>近 13 個月最高</span>" if top else ""}</div>{worth(pe["v"].get(c))}{margin_card(mg.get(c))}</div>'
               f'<p class=rev role=img aria-label="近 {len(ks)} 個月營收，最高 {big / 1e5:,.1f} 億元">{bars}</p>'
               f'<small><b>{ks[0][2:].replace("-", "/")}</b><b>{last[2:].replace("-", "/")}</b></small></li>')
    return (f'<section class=block><h2>📈 營收和本益比</h2><p class=note>月營收到 {newest.replace("-", " 年 ")} 月{f"，本益比到 {md(pe['date'])}" if pe["date"] else ""}，來自公開資訊觀測站、證交所和櫃買中心。'
            f"每家的長條各自比高低，不同公司不能互比。</p><ul class=revs>{li}</ul>{how}</section>") if li else ""


def ref_badge(x):
    return f'<a class="badge {x["tier"]}" href="{{R}}groups/#ref">參考熱度：<b>{NAMES[x["tier"]]}</b></a>' if x else ""


def industry_page(k):
    name, _, wall = INDUSTRY[k]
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
    t, x = tag_of(wall), ref_of(wall)
    badge = (f'<a class="badge {t["tier"]}" href="{{R}}{tile_url(wall)}">產業熱度：<b>{NAMES[t["tier"]]}</b></a>') if t else ref_badge(x)
    page(f"industry/{k}/", name, re.sub("<[^>]+>", "", intro)[:90], nums + revenue_block(codes) + body,
         ("" if k in THEME else chain(k)) + f"<div class=top><h1>{esc(name)}</h1>{badge}</div>{intro}", src, "最後更新 " + day(sub).replace("-", "/") + "。")
    return re.sub("<[^>]+>", "", intro), first


# ---------- 其他產業頁：沒有每週整理的產業，整頁由程式用真的資料產生 ----------
CLASSES = heat.read_classes()  # (分組, 公司名稱, 待確認, 短名, 大類)
URLS = json.loads((ROOT / "industry_urls.json").read_text("utf-8"))  # 短名 → 網址。新的產業要先在這裡取名字


def page_of(name):
    """熱度牆的名稱 → 產業頁的網址。沒有就回傳空字串"""
    return PAGE_OF.get(name) or URLS.get(CLASSES[3].get(name, ""), "")


def size_of(kind, name):
    """成交夠大的公司有幾家"""
    t = tag_of(name)
    return t["enough"] if t else HEAT.get("先不排" + kind, {}).get(name, 0)


def plain_page(kind, name):
    groups, names, unsure, short, big = CLASSES
    codes, t, x, note, n = groups[kind][name], tag_of(name), HEAT.get("細節", {}).get(name), NOTES.get(name, {}), size_of(kind, name)
    block = lambda h, b, s="": f"<section class=block><h2>{h}</h2>{f'<p class=note>{s}</p>' if s else ''}{b}</section>"
    more = lambda v: "多漲" if v >= 0 else "少漲"
    body = ""
    if note:
        ul = lambda v: f"<ul class=dotted>{v}</ul>"
        body += block("📖 認識這個產業", "<ul class='cells know'>" + f"<li><strong>在做什麼</strong><p>{esc(note['做'])}</p></li>"
                      f"<li><strong>什麼會影響它</strong>{ul(''.join(f'<li>{esc(v)}</li>' for v in note['影響']))}</li>"
                      f"<li><strong>看什麼數據</strong>{ul(''.join(f'<li><b>{esc(a)}</b>：{esc(b)}</li>' for a, b in note['數據']))}</li></ul>")
    y = ref_of(name)
    if t or y:
        t = t or y; then = f"，{md(HEAT['prev'])} 是{NAMES[t['was']]}" if moved(t) else ""
        body += block("🔍 參考熱度" if y else "🔥 股價熱度", f"<div class=hx><div class=two><p><b>{sign(t['ex'])}</b>5 天比一般股票{more(t['ex'])}</p><p><b>{sign(t['ex20'])}</b>20 天比一般股票{more(t['ex20'])}</p></div>"
                      f"<div>{chart(t['line'])}<div class=ax><span>20 天前</span><span>虛線是一般股票</span><span>{md(HEAT['date'])}</span></div></div>"
                      f"<p>現在是<b>{NAMES[t['tier']]}</b>{then}。{len(t['stocks'])} 檔代表股，{t['win']} 檔贏一般股票。{verdict(t)}</p></div>"
                      f'<p class=more><a href="{{R}}{"groups/#ref" if y else tile_url(name)}">在熱度牆上看</a></p>',
                      f"{md(HEAT['date'])} 收盤，來源是證交所和櫃買中心。" + (f"成交夠大的只有 {n} 家，一檔股票就會影響整組，所以只當參考，不放進名次。" if y else ""))
        t = None if y else t
    if x:
        few = "成交金額最大的 5 家" if t else f"成交夠大的 {n} 家都放進來"
        body += block("📌 代表股", reps([name], few=False), f"{few}，每月換一次，由程式挑。漲跌、外資和投信買賣超是 {md(HEAT['since'])}～{md(HEAT['date'])} 這 5 個交易日合計，單位是張。")
        body += revenue_block([s[0] for s in x["stocks"]])
    if note.get("風險"):
        body += block("⚠️ 要觀察的風險", f"<p>{esc(note['風險'])}</p>")
    star = {s[0] for s in x["stocks"]} if x else set()
    li = "".join(f"<li{' class=key' if c in star else ''}>{esc(names.get(c, c))} <b>{c}</b>{'<small>待確認</small>' if c in unsure else ''}</li>" for c in sorted(codes, key=lambda c: (c not in star, c in unsure)))
    body += block(f"🏭 全部公司（{len(codes)} 家）", f"<ul class=all>{li}</ul>", "粗體是代表股。" + ("標「待確認」的公司，分類還沒定案。" if unsure & set(codes) else ""))
    badge = f'<a class="badge {t["tier"]}" href="{{R}}{tile_url(name)}">產業熱度：<b>{NAMES[t["tier"]]}</b></a>' if t else ref_badge(y)
    where = f"{big[name]}類，" if big[name] else "題材，"
    say = f"{where}分類表裡有 {len(codes)} 家公司，成交夠大的有 {n} 家。"
    page(f"industry/{page_of(name)}/", soft_name(name), f"{name}：{say}看股價熱度、代表股、月營收和全部公司。", body,
         f'<p class=back><a href="{{R}}industry/">← 全部產業</a></p><div class=top><h1>{soft(name)}</h1>{badge}</div><p class=intro>{esc(note.get("做") or say) if not note else say}</p>',
         "", f"股價到 {HEAT['date'].replace('-', '/')} 收盤。" if HEAT else "")


ICON = {"半導體": "🔬", "電子零件": "🔩", "電子系統": "💻", "顯示與光學": "🖥️", "通訊": "📡", "軟體與通路": "📦", "機電、綠能與軍工": "⚙️", "生活消費": "🛒",
        "原物料與營建": "🏗️", "航運物流": "🚢", "金融": "🏦", "生技醫療": "💊", "題材": "🧩", "美國": "🌎"}


def soft_name(name):
    return CLASSES[3].get(name, name)


def industry_index(info):
    groups, names, unsure, short, big = CLASSES
    cos, secs = both("revenue", "cos"), {}

    def card(url, title, mark, line, words, week):
        tier, says, more = mark[0]["tier"] if mark[0] else "", *mark[1:]
        return (f'<li data-k="{esc(words)}"{" data-w" if week else ""}><a class="card side {"s" + tier + more if tier else ""}" href="{{R}}industry/{url}/"><strong>{soft(title)}</strong>'
                f'{f"<span class='badge {tier}'>{says}</span>" if tier else ""}<p>{line}</p></a></li>')

    def line_of(kind, name):
        """成交最大、有月營收的那一家代表股；都沒有就寫幾家公司"""
        for c, n, *_ in HEAT.get("細節", {}).get(name, {}).get("stocks", []):
            m = cos.get(c, {}).get("m", {})
            if m:
                k = max(m); v, y = m[k]
                return numbers(esc(f"{n} {int(k[5:])} 月營收 {money(v)}" + (f"，年{'增' if y >= 0 else '減'} {abs(y):.1f}%" if y is not None else "")))
        return f"{len(groups[kind][name])} 家公司"

    def fits(text, codes):
        """每週整理的第一個關鍵數字，講的如果是別組的公司，就不放在這張卡片上"""
        said = [c for c, n in names.items() if len(n) > 1 and text.startswith(n)]
        return not said or any(c in codes for c in said)

    for kind in ("產業", "題材"):
        for name, codes in groups[kind].items():
            k = PAGE_OF.get(name); rich = k in info
            if not page_of(name) or (k and not rich):
                print(f"::warning::{name} 沒有網址或這次沒做出來，列表先不放"); continue
            words = " ".join([name, short[name], INDUSTRY[k][0] if k else ""] + [names.get(c, "") + c for c in codes]).lower()
            secs.setdefault(big[name] if kind == "產業" else "題材", []).append(
                card(page_of(name), name, mark_of(name), numbers(esc(info[k][1])) if rich and fits(info[k][1], codes) else line_of(kind, name), words, rich))
    secs["美國"] = [card(k, INDUSTRY[k][0], (None, "", ""), numbers(esc(info[k][1])), INDUSTRY[k][0].lower(), True) for k in ("cloud", "sox") if k in info]
    n = len(groups["產業"]); chips = body = ""
    for i, (b, v) in enumerate(secs.items()):
        chips += f"<a href=#g{i}>{esc(b)} <small>{len(v)}</small></a>"
        note = "<p class=note>同一家公司可能同時在好幾個題材裡。</p>" if b == "題材" else ""
        body += f'<section class="block grp" id=g{i}><h2>{ICON.get(b, "🏷️")} {esc(b)}</h2>{note}<ul class="cards three small">{"".join(v)}</ul></section>'
    find = ('<div class="find ind"><label for=fi>找</label><input id=fi type=search placeholder="產業、公司或代號，例如 聯發科" autocomplete=off><p id=fn role=status></p></div>'
            f'<nav class=chips aria-label=分類><button type=button id=fw aria-pressed=false>📰 每週整理 <small>{len(info)}</small></button>{chips}</nav>')
    days = [day(load(k)[0]) for k in INDUSTRY if k in info] or [""]  # 頁尾寫最近更新的那一頁的日期
    page("industry/", "產業", f"台股 {n} 個產業和 {len(groups['題材'])} 個題材，每個都能看股價熱度、代表股、月營收和有哪些公司。", find + body,
         top(f"🏭 {n} 個產業", "標籤是股價熱度，內文是公司或產業的關鍵數字，兩個看的不一樣。寫「參考」的，是成交夠大的公司不到 5 家，不放進名次；沒有標籤的，是一家都沒有。"), "", "最後更新 " + max(days + [HEAT.get("date", "")]).replace("-", "/") + "。")


# ---------- 產業地圖 ----------
def map_page():
    """map.json：wall 是分類表的產業或題材（標籤和連結用），items 和 more 都會顯示；items 的公司每天還會抓月營收和融資，more 只放在地圖上"""
    steps, names = json.loads((ROOT / "map.json").read_text("utf-8"))["steps"], CLASSES[1]
    body, chips, seen = "", "", set()
    for i, s in enumerate(steps, 1):
        li = ""
        for b in s["boxes"]:
            cos = b["items"] + b.get("more", []); wall = b["wall"]; seen |= {c for _, c, _ in cos if c}
            for a, c, _ in cos:
                if c and names.get(c) != a:
                    print(f"::warning::產業地圖的 {a} {c} 和分類表對不起來")
            it = "".join(f"<p>{esc(a)} <b>{c}</b>{f' <small>{esc(n)}</small>' if n else ''}</p>" for a, c, n in cos)
            t, to = tag_of(wall), b.get("to") or page_of(wall); m, says, more = mark_of(wall)
            if wall and not to:
                print(f"::warning::產業地圖的「{b['title']}」找不到產業頁：{wall}")
            href = f"{{R}}{tile_url(wall)}" if t else f"{{R}}industry/{to}/" if to else "{R}groups/"
            li += (f'<li><a class="card side {"s" + m["tier"] + more if m else ""}" href="{href}"><strong>{soft(b["title"])}</strong>'
                   f'{f"<span class='badge {m["tier"]}'>{says}</span>" if m else ""}<p class=ds>{esc(b["desc"])}</p><div class=it>{it}</div></a></li>')
        chips += f"<a href=#s{i}>{i} {esc(s['short'])}</a>"
        body += (f'<section class="block step" id=s{i}><h2>{s["icon"]} {esc(s["title"])}</h2>{f"<p class=note>{esc(s["note"])}</p>" if s["note"] else ""}'
                 f'<ul class="cards{"" if len(s["boxes"]) > 3 else " three"}">{li}</ul></section>')
    key = "".join(f'<span class="badge {k}">{v}</span>' for k, v, _ in TIERS); n = sum(len(s["boxes"]) for s in steps)
    body += "<p class='note end'>數字是台股代號，每格只列代表公司，不是全部；同一家公司可能出現在不只一格。標籤看的是整個產業，不只格子裡的公司。</p>"
    page("map/", "AI 供應鏈產業地圖", f"一台 AI 伺服器從材料到雲端，分成 {len(steps)} 步、{n} 個環節，看台灣公司在哪裡，現在哪一段最熱。", f"<nav class=chips aria-label=步驟>{chips}</nav>" + body,
         top("🗺️ AI 供應鏈產業地圖", f"{len(steps)} 步、{n} 個環節、{len(seen)} 家台灣公司。標籤是目前的產業熱度，點一格看原因。") + f"<p class='legend keys'>{key}<span class='badge now'>沒有標籤</span></p>")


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
         top("📅 重要日子", "日期以官方公告為準。"), src, "最後更新 " + day(sub).replace("-", "/") + "。")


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
         top("📖 名詞小辭典", "看不懂的詞來這裡查。") + find + f"<nav class=chips aria-label=分類>{chips}</nav>")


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
    page(path, title, desc, f'<ul class="cards course">{li}</ul>', top(('🔬 ' if path == 'chips/' else '📈 ') + title, note))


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
        return f"加權指數收 {c[0]:,.2f} 點，{'漲' if c[1] >= 0 else '跌'} {abs(c[1]):,.2f} 點" if c else ""
    f = ROOT / "data/revenue.json"
    cos = json.loads(f.read_text("utf-8"))["cos"] if f.exists() else {}
    st = sorted(((v, cos.get(c, {}).get("name", c)) for c, v in now["stk"].get(name, {}).items()), reverse=True)
    row = lambda w, x: f"<span class=bw><i>{w}</i> <b>{esc(x[1])}</b> <span>{f'{x[0]:+.1f}%' if x[0] else '平盤'}</span></span>"
    return row("最好", st[0]) + row("最差", st[-1]) if len(st) > 1 else ""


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
    past = "".join(f'<li{" class=now" if h is b["hist"][-1] else ""}><span><i style="height:{h["pct"]:.1f}%"><b>{h["pct"]:.0f}%</b></i></span><small>{md(h["date"])}</small></li>' for h in b["hist"])
    return (f'<section class="block breadth"><h2>📊 市場寬度</h2><p class=note>看是大家都漲，還是少數在撐。{md(b["date"])} 收盤，用證交所、櫃買中心收盤價計算。</p>'
            f'<div class=bwrap><div><p class=bnum><em>{b["grade"]}</em><b>{b["pct"]:.0f}%</b></p><p class=bsay>的股票站上 20 日線（{b["n"]} 檔裡有 {b["above"]} 檔）</p>'
            f'<p>{say}當天上漲 {b["up"]} 檔、下跌 {b["down"]} 檔。</p></div><ol class=bh aria-label="最近 5 個交易日站上 20 日線的比例">{past}</ol></div>'
            f'<p class=note>虛線是一半。只算 20 日平均成交 1 億元以上、股價 10 元以上的上市櫃股票。這只說明現在，不預測之後漲跌。</p></section>')


def home():
    sub, secs = load("daily")
    entries, recap, past = [], None, ""
    f = ROOT / "data/daily.json"
    real_days = json.loads(f.read_text("utf-8")) if f.exists() else []
    real = {md(x["date"]): x["pct"] for x in real_days}
    for title, els in secs:
        if "過去的週回顧" in title:
            past = "".join(f"<h3>{esc(text(e))}</h3>" if e.name == "h3" else f"<p>{e.decode_contents().replace('下週注意：', '接下來注意：')}</p>" for e in els)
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
                    # 文件的標籤固定寫「今天注意」，網頁換成那一天的日期，隔幾天看才不會錯
                    x["more"].append(t.replace("今天注意：", f"{md(x['date'])} 注意：", 1).split("：", 1) if "：" in t else ["", t])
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
        v = show.get(a); t = esc(t)
        if closed:
            t = closing(a, now)
            ar = arrow(v) if v is not None else "→"
        tiles += (f'<li class="mk {ARROW[ar][0] if v is None else tone(v, i == 0)}" style="--i:{i}"><strong>{soft(a)}</strong><span class=ar aria-label="{ARROW[ar][1]}">'
                  f'{ar if v is None else f"{v:+.2f}%" if i == 0 else f"{v:+.1f}%"}</span><p>{t}</p></li>')
    more = "".join(f"<p><b>{esc(a)}</b>{'：' if a else ''}{esc(b)}</p>" for a, b in e["more"])
    ev = [(ds, a, b) for a, b, ds in calendar_events()[2] if ds]
    week7 = '<div id=week7 hidden><b>📅 7 天內的大事</b><ul></ul></div>'
    if closed:
        v = show["大盤"]
        title = f"台股 {md(now['date'])} {'收漲' if v > 0 else '收跌' if v < 0 else '收平盤'}{f' {abs(v):.2f}%' if v else ''}"
        head = (f"<div class=top><h1>{title}</h1>"
                f"<p><b class='badge now'>{md(now['date'])} 收盤</b>證交所、櫃買中心收盤價</p></div>")
        body = f"<ul class=market>{tiles}</ul><div class=today>{week7}</div>"
    else:
        title = e["head"] or "台股盤前整理"
        head = (f"<div class=top><h1>{esc(title)}</h1><p><b class='badge now'>{md(e['date'])} 盤前</b>漲跌是 {e['trade']} 收盤的</p></div>")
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
    body += heat_strip()
    body += breadth(now.get("date"))
    body += (f"<section class=block><h2>📈 這幾天的漲跌</h2><p class=note>紅色往上是漲，綠色往下是跌，長條越長漲跌越多。大盤是加權指數，產業是代表股的平均。</p><ul class=week>{week}</ul>"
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
                a, b = t.replace("下週注意：", "接下來注意：", 1).split("：", 1)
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
    info = {k: guard(f"產業頁 {INDUSTRY[k][0]}", [k], lambda k=k: industry_page(k)) for k in INDUSTRY}
    info = {k: v for k, v in info.items() if v}
    for kind in ("產業", "題材"):
        for name in CLASSES[0][kind]:
            if name not in PAGE_OF and page_of(name):
                guard(f"產業頁 {name}", [], lambda kind=kind, name=name: plain_page(kind, name))
    guard("產業總覽", [], lambda: industry_index(info))
    guard("產業地圖", [], lambda: map_page())
    guard("重要日子", ["calendar"], calendar_page)
    guard("名詞", ["glossary"], glossary_page)
    guard("課程", [], courses)
    guard("首頁", ["daily", "calendar"], home)
    if PROBLEMS:
        with open(ROOT / "data/failed.txt", "a", encoding="utf-8") as f:
            f.write("\n" + "\n".join(PROBLEMS))
    print("完成：族群資料", data["date"], "，共", len(list((ROOT / "site").rglob("index.html"))), "頁，有問題的", len(PROBLEMS), "頁")
