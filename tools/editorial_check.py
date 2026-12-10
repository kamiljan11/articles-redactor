#!/usr/bin/env python3
"""editorial_check.py: editorial checks of an article draft before it goes to the CMS.

Ideas adapted from arkadieus/wirtualny-dziennikarz (MIT, (c) 2026 Arkadiusz Dworak), dziennikarz/kontrola.py.
Here the article is JSON (examples/article.example.json): it is read as data, never executed.

Usage:
  python3 editorial_check.py article.json [--series DIR | --no-series] [--config config.json] [--json]

Exit code: 0 = OK, 1 = warnings (the draft may go to the CMS, warnings go to the report),
           2 = STOP (do not save the draft until a person decides).

Checks (rules live in config.json, section "editorial"; see config.example.json):
  STOP  sensitive topic      text matches editorial.sensitive and the article has no "sensitive_approved": true
  STOP  personal data        PESEL (valid checksum), phone number, e-mail in the text, unless the exact string is
                             listed in the article's "editorial_allow"; toll-free 800/801 lines and e-mails in
                             editorial.public_contact_domains are public contacts and pass
  STOP  repeat in the series subheading, "Lekcja:" sentence or photo place shared with another article JSON
                             under --series (default: config paths.workdir). Another version of the same article
                             (same title, or same file name after the YYYY-MM-DD- prefix) is not a repeat.
  STOP  no series folder     neither --series nor paths.workdir points to an existing folder: the repeat check
                             cannot run, so it stops (fail closed). An article outside any series: --no-series.
  warn  accusing title       title matches editorial.accusing and has no question mark
  warn  no official source   no source URL matches editorial.official_sources
"""
import itertools
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MAX_SERIES_FILES = 500  # a workdir pointed at $HOME by mistake must not scan the whole disk
MAX_FILE_BYTES = 2 * 1024 * 1024

# 600 700 800 / 600-700-800 / +48 600 700 800 / +48600700800 / 600700800 (a 9-digit run starting 4-8 = PL mobile)
# / 17 853 12 34 (landline: area code + 7 digits)
PHONE = re.compile(r"(?<![\d+])(?:\+48[ -]?)?\d{3}[ -]\d{3}[ -]\d{3}(?!\d)|(?<![\d+])\+48\d{9}(?!\d)"
                   r"|(?<![\d+])(?<!\d[.,])[4-8]\d{8}(?!\d)(?![.,]\d)"
                   r"|(?<![\d+])(?:\+48[ -]?)?\(?\d{2}\)?[ -]\d{3}[ -]\d{2}[ -]\d{2}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
ELEVEN = re.compile(r"(?<!\d)\d{11}(?!\d)")
DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}-")
TOLL_FREE = re.compile(r"^(?:\+48[ -]?)?80[01]")
LESSON = re.compile(r"Lekcja:\s*([^.!?]+[.!?]?)")
MARKUP = re.compile(r"\*\*|__|\[([^\]]*)\]\([^)]*\)")


class InputError(ValueError):
    """article.json or config.json is missing a field or has a bad value."""


# What a bad article or rules file can raise inside check(): all of it is STOP (exit 2), never a crash that reads as
# exit 1 ("warnings only").
CHECK_ERRORS = (InputError, OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, AttributeError, re.error,
                RecursionError)


def plain(text):
    """Markdown-lite (**bold**, [label](url)) -> plain text with single spaces."""
    text = MARKUP.sub(lambda m: m.group(1) or "", str(text))
    return re.sub(r"\s+", " ", text).strip()


def block_texts(block):
    kind = block.get("type")
    if kind in ("p", "h2", "h3", "quote"):
        return [plain(block.get("text", ""))]
    if kind in ("ol", "ul"):
        return [plain(item) for item in block.get("items", [])]
    return []


def article_text(article):
    """Everything the reader sees: title, lead, body, photo alt/caption, source labels."""
    parts = [plain(article.get("title", "")), plain(article.get("lead", ""))]
    for block in article.get("body", []):
        parts.extend(block_texts(block))
    hero = article.get("hero") or {}
    parts += [plain(hero.get("alt", "")), plain(hero.get("caption", ""))]
    for image in (article.get("images") or {}).values() if isinstance(article.get("images"), dict) else []:
        if isinstance(image, dict):
            parts += [plain(image.get("alt", "")), plain(image.get("caption", ""))]
    parts += [plain(s.get("label", "")) for s in article.get("sources") or [] if isinstance(s, dict)]
    return " ".join(p for p in parts if p)


def headings(article, fixed):
    fixed = {f.strip().lower() for f in fixed}
    found = {plain(b.get("text", "")).lower() for b in article.get("body", []) if b.get("type") in ("h2", "h3")}
    return found - fixed - {""}


def lessons(article):
    out = set()
    for block in article.get("body", []):
        for text in block_texts(block):
            out.update(m.group(1).strip().lower() for m in LESSON.finditer(text))
    return out


