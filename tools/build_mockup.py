#!/usr/bin/env python3
"""build_mockup.py: self-contained HTML mockup of an article draft (all images embedded, works offline).

Usage:
  python3 build_mockup.py build article.json out.html [--config config.json]
      -> out.html (mockup) + out.txt (plain text for humanizer_check.py / lt_check.py)
  python3 build_mockup.py pexels "phrase" [n]
      -> JSON list of Pexels photos (needs env PEXELS_API_KEY, your own free key)

Portal name, author and links come from config.json (see config.example.json).
article.json format: examples/article.example.json.
Image "url" is https://... or a file inside the article's folder (or the repo, for the author avatar).
Links must be http(s); anything else is replaced by "#" and reported.
Prints a check report (JSON). Hard errors -> exit code 2.
"""
import base64
import datetime
import html
import io
import json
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
MAX_IMAGE_BYTES = 15 * 1024 * 1024
MONTHS = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia",
          "września", "października", "listopada", "grudnia"]
# 1x1 grey pixel when the author has no avatar
BLANK = "data:image/gif;base64,R0lGODlhAQABAIAAAMzMzAAAACH5BAAAAAAALAAAAAABAAEAAAICRAEAOw=="
MAGIC = [(b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF87a", "image/gif"),
         (b"GIF89a", "image/gif")]


class InputError(ValueError):
    """article.json or config.json is missing a field or has a bad value."""


def esc(value):
    return html.escape(str(value), quote=True)


def safe_href(url, errors, label):
    """Only http(s) links and in-page anchors reach the mockup; javascript:, data:, file: do not."""
    if url == "#" or re.match(r"^https?://[^\s\"'<>]+$", url or ""):
        return url
    errors.append(f"{label}: link {url!r} is not http(s), replaced by #")
    return "#"


def image_type(data):
    for magic, ctype in MAGIC:
        if data.startswith(magic):
            return ctype
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def read_limited(stream):
    data = stream.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError(f"larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB")
    return data


def load_bytes(src, roots):
    """Fetch an https image or read a local file that lies inside one of `roots` (no ../, ~ or absolute escapes)."""
    if re.match(r"^https?://", src):
        req = urllib.request.Request(src, headers=UA)
        with urllib.request.urlopen(req, timeout=40) as r:
            return read_limited(r)
    for root in roots:
        real_root = os.path.realpath(root)
        path = os.path.realpath(os.path.join(root, src))
        if os.path.commonpath([path, real_root]) == real_root and os.path.isfile(path):
            with open(path, "rb") as f:
                return read_limited(f)
    raise ValueError(f"local file {src!r} not found inside the article folder")


def img_data_uri(src, max_w, roots):
    data = load_bytes(src, roots)
    ctype = image_type(data)
    if not ctype:
        raise ValueError("not a PNG, JPEG, GIF or WebP image")
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("RGB")
        if im.width > max_w:
            im = im.resize((max_w, round(im.height * max_w / im.width)))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80, optimize=True)
        data, ctype = buf.getvalue(), "image/jpeg"
    except ImportError:
        pass  # Pillow is optional: without it the checked image is embedded as-is
    return f"data:{ctype};base64," + base64.b64encode(data).decode()


def plain(text):
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1", text)
    return re.sub(r"\[\[\d+\]\]", "", text).replace("**", "")


def make_inline(portal_url):
    host = re.escape(urllib.parse.urlparse(portal_url).netloc) if portal_url else None

    def link(m):
        return f'<a href="{esc(html.unescape(m.group(2)))}">{m.group(1)}</a>'

    def inline(text):
        t = html.escape(text, quote=True)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        if host:  # only links to the portal itself become <a>; external links stay in the source list
            t = re.sub(r"\[([^\]]+)\]\((https?://" + host + r"/[^)\s]+)\)", link, t)
        return re.sub(r"\[\[(\d+)\]\]", r'<sup class="fn">\1</sup>', t)
    return inline


def validate(a):
    for key in ("title", "lead", "date", "hero", "body"):
        if key not in a:
            raise InputError(f"article.json: missing field {key!r} (see examples/article.example.json)")
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(a["date"])):
            raise ValueError
        datetime.date.fromisoformat(str(a["date"]))
    except ValueError:
        raise InputError(f"article.json: date {a['date']!r} must be a real date YYYY-MM-DD") from None
    for key in ("url", "alt", "caption"):
        if key not in a["hero"]:
            raise InputError(f"article.json: hero is missing {key!r}")
    if not isinstance(a["body"], list):
        raise InputError("article.json: body must be a list of blocks")


