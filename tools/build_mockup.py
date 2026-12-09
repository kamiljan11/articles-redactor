#!/usr/bin/env python3
"""build_mockup.py: self-contained HTML mockup of an article draft (all images embedded, works offline).

Usage:
  python3 build_mockup.py build article.json out.html [--config config.json]
      -> out.html (mockup) + out.txt (plain text for humanizer_check.py / lt_check.py)
  python3 build_mockup.py pexels "phrase" [n]
      -> JSON list of Pexels photos (needs env PEXELS_API_KEY, your own free key)

Portal name, author and links come from config.json (see config.example.json).
article.json format: examples/article.example.json.
Image "url" may be https://... or a local file path (relative to article.json).
Prints a check report (JSON). Hard errors -> exit code 2.
"""
import base64
import html
import io
import json
import mimetypes
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
UA = {"User-Agent": "Mozilla/5.0 (article-mockup)"}
MONTHS = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia",
          "września", "października", "listopada", "grudnia"]
# 1x1 grey pixel when the author has no avatar
BLANK = "data:image/gif;base64,R0lGODlhAQABAIAAAMzMzAAAACH5BAAAAAAALAAAAAABAAEAAAICRAEAOw=="


def load_bytes(src, base="."):
    if re.match(r"^https?://", src):
        req = urllib.request.Request(src, headers=UA)
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.read(), r.headers.get("content-type", "image/jpeg")
    path = os.path.join(base, os.path.expanduser(src))
    return Path(path).read_bytes(), mimetypes.guess_type(path)[0] or "image/jpeg"


def img_data_uri(src, max_w, base="."):
    data, ctype = load_bytes(src, base)
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("RGB")
        if im.width > max_w:
            im = im.resize((max_w, round(im.height * max_w / im.width)))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80, optimize=True)
        data, ctype = buf.getvalue(), "image/jpeg"
    except ImportError:
        pass  # Pillow is optional: without it the image is embedded as-is
    return f"data:{ctype.split(';')[0]};base64," + base64.b64encode(data).decode()


def plain(text):
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1", text)
    return re.sub(r"\[\[\d+\]\]", "", text).replace("**", "")


def make_inline(portal_url):
    host = re.escape(urllib.parse.urlparse(portal_url).netloc) if portal_url else None

    def inline(text):
        t = html.escape(text, quote=False)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        if host:  # only links to the portal itself become <a>; external links stay in the source list
            t = re.sub(r"\[([^\]]+)\]\((https?://" + host + r"/[^)\s]+)\)", r'<a href="\2">\1</a>', t)
        t = re.sub(r"\[\[(\d+)\]\]", r'<sup class="fn">\1</sup>', t)
        return t
    return inline


def cmd_pexels(query, n=10):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        sys.exit("PEXELS_API_KEY is not set (free key: https://www.pexels.com/api/)")
    url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode(
        {"query": query, "per_page": n, "orientation": "landscape"})
    req = urllib.request.Request(url, headers={**UA, "Authorization": key})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    out = [{"id": p["id"], "photographer": p["photographer"], "alt": p.get("alt"), "width": p["width"],
            "height": p["height"], "page": p["url"], "src": p["src"]["large2x"]} for p in d.get("photos", [])]
    print(json.dumps(out, ensure_ascii=False, indent=1))