def photo_places(article, places):
    """Names of configured places that the hero photo shows (by its alt text and caption)."""
    hero = article.get("hero") or {}
    seen = " ".join(str(hero.get(k, "")) for k in ("alt", "caption"))
    return {name for name, pattern in places if re.search(pattern, seen, re.I)}


def pesel_ok(digits):
    weights = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
    total = sum(int(d) * w for d, w in zip(digits, weights))
    return (10 - total % 10) % 10 == int(digits[10])


def personal_data(text, allowed, public_domains=None):
    hits = []
    for m in ELEVEN.finditer(text):
        if pesel_ok(m.group(0)):
            hits.append((m.group(0), "PESEL"))
    hits += [(m.group(0), "numer telefonu") for m in PHONE.finditer(text) if not TOLL_FREE.match(m.group(0))]
    for m in EMAIL.finditer(text):
        domain = m.group(0).rsplit("@", 1)[1]
        if not (public_domains and public_domains.search(domain)):
            hits.append((m.group(0), "adres e-mail"))
    return sorted({(value, kind) for value, kind in hits if value not in allowed})


def same_article(path_a, a, path_b, b):
    """Another version of the same text: same title, or same file name once the date prefix is removed."""
    if plain(a.get("title", "")).lower() == plain(b.get("title", "")).lower():
        return True
    return slug(path_a) == slug(path_b)


def slug(path):
    """File name without the date prefix; for the kit's own layout (<slug>/article.json) the folder name."""
    path = Path(path).resolve()
    return DATE_PREFIX.sub("", path.parent.name if path.stem == "article" else path.stem)


