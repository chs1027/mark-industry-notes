"""把 pages.json 裡的 Google 文件抓下來，去掉多餘格式，存到 data/docs/。
某一份抓不到或內容不對時，保留舊的那一份，並在 data/failed.txt 記下名稱。"""
import html, json, pathlib, re, urllib.request
from urllib.parse import parse_qs, urlparse
from bs4 import BeautifulSoup, NavigableString

ROOT = pathlib.Path(__file__).parent
esc = html.escape


def real(url):
    p = urlparse(url)
    if p.netloc.endswith("google.com") and p.path == "/url":
        url = parse_qs(p.query).get("q", [""])[0]
    return url if urlparse(url).scheme in ("http", "https") else ""


def inline(el, bold):
    out = ""
    for c in el.children:
        if isinstance(c, NavigableString):
            out += esc(re.sub(r"\s+", " ", str(c).replace("\xa0", " ")))
        elif c.name == "br":
            out += "<br>"
        elif c.name in ("span", "a", "b", "strong", "i", "em", "u", "p", "div"):
            t = inline(c, bold)
            if c.name == "a" and c.get("href") and real(c["href"]):
                t = f'<a href="{esc(real(c["href"]))}">{t}</a>'
            if t.strip() and (c.name in ("b", "strong") or bold & set(c.get("class", []))):
                t = f"<b>{t}</b>"
            out += t
    return out.replace("</b><b>", "")


def clean(src):
    soup = BeautifulSoup(src, "html.parser")
    css = " ".join(s.get_text() for s in soup("style"))
    bold = {m[1] for m in re.finditer(r"\.(c\d+)\{([^}]*)\}", css) if re.search(r"font-weight:\s*(700|bold)", m[2])}
    box = soup.select_one(".doc-content") or soup.body or soup
    out = []
    for el in box.find_all(["h1", "h2", "h3", "h4", "p", "li", "table"]):
        if el.find_parent(["table", "li"]):
            continue
        if el.name == "table":
            rows = ["<tr>" + "".join(f"<td>{inline(c, bold).strip()}</td>" for c in r.find_all(["td", "th"])) + "</tr>"
                    for r in el.find_all("tr")]
            out.append("<table>\n" + "\n".join(rows) + "\n</table>")
        elif el.get_text(strip=True):
            tag = "p" if el.name == "li" else el.name
            sub = " class=\"subtitle\"" if "subtitle" in el.get("class", []) else ""
            out.append(f"<{tag}{sub}>{inline(el, bold).strip()}</{tag}>")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    folder = ROOT / "data/docs"
    folder.mkdir(parents=True, exist_ok=True)
    failed = []
    for name, p in json.loads((ROOT / "pages.json").read_text("utf-8")).items():
        try:
            url = f"https://docs.google.com/document/d/e/{p['pub']}/pub?embedded=true"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (mark-industry-notes)"})
            doc = clean(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
            if p["must"] not in doc or "<h2>" not in doc:
                raise ValueError("內容和預期不同")
            (folder / f"{name}.html").write_text(doc, "utf-8")
            print("抓到", name, len(doc))
        except Exception as e:
            failed.append(name)
            print(f"::warning::{name} 沒抓到，先用舊的：{e}")
    f = ROOT / "data/failed.txt"
    f.write_text("\n".join(failed), "utf-8") if failed else f.unlink(missing_ok=True)
