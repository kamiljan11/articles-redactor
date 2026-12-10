"""Offline tests for the tools. Run: python3 -m unittest discover -s tests -v

Hermetic: every call passes --config config.example.json, so a filled-in local config.json never changes the result.
"""
import functools
import http.server
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
EXAMPLE = ROOT / "examples" / "article.example.json"
CONFIG = ROOT / "config.example.json"


def run(*args):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=ROOT, check=False)


def build(article, out):
    return run(TOOLS / "build_mockup.py", "build", article, out, "--config", CONFIG)


def facts(article, *extra):
    return run(TOOLS / "fact_table.py", article, *extra, "--config", CONFIG)


class TempArticle:
    """Copy of the example article (and its images) in a temp dir, with optional overrides."""

    def __init__(self, **changes):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        (d / "img").mkdir()
        for img in (ROOT / "examples" / "img").iterdir():
            (d / "img" / img.name).write_bytes(img.read_bytes())
        self.data = {**json.loads(EXAMPLE.read_text(encoding="utf-8")), **changes}
        self.path = d / "article.json"
        self.save()
        self.root = d

    def save(self):
        self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.dir.cleanup()


class LocalSite:
    """Tiny HTTP server on 127.0.0.1 serving one folder, for --fetch tests without internet."""

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            """Silence per-request logs so test output stays readable."""

    def __init__(self, folder):
        handler = functools.partial(self.QuietHandler, directory=str(folder))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


class BuildMockup(unittest.TestCase):
    def test_builds_example_offline(self):
        with TempArticle() as t:
            out = t.root / "makieta.html"
            r = build(t.path, out)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(json.loads(r.stdout)["status"], "OK")
            page = out.read_text(encoding="utf-8")
            self.assertNotIn("{{", page)
            self.assertIn("data:image/", page)
            self.assertIn('<sup class="fn">1</sup>', page)
            self.assertTrue((t.root / "makieta.txt").exists())

    def test_long_dash_is_an_error(self):
        with TempArticle() as t:
            t.data["body"].append({"type": "p", "text": "Zdanie z myślnikiem — takim."})
            t.save()
            r = build(t.path, t.root / "m.html")
            self.assertEqual(r.returncode, 2)
            self.assertIn("dashes", r.stdout)

    def test_missing_image_is_reported(self):
        with TempArticle(hero={"url": "img/missing.png", "alt": "x", "caption": "y"}) as t:
            r = build(t.path, t.root / "m.html")
            self.assertEqual(r.returncode, 2)
            self.assertIn("image hero not loaded", r.stdout)

    def test_local_file_outside_article_folder_is_refused(self):
        with tempfile.NamedTemporaryFile("w", suffix=".png", delete=False) as secret:
            secret.write("SECRET_CANARY=abc123")
        with TempArticle(hero={"url": secret.name, "alt": "x", "caption": "y"}) as t:
            out = t.root / "m.html"
            r = build(t.path, out)
            self.assertEqual(r.returncode, 2)
            self.assertIn("not found inside the article folder", r.stdout)
            self.assertNotIn("U0VDUkVU", out.read_text(encoding="utf-8"))  # base64 of "SECRET"
        Path(secret.name).unlink()

    def test_non_image_inside_folder_is_refused(self):
        with TempArticle(hero={"url": "notes.png", "alt": "x", "caption": "y"}) as t:
            (t.root / "notes.png").write_text("plain text pretending to be an image")
            r = build(t.path, t.root / "m.html")
            self.assertEqual(r.returncode, 2)
            self.assertIn("not a PNG, JPEG, GIF or WebP image", r.stdout)

    def test_portal_link_cannot_inject_attributes(self):
        with TempArticle() as t:
            evil = '[klik](https://example-portal.pl/a"onmouseover="alert(1))'
            t.data["body"].append({"type": "p", "text": evil})
            t.save()
            out = t.root / "m.html"
            build(t.path, out)
            page = out.read_text(encoding="utf-8")
            self.assertNotIn('"onmouseover=', page)
            self.assertNotIn("onmouseover=\"alert", page)

    def test_javascript_links_are_replaced(self):
        with TempArticle(sources=[{"label": "zła", "url": "javascript:alert(1)"},
                                  {"label": "dobra", "url": "https://example.org/x"}]) as t:
            out = t.root / "m.html"
            r = build(t.path, out)
            self.assertEqual(r.returncode, 2)
            self.assertIn("is not http(s), replaced by #", r.stdout)
            self.assertNotIn("javascript:", out.read_text(encoding="utf-8"))

    def test_missing_date_gives_clear_error(self):
        with TempArticle() as t:
            del t.data["date"]
            t.save()
            r = build(t.path, t.root / "m.html")
            self.assertEqual(r.returncode, 2)
            self.assertIn("missing field 'date'", r.stdout)
            self.assertNotIn("Traceback", r.stderr)


    def test_placeholder_in_value_is_not_expanded(self):
        with TempArticle() as t:
            t.data["hero"]["alt"] = "{{BODY}}"
            t.data["body"].append({"type": "p", "text": "[a](https://example-portal.pl/onload=alert`1`//)"})
            t.save()
            out = t.root / "m.html"
            build(t.path, out)
            page = out.read_text(encoding="utf-8")
            self.assertIn('alt="{{BODY}}"', page)
            self.assertEqual(page.count('href="https://example-portal.pl/onload'), 1)

    def test_impossible_date_is_refused(self):
        for bad in ("2026-00-15", "2026-13-01", "2026-02-30", "20261209", "2026-W50-3"):
            with TempArticle(date=bad) as t:
                r = build(t.path, t.root / "m.html")
                self.assertEqual(r.returncode, 2, bad)
                self.assertIn("must be a real date", r.stdout)
                self.assertNotIn("Traceback", r.stderr)