def load_config(path):
    if not path:
        path = os.path.join(ROOT, "config.json")
        if not os.path.exists(path):
            path = os.path.join(ROOT, "config.example.json")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def cmd_build(src, out, cfg):
    a = json.loads(Path(src).read_text(encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(src))
    tpl = Path(ROOT, "templates", "mockup.html").read_text(encoding="utf-8")
    portal, author, rules = cfg.get("portal", {}), cfg.get("author", {}), cfg.get("form", {})
    inline = make_inline(portal.get("url", ""))
    errors, warns = [], []

    def safe_img(url, w, label):
        try:
            return img_data_uri(url, w, base)
        except (OSError, ValueError, urllib.error.URLError) as e:  # keep building; the report lists every missing image
            errors.append(f"image {label} not loaded: {e}")
            return ""

    avatar = safe_img(author["avatar"], 160, "avatar") if author.get("avatar") else BLANK
    hero = a["hero"]
    hero_src = safe_img(hero["url"], 1280, "hero")
    imgs = {k: {**v, "src": safe_img(v["url"], 900, k)} for k, v in a.get("images", {}).items()}

    parts, toc, texts, used_fn, h2n = [], [], [a["lead"]], set(), 0
    for b in a["body"]:
        t = b["type"]
        if t == "p":
            parts.append(f"      <p>{inline(b['text'])}</p>")
            texts.append(b["text"])
        elif t == "h2":
            h2n += 1
            parts.append(f'\n      <h2 id="s{h2n}">{html.escape(b["text"])}</h2>')
            toc.append(f'<a href="#s{h2n}"><b>{h2n:02d}</b>{html.escape(b["text"])}</a>')
        elif t in ("ol", "ul"):
            lis = "\n".join(f"        <li>{inline(x)}</li>" for x in b["items"])
            texts += b["items"]
            parts.append(f"      <{t}>\n{lis}\n      </{t}>")
        elif t == "img":
            im = imgs.get(b["key"])
            if not im:
                errors.append(f"missing image {b['key']}")
                continue
            parts.append(f'\n      <figure class="inbody"><img src="{im["src"]}" alt="{html.escape(im["alt"])}">'
                         f'<figcaption>{html.escape(im["caption"])}</figcaption></figure>\n')
        elif t == "quote":
            parts.append(f'\n      <blockquote class="q">{inline(b["text"])}</blockquote>\n')
            texts.append(b["text"])
        elif t == "read":
            read = a.get("reads", {}).get(b["key"]) if b.get("key") else a.get("read")
            if not read:
                errors.append("read block without read data")
                continue
            src_img = safe_img(read["image_url"], 520, "read-also") if read.get("image_url") else ""
            bg = f' style="background:url({src_img}) center/cover"' if src_img else ""
            parts.append(f'\n      <a class="read" href="{html.escape(read["url"])}"><div class="thumb"{bg}></div><div>'
                         f'<small>{html.escape(read.get("category", "CZYTAJ TEŻ"))}</small>'
                         f'<strong>{html.escape(read["title"])}</strong></div></a>\n')
        elif t == "ad":
            parts.append('\n      <div class="ad">REKLAMA</div>\n')
        else:
            errors.append(f"unknown block type {t}")
        for m in re.findall(r"\[\[(\d+)\]\]", json.dumps(b, ensure_ascii=False)):
            used_fn.add(int(m))

    srcs = a.get("sources", [])
    sources_html = "".join(f'<li id="src{i}"><a href="{html.escape(s["url"])}">{html.escape(s["label"])}</a></li>'
                           for i, s in enumerate(srcs, 1))
    for n in used_fn:
        if n < 1 or n > len(srcs):
            errors.append(f"footnote [[{n}]] has no source")
    for i in range(1, len(srcs) + 1):
        if i not in used_fn:
            warns.append(f"source {i} not cited in text")

    y, mth, d = map(int, a["date"].split("-"))
    side = a.get("sidebar", [])
    sidebar_html = "\n".join(f'      <a class="news" href="{html.escape(s.get("url", "#"))}"><div class="t"></div><div>'
                             f'<small>{html.escape(s["date"])}</small><span>{html.escape(s["title"])}</span></div></a>'
                             for s in side)
    name = portal.get("name", "Portal")
    ticker = "".join(f"<span>{html.escape(s['title'])}</span>" for s in side) * 2 or f"<span>{html.escape(name)}</span>"
    links = "".join(f'<a href="{html.escape(link["url"])}" rel="noopener">{html.escape(link["label"])}</a>'
                    for link in author.get("links", []))
    rep = {
        "{{TITLE_SHORT}}": html.escape(a["title"].split(".")[0]), "{{TITLE}}": html.escape(a["title"]),
        "{{CATEGORY}}": html.escape(a.get("category", "")), "{{LEAD}}": html.escape(a["lead"]),
        "{{DATE_PL}}": f"{d} {MONTHS[mth - 1]} {y}", "{{AVATAR}}": avatar, "{{HERO_SRC}}": hero_src,
        "{{HERO_ALT}}": html.escape(hero["alt"]), "{{HERO_CAPTION}}": html.escape(hero["caption"]),
        "{{TOC}}": "\n      " + "\n      ".join(toc) + "\n    ", "{{BODY}}": "\n".join(parts),
        "{{SOURCES}}": sources_html, "{{TAGS}}": "".join(f'<a href="#">#{html.escape(t)}</a>' for t in a.get("tags", [])),
        "{{SIDEBAR}}": sidebar_html, "{{TICKER}}": ticker,
        "{{PORTAL_NAME}}": html.escape(name), "{{PORTAL_LOGO}}": html.escape(portal.get("logo_text", name[:3].upper())),
        "{{AUTHOR_NAME}}": html.escape(author.get("name", "Autor")), "{{AUTHOR_URL}}": html.escape(author.get("page_url", "#")),
        "{{AUTHOR_ROLE}}": html.escape(author.get("role", "")), "{{AUTHOR_BIO}}": html.escape(author.get("bio", "")),
        "{{AUTHOR_LINKS}}": links,
    }
    for k, v in rep.items():
        tpl = tpl.replace(k, v)
    left = re.findall(r"\{\{[A-Z_]+\}\}", tpl)
    if left:
        errors.append(f"unfilled template fields: {left}")

    alltext = " ".join([a["title"]] + [plain(x) for x in texts] + [hero["caption"]])
    dashes = alltext.count("—") + alltext.count("–")
    if dashes:
        errors.append(f"long/en dashes in text: {dashes}")
    tmin, tmax = rules.get("title_chars", [75, 90])
    lmin, lmax = rules.get("lead_chars", [180, 320])
    if not tmin <= len(a["title"]) <= tmax:
        warns.append(f"title {len(a['title'])} chars (target {tmin}-{tmax})")
    if not lmin <= len(a["lead"]) <= lmax:
        warns.append(f"lead {len(a['lead'])} chars (target {lmin}-{lmax})")
    words = len(re.findall(r"\w+", " ".join(plain(x) for x in texts[1:])))
    bold = sum(len(re.findall(r"\w+", m)) for x in texts for m in re.findall(r"\*\*(.+?)\*\*", x))
    want_h2 = rules.get("subheadings")
    if want_h2 and h2n != want_h2:
        warns.append(f"subheadings {h2n} (target {want_h2})")

    Path(out).write_text(tpl, encoding="utf-8")
    Path(os.path.splitext(out)[0] + ".txt").write_text("\n".join(plain(x) for x in texts) + "\n", encoding="utf-8")
    report = {"file": out, "size_kb": round(len(tpl) / 1024), "words": words,
              "bold_pct": round(bold / max(words, 1) * 100, 1), "title_chars": len(a["title"]),
              "lead_chars": len(a["lead"]), "sources": len(srcs), "errors": errors, "warnings": warns,
              "status": "OK" if not errors else "ERRORS"}
    print(json.dumps(report, ensure_ascii=False, indent=1))
    sys.exit(2 if errors else 0)


if __name__ == "__main__":
    argv = sys.argv[1:]
    cfg_path = None
    if "--config" in argv:
        i = argv.index("--config")
        cfg_path = argv[i + 1]
        del argv[i:i + 2]
    if len(argv) >= 2 and argv[0] == "pexels":
        args = argv[1:]
        n = int(args.pop()) if len(args) > 1 and args[-1].isdigit() else 10
        cmd_pexels(" ".join(args), n)
    elif len(argv) == 3 and argv[0] == "build":
        cmd_build(argv[1], argv[2], load_config(cfg_path))
    else:
        print(__doc__)
        sys.exit(1)
