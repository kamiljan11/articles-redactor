#!/usr/bin/env python3
"""fact_table.py: fact-check table for an article: claim | verbatim quote from the source | source | status.

Usage:
  python3 fact_table.py article.json [out.md] [--fetch] [--html out.html] [--config config.json]

article.json needs "sources" (numbered list used by footnotes [[n]]) and "facts":
  "facts": [{"claim": "sentence or number from the article",
             "quote": "exact words copied from the source",
             "source": 1,
             "where": "page 7 / section 3 / table 2 (optional)",
             "status": "VERIFIED | UNVERIFIED | REMOVED",
             "manual_check": "optional: who/when checked the quote by hand (PDF, blocked page)"}]

Checks (exit 2 on any error):
  - every footnote [[n]] in the body has at least one fact with source n,
  - every fact has a non-empty quote and a source number that exists,
  - status is one of VERIFIED, UNVERIFIED, REMOVED,
  - a source domain is not on config "sources.never_cite_domains",
  - with --fetch: the quote really appears on the source page (whitespace and quotes normalised).
    Only http(s) sources are fetched. A source that cannot be read (403, Cloudflare, PDF, network) is an
    error for every VERIFIED fact on it, unless that fact has "manual_check"; it is never bypassed.
"""
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUSES = {"VERIFIED", "UNVERIFIED", "REMOVED"}
UA = {"User-Agent": "Mozilla/5.0 (fact-table checker)"}
MAX_PAGE_BYTES = 10 * 1024 * 1024


def norm(s):
    s = html.unescape(s)
    s = re.sub(r"[„”“\"«»]", '"', s)
    s = re.sub(r"[’‘`]", "'", s)
    s = s.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def page_text(url):
    if not re.match(r"^https?://", url):
        raise ValueError("only http(s) sources are fetched")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        raw = r.read(MAX_PAGE_BYTES + 1)
        ctype = r.headers.get("content-type", "")
    if len(raw) > MAX_PAGE_BYTES:
        raise ValueError("page larger than 10 MB: check by hand")
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        raise ValueError("PDF: check the quote by hand (open the file, Ctrl+F)")
    text = raw.decode("utf-8", errors="replace")
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    return norm(re.sub(r"<[^>]+>", " ", text))


def load_never_cite(config_path=None):
    candidates = [Path(config_path)] if config_path else [ROOT / "config.json", ROOT / "config.example.json"]
    for p in candidates:
        if p.exists():
            if not config_path and p.name == "config.example.json":
                print("warning: no config.json, using config.example.json (example never-cite list)", file=sys.stderr)
            cfg = json.loads(p.read_text(encoding="utf-8"))
            return [d.lower() for d in cfg.get("sources", {}).get("never_cite_domains", [])]
    return []


def safe_url(url):
    """Only http(s) links reach the tables; javascript:, data:, file: become "#"."""
    return url if isinstance(url, str) and re.match(r"^https?://[^\s\"'<>()]+$", url) else "#"


def load_article(path):
    try:
        a = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        sys.exit(f"cannot read {path}: {e}")
    if not isinstance(a, dict):
        sys.exit(f"{path}: top level must be a JSON object")
    sources, facts = a.get("sources", []), a.get("facts", [])
    if not isinstance(sources, list) or not all(
            isinstance(s, dict) and isinstance(s.get("label"), str) and isinstance(s.get("url"), str) for s in sources):
        sys.exit(f"{path}: sources must be a list of objects with text fields label and url")
    if not isinstance(facts, list) or not all(isinstance(f, dict) for f in facts):
        sys.exit(f"{path}: facts must be a list of objects (see examples/article.example.json)")
    return a, sources, facts


def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def html_row(k, f, sources):
    """One <tr>; every value from article.json is escaped, links are http(s) only, status class is from a fixed set."""
    def e(key):
        return html.escape(str(f.get(key) or ""), quote=True)
    src = sources[f["source"] - 1]
    status = f.get("status") if f.get("status") in STATUSES else "INVALID"
    return (f"<tr><td>{k}</td><td>{e('claim')}</td><td>„{e('quote')}”</td>"
            f"<td><a href=\"{html.escape(safe_url(src.get('url')), quote=True)}\" rel=\"noopener\">({f['source']}) "
            f"{html.escape(str(src.get('label', '')), quote=True)}</a></td><td>{e('where')}</td>"
            f"<td class=\"{status}\">{e('status')}</td><td>{e('check')}</td></tr>")