class FactTable(unittest.TestCase):
    def test_example_table_ok(self):
        with TempArticle() as t:
            md = t.root / "fakty.md"
            r = facts(t.path, md, "--html", t.root / "fakty.html")
            self.assertEqual(r.returncode, 0, r.stderr)
            table = md.read_text(encoding="utf-8")
            self.assertIn("Cytat ze źródła (dosłownie)", table)
            self.assertIn("„Example Domain”", table)
            self.assertIn("VERIFIED", (t.root / "fakty.html").read_text(encoding="utf-8"))

    def test_explicit_example_config_gives_no_missing_config_warning(self):
        with TempArticle() as t:
            r = facts(t.path)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("no config.json", r.stderr)

    def test_footnote_without_fact_fails(self):
        a = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        with TempArticle(facts=a["facts"][:1]) as t:
            r = facts(t.path)
            self.assertEqual(r.returncode, 2)
            self.assertIn("footnote [[2]] has no fact", r.stderr)

    def test_footnote_backed_only_by_removed_fact_fails(self):
        a = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        fs = [dict(f) for f in a["facts"]]
        for f in fs:
            if f["source"] == 2:
                f["status"] = "REMOVED"
        with TempArticle(facts=fs) as t:
            r = facts(t.path)
            self.assertEqual(r.returncode, 2)
            self.assertIn("footnote [[2]] has no fact", r.stderr)

    def test_footnote_backed_only_by_unverified_fact_warns(self):
        a = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        fs = [dict(f, status="UNVERIFIED") if f["source"] == 2 else f for f in a["facts"]]
        with TempArticle(facts=fs) as t:
            r = facts(t.path)
            self.assertIn("footnote [[2]] is backed only by UNVERIFIED", r.stderr + r.stdout)

    def test_empty_quote_and_bad_status_fail(self):
        bad = [{"claim": "x", "quote": "", "source": 1, "status": "OK"},
               {"claim": "y", "quote": "z", "source": 2, "status": "VERIFIED"}]
        with TempArticle(facts=bad) as t:
            r = facts(t.path)
            self.assertEqual(r.returncode, 2)
            self.assertIn("empty quote", r.stderr)
            self.assertIn("status", r.stderr)

    def test_fetch_finds_and_misses_quote(self):
        with TempArticle() as t, LocalSite(t.root) as site:
            (t.root / "zrodlo.html").write_text(
                "<html><body><p>Liczba   wyniosła „3 252 247 zł” w 2025 r.</p></body></html>", encoding="utf-8")
            url = f"{site.url}/zrodlo.html"
            t.data.update(sources=[{"label": "A", "url": url}, {"label": "B", "url": url}],
                          facts=[{"claim": "a", "quote": "Liczba wyniosła \"3 252 247 zł\"", "source": 1,
                                  "status": "VERIFIED"},
                                 {"claim": "b", "quote": "zdanie, którego nie ma", "source": 2, "status": "VERIFIED"}])
            t.save()
            md = t.root / "f.md"
            r = facts(t.path, md, "--fetch")
            self.assertEqual(r.returncode, 2)
            table = md.read_text(encoding="utf-8")
            self.assertIn("quote found", table)
            self.assertIn("QUOTE NOT FOUND", table)

    def test_unreadable_source_fails_unless_checked_by_hand(self):
        with TempArticle() as t, LocalSite(t.root) as site:
            missing = f"{site.url}/brak.html"
            t.data.update(sources=[{"label": "A", "url": missing}, {"label": "B", "url": missing}])
            t.save()
            r = facts(t.path, t.root / "f.md", "--fetch")
            self.assertEqual(r.returncode, 2)
            self.assertIn("not read", r.stderr)
            for f in t.data["facts"]:
                f["manual_check"] = "otwarte ręcznie 2026-12-09, s. 7"
            t.save()
            r = facts(t.path, t.root / "f.md", "--fetch")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("checked by hand", r.stderr)

    def test_fetch_refuses_file_scheme(self):
        with TempArticle() as t:
            t.data["sources"] = [{"label": "A", "url": "file:///etc/hostname"},
                                 {"label": "B", "url": "file:///etc/hostname"}]
            t.save()
            r = facts(t.path, t.root / "f.md", "--fetch")
            self.assertEqual(r.returncode, 2)
            self.assertIn("only http(s) sources are fetched", (t.root / "f.md").read_text(encoding="utf-8"))


    def test_html_table_escapes_status_and_blocks_javascript(self):
        with TempArticle() as t:
            t.data["sources"][0]["url"] = "javascript:alert(1)"
            t.data["facts"][0]["status"] = "<img src=x onerror=alert(1)>"
            t.save()
            r = facts(t.path, t.root / "f.md", "--html", t.root / "f.html")
            self.assertEqual(r.returncode, 2)
            page = (t.root / "f.html").read_text(encoding="utf-8")
            self.assertNotIn("javascript:", page)
            self.assertNotIn("<img", page)
            self.assertNotIn("javascript:", (t.root / "f.md").read_text(encoding="utf-8"))
            self.assertIn("is not http(s)", r.stderr)

    def test_source_without_url_gives_clear_error(self):
        with TempArticle() as t:
            del t.data["sources"][0]["url"]
            t.save()
            r = facts(t.path, t.root / "f.md", "--fetch")
            self.assertEqual(r.returncode, 1)
            self.assertIn("label and url", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_bad_json_and_null_quote_give_clear_errors(self):
        with TempArticle() as t:
            t.path.write_text("{not json", encoding="utf-8")
            r = facts(t.path)
            self.assertEqual(r.returncode, 1)
            self.assertIn("cannot read", r.stderr)
        with TempArticle() as t:
            t.data["facts"][0]["quote"] = None
            t.save()
            r = facts(t.path)
            self.assertEqual(r.returncode, 2)
            self.assertIn("empty quote", r.stderr)
            self.assertNotIn("Traceback", r.stderr)


class Humanizer(unittest.TestCase):
    def test_flags_dash_and_banned_phrase(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.txt"
            f.write_text("Warto zauważyć, że to kluczowe — naprawdę.\n", encoding="utf-8")
            out = json.loads(run(TOOLS / "humanizer_check.py", f, "--article").stdout)
            self.assertEqual(out["verdict"], "FIX")
            self.assertIn("dash", out["hard_tells"])
            self.assertIn("banned_phrase", out["hard_tells"])
            self.assertIn("mean_len", out["stats"])

    def test_counts_each_exclamation(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.txt"
            f.write_text("Super! Naprawdę! Tak!\n", encoding="utf-8")
            out = json.loads(run(TOOLS / "humanizer_check.py", f).stdout)
            self.assertEqual(out["hard_tells"]["exclamations"], 3)

    def test_no_argument_prints_usage(self):
        r = run(TOOLS / "humanizer_check.py")
        self.assertEqual(r.returncode, 1)
        self.assertIn("usage", r.stderr)


if __name__ == "__main__":
    unittest.main()