class Builder:
    """Collects errors/warnings while rendering one article; the report is the only output besides files."""

    def __init__(self, article, cfg, base):
        self.a, self.cfg, self.roots = article, cfg, [base, ROOT]
        self.inline = make_inline(cfg.get("portal", {}).get("url", ""))
        self.errors, self.warns = [], []
        self.toc, self.texts, self.used_fn, self.h2n = [], [article["lead"]], set(), 0

    def img(self, url, width, label):
        try:
            return img_data_uri(url, width, self.roots)
        except (OSError, ValueError, urllib.error.URLError) as e:  # keep building; the report lists every missing image
            self.errors.append(f"image {label} not loaded: {e}")
            return ""

    def block(self, b, imgs):
        t = b.get("type")
        if t == "p":
            self.texts.append(b["text"])
            return f"      <p>{self.inline(b['text'])}</p>"
        if t == "h2":
            self.h2n += 1
            self.toc.append(f'<a href="#s{self.h2n}"><b>{self.h2n:02d}</b>{esc(b["text"])}</a>')
            return f'\n      <h2 id="s{self.h2n}">{esc(b["text"])}</h2>'
        if t in ("ol", "ul"):
            self.texts += b["items"]
            lis = "\n".join(f"        <li>{self.inline(x)}</li>" for x in b["items"])
            return f"      <{t}>\n{lis}\n      </{t}>"
        if t == "img":
            return self.img_block(imgs.get(b.get("key")), b.get("key"))
        if t == "quote":
            self.texts.append(b["text"])
            return f'\n      <blockquote class="q">{self.inline(b["text"])}</blockquote>\n'
        if t == "read":
            return self.read_block(b)
        if t == "ad":
            return '\n      <div class="ad">REKLAMA</div>\n'
        self.errors.append(f"unknown block type {t}")
        return ""

    def img_block(self, im, key):
        if not im:
            self.errors.append(f"missing image {key}")
            return ""
        return (f'\n      <figure class="inbody"><img src="{im["src"]}" alt="{esc(im["alt"])}">'
                f'<figcaption>{esc(im["caption"])}</figcaption></figure>\n')

    def read_block(self, b):
        read = self.a.get("reads", {}).get(b["key"]) if b.get("key") else self.a.get("read")
        if not read:
            self.errors.append("read block without read data")
            return ""
        src = self.img(read["image_url"], 520, "read-also") if read.get("image_url") else ""
        bg = f' style="background:url({src}) center/cover"' if src else ""
        href = esc(safe_href(read["url"], self.errors, "read"))
        return (f'\n      <a class="read" href="{href}"><div class="thumb"{bg}></div><div>'
                f'<small>{esc(read.get("category", "CZYTAJ TEŻ"))}</small><strong>{esc(read["title"])}</strong></div></a>\n')

    def body(self):
        imgs = {k: {**v, "src": self.img(v["url"], 900, k)} for k, v in self.a.get("images", {}).items()}
        parts = []
        for b in self.a["body"]:
            parts.append(self.block(b, imgs))
            self.used_fn.update(int(m) for m in re.findall(r"\[\[(\d+)\]\]", json.dumps(b, ensure_ascii=False)))
        return "\n".join(p for p in parts if p)

    def sources(self):
        srcs = self.a.get("sources", [])
        for n in self.used_fn:
            if n < 1 or n > len(srcs):
                self.errors.append(f"footnote [[{n}]] has no source")
        for i in range(1, len(srcs) + 1):
            if i not in self.used_fn:
                self.warns.append(f"source {i} not cited in text")
        return "".join(f'<li id="src{i}"><a href="{esc(safe_href(s["url"], self.errors, f"source {i}"))}">'
                       f'{esc(s["label"])}</a></li>' for i, s in enumerate(srcs, 1))

    def chrome(self):
        """Portal frame: sidebar, ticker, author box."""
        portal, author = self.cfg.get("portal", {}), self.cfg.get("author", {})
        side = self.a.get("sidebar", [])
        name = portal.get("name", "Portal")
        links = "".join(f'<a href="{esc(safe_href(lk["url"], self.errors, "author link"))}" rel="noopener">'
                        f'{esc(lk["label"])}</a>' for lk in author.get("links", []))
        return {
            "{{SIDEBAR}}": "\n".join(
                f'      <a class="news" href="{esc(safe_href(s.get("url", "#"), self.errors, "sidebar"))}">'
                f'<div class="t"></div><div><small>{esc(s["date"])}</small><span>{esc(s["title"])}</span></div></a>'
                for s in side),
            "{{TICKER}}": "".join(f"<span>{esc(s['title'])}</span>" for s in side) * 2 or f"<span>{esc(name)}</span>",
            "{{PORTAL_NAME}}": esc(name), "{{PORTAL_LOGO}}": esc(portal.get("logo_text", name[:3].upper())),
            "{{AUTHOR_NAME}}": esc(author.get("name", "Autor")),
            "{{AUTHOR_URL}}": esc(safe_href(author.get("page_url", "#"), self.errors, "author page")),
            "{{AUTHOR_ROLE}}": esc(author.get("role", "")), "{{AUTHOR_BIO}}": esc(author.get("bio", "")),
            "{{AUTHOR_LINKS}}": links,
            "{{AVATAR}}": self.img(author["avatar"], 160, "avatar") if author.get("avatar") else BLANK,
        }

    def check_form(self):
        a, rules = self.a, self.cfg.get("form", {})
        alltext = " ".join([a["title"]] + [plain(x) for x in self.texts] + [a["hero"]["caption"]])
        dashes = alltext.count("—") + alltext.count("–")
        if dashes:
            self.errors.append(f"long/en dashes in text: {dashes}")
        tmin, tmax = rules.get("title_chars", [75, 90])
        lmin, lmax = rules.get("lead_chars", [180, 320])
        if not tmin <= len(a["title"]) <= tmax:
            self.warns.append(f"title {len(a['title'])} chars (target {tmin}-{tmax})")
        if not lmin <= len(a["lead"]) <= lmax:
            self.warns.append(f"lead {len(a['lead'])} chars (target {lmin}-{lmax})")
        want_h2 = rules.get("subheadings")
        if want_h2 and self.h2n != want_h2:
            self.warns.append(f"subheadings {self.h2n} (target {want_h2})")

    def render(self, tpl):
        a, hero = self.a, self.a["hero"]
        y, mth, d = map(int, a["date"].split("-"))
        rep = {
            "{{TITLE_SHORT}}": esc(a["title"].split(".")[0]), "{{TITLE}}": esc(a["title"]),
            "{{CATEGORY}}": esc(a.get("category", "")), "{{LEAD}}": esc(a["lead"]),
            "{{DATE_PL}}": f"{d} {MONTHS[mth - 1]} {y}", "{{HERO_SRC}}": self.img(hero["url"], 1280, "hero"),
            "{{HERO_ALT}}": esc(hero["alt"]), "{{HERO_CAPTION}}": esc(hero["caption"]),
            "{{BODY}}": self.body(), "{{SOURCES}}": self.sources(),
            "{{TAGS}}": "".join(f'<a href="#">#{esc(t)}</a>' for t in a.get("tags", [])),
            **self.chrome(),
        }
        rep["{{TOC}}"] = "\n      " + "\n      ".join(self.toc) + "\n    "
        pattern = r"\{\{[A-Z_]+\}\}"
        left = sorted(set(re.findall(pattern, tpl)) - set(rep))
        # one pass: a value that contains "{{BODY}}" stays text and is never expanded into markup
        tpl = re.sub(pattern, lambda m: rep.get(m.group(0), m.group(0)), tpl)
        if left:
            self.errors.append(f"unfilled template fields: {left}")
        self.check_form()
        return tpl

    def report(self, out, tpl):
        words = len(re.findall(r"\w+", " ".join(plain(x) for x in self.texts[1:])))
        bold = sum(len(re.findall(r"\w+", m)) for x in self.texts for m in re.findall(r"\*\*(.+?)\*\*", x))
        return {"file": out, "size_kb": round(len(tpl) / 1024), "words": words,
                "bold_pct": round(bold / max(words, 1) * 100, 1), "title_chars": len(self.a["title"]),
                "lead_chars": len(self.a["lead"]), "sources": len(self.a.get("sources", [])),
                "errors": self.errors, "warnings": self.warns, "status": "OK" if not self.errors else "ERRORS"}


def cmd_build(src, out, cfg):
    try:
        a = json.loads(Path(src).read_text(encoding="utf-8"))
        validate(a)
    except (OSError, json.JSONDecodeError, InputError) as e:
        print(json.dumps({"file": out, "errors": [str(e)], "status": "ERRORS"}, ensure_ascii=False, indent=1))
        sys.exit(2)
    b = Builder(a, cfg, os.path.dirname(os.path.abspath(src)))
    tpl = b.render(Path(ROOT, "templates", "mockup.html").read_text(encoding="utf-8"))
    Path(out).write_text(tpl, encoding="utf-8")
    Path(os.path.splitext(out)[0] + ".txt").write_text("\n".join(plain(x) for x in b.texts) + "\n", encoding="utf-8")
    print(json.dumps(b.report(out, tpl), ensure_ascii=False, indent=1))
    sys.exit(2 if b.errors else 0)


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
            print("warning: no config.json, using config.example.json (example portal and author)", file=sys.stderr)
    return json.loads(Path(path).read_text(encoding="utf-8"))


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
