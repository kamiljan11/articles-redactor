"""Offline tests for the tools. Run: python3 -m unittest discover -s tests -v"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
EXAMPLE = ROOT / "examples" / "article.example.json"


def run(*args):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=ROOT, check=False)


class TempArticle:
    """Copy of the example article (and its images) in a temp dir, with optional overrides."""

    def __init__(self, **changes):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        (d / "img").mkdir()
        for img in (ROOT / "examples" / "img").iterdir():
            (d / "img" / img.name).write_bytes(img.read_bytes())
        a = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        a.update(changes)
        self.path = d / "article.json"
        self.path.write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
        self.root = d

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.dir.cleanup()


class BuildMockup(unittest.TestCase):
    def test_builds_example_offline(self):
        with TempArticle() as t:
            out = t.root / "makieta.html"
            r = run(TOOLS / "build_mockup.py", "build", t.path, out)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            report = json.loads(r.stdout)
            self.assertEqual(report["status"], "OK")
            html = out.read_text(encoding="utf-8")
            self.assertNotIn("{{", html)
            self.assertIn("data:image/", html)
            self.assertIn('<sup class="fn">1</sup>', html)
            self.assertTrue((t.root / "makieta.txt").exists())

    def test_long_dash_is_an_error(self):
        a = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        body = a["body"] + [{"type": "p", "text": "Zdanie z myślnikiem — takim."}]
        with TempArticle(body=body) as t:
            r = run(TOOLS / "build_mockup.py", "build", t.path, t.root / "m.html")
            self.assertEqual(r.returncode, 2)
            self.assertIn("dashes", r.stdout)

    def test_missing_image_is_reported(self):
        with TempArticle(hero={"url": "img/missing.png", "alt": "x", "caption": "y"}) as t:
            r = run(TOOLS / "build_mockup.py", "build", t.path, t.root / "m.html")
            self.assertEqual(r.returncode, 2)
            self.assertIn("image hero not loaded", r.stdout)


class FactTable(unittest.TestCase):
    def test_example_table_ok(self):
        with TempArticle() as t:
            md = t.root / "fakty.md"
            r = run(TOOLS / "fact_table.py", t.path, md, "--html", t.root / "fakty.html")
            self.assertEqual(r.returncode, 0, r.stderr)
            table = md.read_text(encoding="utf-8")
            self.assertIn("Cytat ze źródła (dosłownie)", table)
            self.assertIn("„Example Domain”", table)
            self.assertIn("VERIFIED", (t.root / "fakty.html").read_text(encoding="utf-8"))

    def test_footnote_without_fact_fails(self):
        a = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        with TempArticle(facts=a["facts"][:1]) as t:
            r = run(TOOLS / "fact_table.py", t.path)
            self.assertEqual(r.returncode, 2)
            self.assertIn("footnote [[2]] has no fact", r.stderr)

    def test_empty_quote_and_bad_status_fail(self):
        facts = [{"claim": "x", "quote": "", "source": 1, "status": "OK"},
                 {"claim": "y", "quote": "z", "source": 2, "status": "VERIFIED"}]
        with TempArticle(facts=facts) as t:
            r = run(TOOLS / "fact_table.py", t.path)
            self.assertEqual(r.returncode, 2)
            self.assertIn("empty quote", r.stderr)
            self.assertIn("status", r.stderr)

    def test_fetch_finds_and_misses_quote(self):
        with TempArticle() as t:
            page = t.root / "zrodlo.html"
            page.write_text("<html><body><p>Liczba   wyniosła „3 252 247 zł” w 2025 r.</p></body></html>", encoding="utf-8")
            url = page.as_uri()
            sources = [{"label": "Źródło lokalne", "url": url}, {"label": "Źródło lokalne 2", "url": url}]
            facts = [{"claim": "a", "quote": "Liczba wyniosła \"3 252 247 zł\"", "source": 1, "status": "VERIFIED"},
                     {"claim": "b", "quote": "zdanie, którego nie ma", "source": 2, "status": "VERIFIED"}]
            t.path.write_text(json.dumps({**json.loads(t.path.read_text(encoding="utf-8")),
                                          "sources": sources, "facts": facts}, ensure_ascii=False), encoding="utf-8")
            md = t.root / "f.md"
            r = run(TOOLS / "fact_table.py", t.path, md, "--fetch")
            self.assertEqual(r.returncode, 2)
            table = md.read_text(encoding="utf-8")
            self.assertIn("quote found", table)
            self.assertIn("QUOTE NOT FOUND", table)


class Humanizer(unittest.TestCase):
    def test_flags_dash_and_banned_phrase(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.txt"
            f.write_text("Warto zauważyć, że to kluczowe — naprawdę.\n", encoding="utf-8")
            r = run(TOOLS / "humanizer_check.py", f, "--article")
            out = json.loads(r.stdout)
            self.assertEqual(out["verdict"], "FIX")
            self.assertIn("dash", out["hard_tells"])
            self.assertIn("banned_phrase", out["hard_tells"])


if __name__ == "__main__":
    unittest.main()