def main():
    args = sys.argv[1:]
    fetch = "--fetch" in args
    if fetch:
        args.remove("--fetch")
    config_path = None
    if "--config" in args:
        i = args.index("--config")
        config_path = args[i + 1]
        del args[i:i + 2]
    html_out = None
    if "--html" in args:
        i = args.index("--html")
        html_out = args[i + 1]
        del args[i:i + 2]
    if not args:
        sys.exit(__doc__)
    a, sources, facts = load_article(args[0])
    md_out = args[1] if len(args) > 1 else None
    errors, warns = [], []

    used = {int(n) for n in re.findall(r"\[\[(\d+)\]\]", json.dumps(a.get("body", []), ensure_ascii=False))}
    cited = {f.get("source") for f in facts if f.get("status") != "REMOVED"}
    verified = {f.get("source") for f in facts if f.get("status") == "VERIFIED"}
    for n in sorted(used - cited):
        errors.append(f"footnote [[{n}]] has no fact with a quote (REMOVED facts do not count)")
    for n in sorted((used & cited) - verified):
        warns.append(f"footnote [[{n}]] is backed only by UNVERIFIED facts: verify or remove the sentence")
    banned = load_never_cite(config_path)
    for i, s in enumerate(sources, 1):
        if safe_url(s.get("url")) == "#":
            errors.append(f"source {i}: url {s.get('url')!r} is not http(s)")
        host = urllib.parse.urlparse(str(s.get("url", ""))).netloc.lower()
        if any(host == d or host.endswith("." + d) for d in banned):
            errors.append(f"source {i} ({host}) is on the never-cite list: find the first-hand original")

    cache = {}
    for k, f in enumerate(facts, 1):
        if not str(f.get("quote") or "").strip():
            errors.append(f"fact {k}: empty quote (copy the exact words from the source)")
        n = f.get("source")
        if not isinstance(n, int) or not 1 <= n <= len(sources):
            errors.append(f"fact {k}: source {n} does not exist")
            continue
        if f.get("status") not in STATUSES:
            errors.append(f"fact {k}: status {f.get('status')!r} not in {sorted(STATUSES)}")
        if fetch and f.get("quote") and f.get("status") != "REMOVED":
            url = sources[n - 1]["url"]
            if url not in cache:
                try:
                    cache[url] = page_text(url)
                except (urllib.error.URLError, OSError, ValueError) as e:
                    cache[url] = e
            got = cache[url]
            if isinstance(got, Exception):
                f["check"] = f"not read: {got}"
                if f.get("manual_check"):
                    f["check"] += f"; by hand: {f['manual_check']}"
                    warns.append(f"fact {k}: source {n} not read automatically, checked by hand ({f['manual_check']})")
                elif f.get("status") == "VERIFIED":
                    errors.append(f"fact {k}: source {n} not read ({got}); open it, confirm the quote and add "
                                  f"\"manual_check\", or set status UNVERIFIED")
            elif norm(f["quote"]) in got:
                f["check"] = "quote found"
            else:
                f["check"] = "QUOTE NOT FOUND"
                errors.append(f"fact {k}: quote not found on {url}")
        if f.get("status") == "UNVERIFIED":
            warns.append(f"fact {k} is UNVERIFIED: rewrite the sentence so it needs no source, or remove it")

    head = "| # | Twierdzenie w tekście | Cytat ze źródła (dosłownie) | Źródło | Miejsce | Status |" + (" Kontrola |" if fetch else "")
    sep = "|---|---|---|---|---|---|" + ("---|" if fetch else "")
    rows = [head, sep]
    for k, f in enumerate(facts, 1):
        n = f.get("source")
        src = sources[n - 1] if isinstance(n, int) and 1 <= n <= len(sources) else {}
        link = f"[{cell(src.get('label', '?'))}]({safe_url(src.get('url'))})"
        row = (f"| {k} | {cell(f.get('claim', ''))} | „{cell(f.get('quote', ''))}” | ({n}) {link} "
               f"| {cell(f.get('where', ''))} | {cell(f.get('status', ''))} |")
        if fetch:
            row += f" {cell(f.get('check', ''))} |"
        rows.append(row)
    table = "\n".join(rows) + "\n"
    if md_out:
        Path(md_out).write_text(f"# Weryfikacja faktów: {a.get('title', '')}\n\n" + table, encoding="utf-8")
    else:
        print(table)

    if html_out:
        trs = "".join(html_row(k, f, sources) for k, f in enumerate(facts, 1)
                      if isinstance(f.get("source"), int) and 1 <= f["source"] <= len(sources))
        Path(html_out).write_text(
            "<!DOCTYPE html><html lang=\"pl\"><meta charset=\"utf-8\"><title>Weryfikacja faktów</title>"
            "<style>body{font-family:system-ui;margin:24px}table{border-collapse:collapse;width:100%}"
            "td,th{border:1px solid #ccd;padding:6px 8px;vertical-align:top;font-size:14px}th{background:#eef}"
            ".VERIFIED{color:#060}.UNVERIFIED{color:#a60}.REMOVED{color:#888}</style>"
            f"<h1>Weryfikacja faktów</h1><p>{html.escape(a.get('title', ''))}</p><table><tr><th>#</th><th>Twierdzenie</th>"
            "<th>Cytat ze źródła</th><th>Źródło</th><th>Miejsce</th><th>Status</th><th>Kontrola</th></tr>"
            f"{trs}</table></html>", encoding="utf-8")

    report = {"facts": len(facts), "sources": len(sources), "footnotes_used": sorted(used),
              "verified": sum(f.get("status") == "VERIFIED" for f in facts), "errors": errors, "warnings": warns,
              "status": "OK" if not errors else "ERRORS"}
    print(json.dumps(report, ensure_ascii=False, indent=1), file=sys.stderr)
    sys.exit(2 if errors else 0)


if __name__ == "__main__":
    main()
