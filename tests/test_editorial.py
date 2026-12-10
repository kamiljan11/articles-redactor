"""Offline tests for tools/editorial_check.py. Run: python3 -m unittest discover -s tests -v

Hermetic: every call passes --config config.example.json and --series <temp dir>.
"""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "editorial_check.py"
CONFIG = ROOT / "config.example.json"

BASE = {
    "title": "Jak sprawdzić, czy czat AI nie zmyślił liczby",
    "lead": "Krótki poradnik dla osób, które pracują z czatem AI.",
    "hero": {"url": "img/hero.png", "alt": "Osoba przy laptopie w biurze", "caption": "Fot. Autor / Pexels"},
    "body": [
        {"type": "p", "text": "Poniedziałek, ósma rano. W raporcie jest liczba, której nikt nie sprawdził."},
        {"type": "h2", "text": "Skąd się bierze zmyślona liczba"},
        {"type": "p", "text": "Model zgaduje. **Lekcja: zawsze otwórz oryginał.**"},
        {"type": "ol", "items": ["Znajdź źródło.", "Otwórz [dokument](https://example.org)."]},
    ],
    "sources": [{"label": "Ustawa", "url": "https://isap.sejm.gov.pl/isap.nsf/x"}],
}


def article(**changes):
    a = copy.deepcopy(BASE)
    a.update(changes)
    return a


class EditorialCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.series = self.dir / "seria"
        self.series.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, a, *others):
        for i, other in enumerate(others):
            folder = self.series / f"art{i}"
            folder.mkdir()
            (folder / "article.json").write_text(json.dumps(other, ensure_ascii=False), encoding="utf-8")
        path = self.dir / "article.json"
        path.write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, str(TOOL), str(path), "--config", str(CONFIG), "--series", str(self.series),
                            "--json"], capture_output=True, text=True, check=False)
        self.assertIn(r.returncode, (0, 1, 2), r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["exit"], r.returncode)
        return out

    def test_clean_article_passes(self):
        out = self.run_check(article())
        self.assertEqual((out["exit"], out["stop"], out["warn"]), (0, [], []))

    def test_missing_series_folder_stops_unless_no_series(self):
        path = self.dir / "article.json"
        path.write_text(json.dumps(article(), ensure_ascii=False), encoding="utf-8")
        cfg = self.dir / "cfg.json"
        cfg.write_text(json.dumps({"editorial": json.loads(CONFIG.read_text(encoding="utf-8"))["editorial"]}), encoding="utf-8")

        def ec(*extra):
            return subprocess.run([sys.executable, str(TOOL), str(path), "--config", str(cfg), *extra, "--json"],
                                  capture_output=True, text=True, check=False)

        gone = ec("--series", str(self.dir / "nie-ma"))
        self.assertEqual(gone.returncode, 2, gone.stderr)
        self.assertIn("Nie ma folderu serii", " ".join(json.loads(gone.stdout)["stop"]))
        unset = ec()  # no --series and no paths.workdir in this config
        self.assertEqual(unset.returncode, 2, unset.stderr)
        self.assertIn("--no-series", " ".join(json.loads(unset.stdout)["stop"]))
        skipped = ec("--no-series")
        self.assertEqual(skipped.returncode, 1, skipped.stderr)
        self.assertEqual(json.loads(skipped.stdout)["stop"], [])
        self.assertIn("--no-series", " ".join(json.loads(skipped.stdout)["warn"]))
        both = ec("--no-series", "--series", str(self.series))
        self.assertEqual(both.returncode, 2)

    def test_sensitive_topic_stops_until_approved(self):
        sad = article(lead="Historia osoby, która zmarła po oszustwie.")
        self.assertEqual(self.run_check(sad)["exit"], 2)
        self.assertEqual(self.run_check(article(lead=sad["lead"], sensitive_approved=True))["exit"], 0)

    def test_personal_data_stops_unless_allowed(self):
        cases = {"PESEL": "Numer 44051401359 w tekście.", "telefon": "Zadzwoń: 600 700 800.",
                 "telefon ciągiem": "Albo 600700800.", "stacjonarny": "Biuro: 17 853 12 34.",
                 "e-mail": "Pisz na jan.kowalski@example.com."}
        for kind, text in cases.items():
            with self.subTest(kind=kind):
                out = self.run_check(article(lead=text))
                self.assertEqual(out["exit"], 2, out)
        in_caption = article(hero={"alt": "Biuro", "caption": "Fot. Jan, tel. 600 700 800"})
        self.assertEqual(self.run_check(in_caption)["exit"], 2)
        in_source = article(sources=[{"label": "Pismo, jan.kowalski@example.com", "url": "https://bip.example.pl/x"}])
        self.assertEqual(self.run_check(in_source)["exit"], 2)
        allowed = article(lead="Urząd: kontakt@um.example.pl.", editorial_allow=["kontakt@um.example.pl"])
        self.assertEqual(self.run_check(allowed)["exit"], 0)

    def test_numbers_that_are_not_personal_data_pass(self):
        # an invalid PESEL checksum, an amount and a year are not personal data
        out = self.run_check(article(lead="Kod 12345678901, budżet 2 500 000 zł, rok 2026, numer alarmowy 112."))
        self.assertEqual(out["exit"], 0, out)

    def test_accusing_title_warns_without_question_mark(self):
        out = self.run_check(article(title="Urząd ukrywa dane o kosztach systemu"))
        self.assertEqual(out["exit"], 1)
        self.assertTrue(any("oskarża" in w for w in out["warn"]))
        self.assertEqual(self.run_check(article(title="Czy urząd ukrywa dane o kosztach systemu?"))["exit"], 0)

    def test_media_only_sources_warn(self):
        out = self.run_check(article(sources=[{"label": "Portal", "url": "https://news.example.com/a"}]))
        self.assertEqual(out["exit"], 1)
        self.assertTrue(any("urzędowym" in w for w in out["warn"]))

    def test_series_repeats_stop(self):
        other = article(title="Inny tekst o fakturach",
                        body=[{"type": "h2", "text": "Skąd się bierze zmyślona liczba"},
                              {"type": "p", "text": "Lekcja: zawsze otwórz oryginał."}],
                        hero={"alt": "Rynek i ratusz", "caption": ""})
        mine = article(hero={"alt": "Ratusz nocą", "caption": ""})
        out = self.run_check(mine, other)
        self.assertEqual(out["exit"], 2)
        joined = " ".join(out["stop"])
        for needle in ("Śródtytuł", "Lekcja", "to samo miejsce"):
            self.assertIn(needle, joined)

    def test_another_version_of_the_same_article_is_not_a_repeat(self):
        # same title in another file = an older draft of this article (CMS duplicates are cms/ensure_new's job)
        self.assertEqual(self.run_check(article(), article())["exit"], 0)

    def test_same_slug_after_date_prefix_is_a_version(self):
        old = self.series / "2026-10-05-wyciek-danych.json"
        old.write_text(json.dumps(article(title="Wyciek danych, wersja 1"), ensure_ascii=False), encoding="utf-8")
        mine = self.dir / "2026-10-09-wyciek-danych.json"
        mine.write_text(json.dumps(article(title="Wyciek danych, wersja 2"), ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, str(TOOL), str(mine), "--config", str(CONFIG), "--series", str(self.series)],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_public_contacts_are_not_personal_data(self):
        out = self.run_check(article(lead="Infolinia 800 190 590, zgłoszenia: deepfake@nask.pl, kancelaria@uw.gov.pl."))
        self.assertEqual(out["exit"], 0, out)

    def test_different_series_article_passes_and_fixed_heading_ignored(self):
        fixed = {"type": "h2", "text": "Co możesz zrobić już dziś"}
        other = article(title="Zupełnie inny temat", body=[fixed, {"type": "p", "text": "Coś innego."}],
                        hero={"alt": "Dworzec", "caption": ""})
        mine = article(body=BASE["body"] + [fixed])
        self.assertEqual(self.run_check(mine, other)["exit"], 0)

    def test_non_article_json_in_series_is_ignored(self):
        (self.series / "fakty.json").write_text('{"facts": []}', encoding="utf-8")
        (self.series / "broken.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(self.run_check(article())["exit"], 0)

    def test_broken_shapes_are_stop_not_crash(self):
        for bad in ({"title": "T", "body": ["tekst"]}, {"title": "T", "body": [], "hero": "x"},
                    {"title": "T", "body": [{"type": "ol", "items": "x"}]}, {"title": "T", "body": [], "sources": "x"}):
            with self.subTest(bad=bad):
                path = self.dir / "bad.json"
                path.write_text(json.dumps(bad), encoding="utf-8")
                r = subprocess.run([sys.executable, str(TOOL), str(path), "--config", str(CONFIG)],
                                   capture_output=True, text=True, check=False)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertNotIn("Traceback", r.stderr)

    def test_series_scan_limit_is_reported_not_silent(self):
        sys.path.insert(0, str(TOOL.parent))
        from unittest import mock

        import editorial_check
        for i in range(3):
            (self.series / f"a{i}.json").write_text(json.dumps(article(title=f"Inny {i}")), encoding="utf-8")
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        with mock.patch.object(editorial_check, "MAX_SERIES_FILES", 2):
            _, warns = editorial_check.check(article(), cfg, self.dir / "x.json", self.series)
        self.assertTrue(any("sprawdzono tylko 2" in w for w in warns), warns)

    def test_missing_rules_warn_and_deep_json_in_series_is_skipped(self):
        cfg = self.dir / "empty.json"
        cfg.write_text("{}", encoding="utf-8")
        (self.series / "deep.json").write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
        path = self.dir / "a.json"
        path.write_text(json.dumps(article(lead="Historia osoby, która zmarła.")), encoding="utf-8")
        r = subprocess.run([sys.executable, str(TOOL), str(path), "--config", str(cfg), "--series", str(self.series)],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 1, r.stderr)  # rules off -> a warning, never a silent OK; no traceback
        self.assertIn("kontrole są wyłączone", r.stdout)
        self.assertNotIn("Traceback", r.stderr)

    def test_bad_input_is_exit_2_with_message(self):
        path = self.dir / "a.json"
        path.write_text('{"title": "x"}', encoding="utf-8")
        r = subprocess.run([sys.executable, str(TOOL), str(path), "--config", str(CONFIG)],
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("brak title albo body", r.stderr)


if __name__ == "__main__":
    unittest.main()
