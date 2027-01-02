"""Turns pages/*.md into the website in site/. Needs `pip install markdown`.

    python build.py            build
    python build.py --serve    build and show it at http://localhost:8000
"""
import html
import json
import re
import sys
from pathlib import Path

import markdown

ROOT = Path(__file__).parent
PAGES, SITE = ROOT / "pages", ROOT / "site"
HOME = "https://wiki.bsgen2.beatvault.co.uk/"
NAV = [("Start", ["index", "install", "first-map", "quest", "colab"]),
       ("Make maps", ["studio", "difficulties", "style", "follow", "practice", "modes", "queue", "youtube", "settings"]),
       ("After it's made", ["report", "change-a-map", "replays", "library", "publish"]),
       ("Train", ["models", "training", "training-data"]),
       ("The app", ["phone", "app-settings", "system", "privacy", "files"]),
       ("How it works", ["how-it-works", "patterns", "tempo", "ranked", "results"]),
       ("For experts", ["command-line", "developers", "blood"]),
       ("Help", ["troubleshooting", "faq", "glossary"])]
esc = html.escape


def value(i):
    """The default of a setting, as the app shows it."""
    v = i.get("default")
    if i.get("auto") is True and v is None:
        return "Auto"
    if i["type"] == "switch":
        return "On" if v else "Off"
    if i.get("options"):
        return next((o["label"] for o in i["options"] if o["value"] == v), "None" if v in ([], "", None) else str(v))
    if v in (None, "", []):
        return "Empty"
    if i.get("zero") and v == 0:
        return i["zero"]
    return f"{v:g}{i.get('unit') or ''}" if isinstance(v, (int, float)) else str(v)


def choices(i):
    if i.get("options"):
        return ", ".join(o["label"] for o in i["options"][:12]) + (f" and {len(i['options']) - 12} more" if len(i["options"]) > 12 else "")
    if i["type"] == "range":
        unit = i.get("unit") or ""
        return ("Auto, or " if i.get("auto") is True else "") + f"{i['min']:g} to {i['max']:g}{unit}"
    return dict(switch="On or off", number="A number", text="Text", mapper="Anyone on BeatSaver, up to four", parts="From, to, and a sound", folder="A folder", color="A color").get(i["type"], "")


def settings(groups):
    out = []
    for g in groups:
        out.append(f"\n## {g['title']}\n" + (f"\n{g['note']}.\n" if g.get("note") else ""))
        for i in g["items"]:
            out.append(f'\n<div class="setting" id="{i["key"]}"><h3>{esc(i["label"])}</h3><p>{esc(i.get("help") or "")}</p><dl><div><dt>Choices</dt><dd>{esc(choices(i))}</dd></div><div><dt>Usually</dt><dd>{esc(value(i))}</dd></div></dl></div>\n')
    return "\n".join(out)


def read(name):
    head, _, body = (PAGES / f"{name}.md").read_text(encoding="utf-8").partition("\n\n")
    meta = dict(line.split(": ", 1) for line in head.splitlines())
    data = json.loads((PAGES / "settings.json").read_text(encoding="utf-8"))
    body = body.replace("{{studio}}", settings(data["studio"])).replace("{{app}}", settings(data["app"]))
    body = body.replace("{{n}}", str(sum(len(g["items"]) for g in data["studio"])))
    md = markdown.Markdown(extensions=["tables", "fenced_code", "admonition", "md_in_html", "toc"], extension_configs=dict(toc=dict(toc_depth="2-3")))
    page = md.convert(body)
    page = page.replace("<table>", '<div class="table" tabindex="0"><table>').replace("</table>", "</table></div>")
    page = re.sub(r"<thead>\s*<tr>\s*(<th></th>\s*)+</tr>\s*</thead>", "", page)  # tables without headings
    page = re.sub(r'<img alt="([^"]*)" src="([^"]*)"', r'<img alt="\1" src="\2" loading="lazy"', page)
    page = page.replace('<a href="http', '<a rel="noopener" href="http')
    return dict(meta, name=name, body=page, toc=[t for t in md.toc_tokens], text=body)