def load_json(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise InputError(f"{path}: plik większy niż {MAX_FILE_BYTES} bajtów")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise InputError(f"{path}: niepoprawny JSON ({e})") from e


def series_articles(series_dir, current):
    """Other article JSON files in the series folder (any *.json with a title and a body)."""
    current = Path(current).resolve()
    found = list(itertools.islice(Path(series_dir).rglob("*.json"), MAX_SERIES_FILES + 1))
    truncated = len(found) > MAX_SERIES_FILES
    out = []
    for path in sorted(found[:MAX_SERIES_FILES]):
        if path.resolve() == current or not path.is_file():
            continue
        try:
            data = load_json(path)
        except (InputError, OSError, UnicodeDecodeError, RecursionError):
            continue  # not an article (or unreadable): the series check only compares articles
        if isinstance(data, dict) and data.get("title") and isinstance(data.get("body"), list):
            out.append((path, data))
    return out, truncated


def validate(article):
    """Shape check: a broken article is an input error (exit 2, STOP), never a crash that could read as exit 1."""
    if not isinstance(article, dict) or not article.get("title") or not isinstance(article.get("body"), list):
        raise InputError("article.json: brak title albo body (lista bloków)")
    for i, block in enumerate(article["body"]):
        if not isinstance(block, dict):
            raise InputError(f"article.json: body[{i}] nie jest obiektem z polem type")
        if block.get("type") in ("ol", "ul") and not isinstance(block.get("items", []), list):
            raise InputError(f"article.json: body[{i}].items nie jest listą")
    if not isinstance(article.get("hero") or {}, dict):
        raise InputError("article.json: hero nie jest obiektem")
    if not isinstance(article.get("sources") or [], list) or not isinstance(article.get("editorial_allow") or [], list):
        raise InputError("article.json: sources i editorial_allow muszą być listami")


RULE_KEYS = ("sensitive", "accusing", "official_sources")


def compile_rule(rules, key):
    pattern = rules.get(key)
    if not pattern:
        return None
    try:
        return re.compile(pattern, re.I)
    except re.error as e:
        raise InputError(f"config editorial.{key}: zły regex ({e})") from e


def check(article, cfg, article_path, series_dir=None, skip_series=False):
    """Returns (stops, warnings): lists of messages in Polish for the author.

    No series folder is a STOP, not a warning: a repeat check that silently did not run looks like a clean pass.
    skip_series (--no-series) is the person's explicit "this article belongs to no series".
    """
    rules = cfg.get("editorial") or {}
    validate(article)
    text = article_text(article)
    stops, warns = [], []
    missing = [k for k in (*RULE_KEYS, "photo_places") if k not in rules]  # absent = forgotten; an empty string = switched off on purpose
    if missing:
        warns.append(f"Brak reguł editorial.{', editorial.'.join(missing)} w konfiguracji: te kontrole są wyłączone. "
                     "Skopiuj sekcję editorial z przykładowej konfiguracji.")

    sensitive = compile_rule(rules, "sensitive")
    if sensitive and not article.get("sensitive_approved"):
        hits = sorted({m.group(0).lower() for m in sensitive.finditer(text)})
        if hits:
            stops.append(f"Temat wrażliwy ({', '.join(hits[:6])}): potrzebna decyzja redakcji. "
                         'Po jej zgodzie dopisz w article.json "sensitive_approved": true.')

    allowed = set(article.get("editorial_allow") or [])
    for value, kind in personal_data(text, allowed, compile_rule(rules, "public_contact_domains")):
        stops.append(f"Możliwe dane osobowe: {value} ({kind}). Usuń albo, jeśli to publiczny kontakt "
                     'instytucji, dopisz dokładnie ten ciąg do "editorial_allow" w article.json.')

    accusing = compile_rule(rules, "accusing")
    title = plain(article.get("title", ""))
    if accusing and "?" not in title:
        m = accusing.search(title)
        if m:
            warns.append(f"Tytuł oskarża wprost ({m.group(0)}): dokument musi to potwierdzić albo dodaj pytajnik.")

    official = compile_rule(rules, "official_sources")
    if official:
        urls = " ".join(str(s.get("url", "")) for s in article.get("sources", []) if isinstance(s, dict))
        if not official.search(urls):
            warns.append("Żadne źródło nie jest dokumentem urzędowym: relacja mediów to sygnał, nie źródło.")

    if skip_series:
        warns.append("Kontrolę powtórzeń w serii pominięto na życzenie (--no-series).")
    elif series_dir and Path(series_dir).is_dir():
        fixed = rules.get("series_fixed_headings") or []
        places = rules.get("photo_places") or []
        mine_h, mine_l, mine_p = headings(article, fixed), lessons(article), photo_places(article, places)
        others, truncated = series_articles(series_dir, article_path)
        if truncated:
            warns.append(f"Folder serii {series_dir} ma ponad {MAX_SERIES_FILES} plików JSON: sprawdzono tylko "
                         f"{MAX_SERIES_FILES}, powtórki mogą umknąć. Wskaż folder z samymi artykułami serii.")
        for path, other in others:
            if same_article(article_path, article, path, other):
                continue  # an older or newer version of this article, not a repeat (CMS duplicates: cms.ensure_new)
            name = path.relative_to(series_dir).as_posix()
            same_h = mine_h & headings(other, fixed)
            same_l = mine_l & lessons(other)
            same_p = mine_p & photo_places(other, places)
            if same_h:
                stops.append(f"Śródtytuł powtórzony z {name}: {'; '.join(sorted(same_h))}")
            if same_l:
                stops.append(f"Lekcja powtórzona z {name}: {'; '.join(sorted(same_l))}")
            if same_p:
                stops.append(f"Zdjęcie: to samo miejsce co w {name} ({', '.join(sorted(same_p))}). Wybierz inny kadr.")
    elif series_dir:
        stops.append(f"Nie ma folderu serii {series_dir}: powtórzeń nie da się sprawdzić. Załóż folder, wskaż "
                     "właściwy (--series albo paths.workdir) albo, gdy artykuł nie należy do serii, użyj --no-series.")
    else:
        stops.append("Nie podano folderu serii (--series albo paths.workdir): powtórzeń nie da się sprawdzić. "
                     "Wskaż folder albo, gdy artykuł nie należy do serii, użyj --no-series.")
    return stops, warns


def load_config(path):
    if not path:
        path = ROOT / "config.json"
        if not path.exists():
            path = ROOT / "config.example.json"
            print("warning: no config.json, using config.example.json", file=sys.stderr)
    return load_json(path)


def main(argv):
    as_json = "--json" in argv
    skip_series = "--no-series" in argv
    argv = [a for a in argv if a not in ("--json", "--no-series")]
    opts = {}
    for flag in ("--series", "--config"):
        if flag in argv:
            i = argv.index(flag)
            if i + 1 >= len(argv):
                print(__doc__)
                return 2
            opts[flag] = argv[i + 1]
            del argv[i:i + 2]
    if len(argv) != 1 or (skip_series and "--series" in opts):
        print(__doc__)
        return 2
    try:
        cfg = load_config(opts.get("--config"))
        series = opts.get("--series") or (cfg.get("paths") or {}).get("workdir")
        series = os.path.expanduser(series) if series else None
        stops, warns = check(load_json(argv[0]), cfg, argv[0], series, skip_series)
    except InputError as e:
        print(f"BŁĄD: {e}", file=sys.stderr)
        return 2
    except CHECK_ERRORS as e:  # fail closed: STOP (2), never "warnings only" (1)
        print(f"BŁĄD kontroli ({type(e).__name__}: {e}): traktuj jak STOP", file=sys.stderr)
        return 2
    code = 2 if stops else (1 if warns else 0)
    if as_json:
        print(json.dumps({"exit": code, "stop": stops, "warn": warns}, ensure_ascii=False, indent=1))
    else:
        print(f"KONTROLA REDAKCYJNA: {argv[0]}")
        for s in stops:
            print("  STOP:", s)
        for w in warns:
            print("  uwaga:", w)
        if code == 0:
            print("  OK: brak uwag")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