def search(pages):
    """One entry for each heading, with the words under it."""
    out = []
    for p in pages:
        for part in re.split(r"(?=<h[23][ >])", p["body"]):
            m = re.match(r"<h[23](?: id=\"([^\"]*)\")?[^>]*>(.*?)</h[23]>", part, re.S)
            at = m.group(1) if m else ""
            if m and not at:  # a setting: its box has the address
                at = None
            title = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))) if m else ""
            words = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", part[m.end():] if m else part))).strip()
            out.append([p["name"], p["title"], at, title, words])
    last = {}
    for p in pages:  # addresses of settings, in the order they come
        last[p["name"]] = iter(re.findall(r'<div class="setting" id="([^"]+)"', p["body"]))
    for e in out:
        if e[2] is None:
            e[2] = next(last[e[0]])
    return out


def link(name):
    return "./" if name == "index" else name


def build():
    order = [n for _, names in NAV for n in names]
    pages = {n: read(n) for n in order}
    missing = {p.stem for p in PAGES.glob("*.md")} - set(order)
    assert not missing, f"not in the list of pages: {missing}"
    frame = (ROOT / "page.html").read_text(encoding="utf-8")
    short = lambda p: p.get("nav") or p["title"]
    for k, n in enumerate(order):
        p = pages[n]
        nav = "".join(f"<h2>{esc(t)}</h2><ul>" + "".join(f'<li><a href="{link(x)}"{" aria-current=page" if x == n else ""}>{esc(short(pages[x]))}</a></li>' for x in names) + "</ul>" for t, names in NAV)
        toc = "".join(f'<li><a href="#{t["id"]}">{t["name"]}</a></li>' for t in p["toc"])
        near = lambda j, cls, word: f'<a class="{cls}" href="{link(order[j])}"><span>{word}</span>{esc(short(pages[order[j]]))}</a>' if 0 <= j < len(order) else "<span></span>"
        out = frame
        for a, b in dict(title=esc(p["title"]) if n == "index" else f"{esc(p['title'])} · BSGen 2 wiki", head=esc(p["title"]), desc=esc(p["desc"]), address=HOME + ("" if n == "index" else n), nav=nav, body=p["body"],
                         toc=f'<nav class="toc" aria-label="On this page"><h2>On this page</h2><ul>{toc}</ul></nav>' if len(p["toc"]) > 1 else "", near=near(k - 1, "prev", "Before") + near(k + 1, "next", "Next"),
                         source=f"https://github.com/TSFAlex1/bsgen-2/blob/wiki/pages/{n}.md", kind=" home" if n == "index" else "").items():
            out = out.replace("{{" + a + "}}", b)
        (SITE / f"{n}.html").write_text(out, encoding="utf-8")
    (SITE / "search.json").write_text(json.dumps(search(pages.values()), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (SITE / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{HOME}{'' if n == 'index' else n}</loc></url>" for n in order) + "</urlset>\n", encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {HOME}sitemap.xml\n", encoding="utf-8")
    bad = []  # every link inside the wiki has to lead somewhere
    ids = {n: set(re.findall(r'id="([^"]+)"', p["body"])) for n, p in pages.items()}
    for n, p in pages.items():
        for to in re.findall(r'(?:href|src)="([^":]+)"', p["body"]):
            page, _, at = to.partition("#")
            page = page or n
            if page in pages and (not at or at in ids[page]) or (SITE / page).is_file():
                continue
            bad.append(f"{n}: {to}")
    assert not bad, "\n".join(["links that lead nowhere:", *bad])
    print(f"{len(order)} pages")


def serve():
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    class Pages(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(SITE), **k)

        def translate_path(self, path):
            p = Path(super().translate_path(path))
            return str(p if p.exists() else p.with_suffix(".html"))
    print("http://localhost:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), Pages).serve_forever()


if __name__ == "__main__":
    build()
    if "--serve" in sys.argv:
        serve()
