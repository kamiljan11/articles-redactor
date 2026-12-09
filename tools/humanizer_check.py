#!/usr/bin/env python3
"""humanizer_check: mechanical scan for AI-writing tells (PL/EN). Usage: python humanizer_check.py file.txt [--article]
--article also checks the article rhythm targets.
Prints JSON. It flags candidates; a human/LLM decides. Exit 0 after a scan, 1 on bad usage."""

import json
import re
import statistics
import sys
from pathlib import Path

NOT_X_BUT_Y = [
    r"\bto nie\b[^.]{0,60}[,.]\s*to\b",
    r"\bnie tylko\b[^.]{0,80}\b(ale|lecz)\b",
    r"\bnie chodzi o\b[^.]{0,80}\b(lecz|ale|tylko)\b",
    r"\bnie\s+\w+[^.]{0,40},\s*(lecz|tylko)\b",
    r"\bnot (just|only|merely)\b",
    r"\bit'?s not\b[^.]{0,50}\bit'?s\b",
    r"\bthis (does not|doesn't) mean\b",
    r"\brather than\b",
]
BANNED = [
    "warto (zauważyć|podkreślić|pamiętać|zaznaczyć)", "co więcej", "nie da się ukryć", "jedno jest pewne",
    "podsumowując", "w dzisiejszych czasach", "w dzisiejszym świecie", "w erze cyfrowej", "na przestrzeni",
    "w kontekście", "kluczow\\w+", "istotn\\w+", "niezwykle", "kompleksow\\w+", "innowacyjn\\w+", "przełomow\\w+",
    "dedykowan\\w+", "pochylić się", "stanowi\\w*", "pozwala na", "umożliwia\\w*", "zapewnia\\w*",
    "przyczynia\\w* się", "odgrywa\\w*", "po prostu", "wprost",
    "delve", "tapestry", "landscape", "leverage", "seamless\\w*", "robust", "unlock", "elevate", "pivotal",
    "crucial", "showcas\\w+", "underscore\\w*", "testament", "vibrant", "meticulous\\w*", "game-?changer",
    "here's the thing", "at the end of the day", "let's dive", "in today's", "genuinely", "honestly", "actually",
    "notably", "importantly", "ultimately", "essentially",
]
HARD_TELLS = ("dash", "not_x_but_y", "banned_phrase", "fragment_row", "callback_ending", "then_now_symmetry",
              "anaphora", "exclamations", "straight_quotes_in_polish")
TARGETS = {"mean_len": (11, 14), "cv_pct": (60, 999), "short_le6_pct": (18, 25), "long_ge25_pct": (0, 8),
           "nominal_per100": (0, 3.5)}


def sentences(text):
    return [x.strip() for x in re.split(r"(?<=[.!?…])\s+(?=[„\"(A-ZĄĆĘŁŃÓŚŹŻ0-9])", text) if x.strip()]


def word_count(text):
    return len(re.findall(r"[\wąćęłńóśźżĄĆĘŁŃÓŚŹŻ]+(?:[-'][\w]+)*", text))


def trigrams(text):
    words = re.findall(r"\w+", text.lower())
    return {" ".join(words[i:i + 3]) for i in range(len(words) - 2)}


def find_all(patterns, text, flags: int = re.IGNORECASE):
    return [m.group(0) for p in patterns for m in re.finditer(p, text, flags)]


def detect_phrases(text):
    """Word-level tells: dashes, not-X-but-Y, banned words, anaphora, then/now, metaphors, triads."""
    dashes = [text[max(0, m.start() - 30):m.end() + 30].replace("\n", " ")
              for m in re.finditer(r"—|–| -- | - ", text)]
    return {
        "dash": dashes,
        "not_x_but_y": find_all(NOT_X_BUT_Y, text),
        "banned_phrase": find_all([r"\b" + b + r"\b" for b in BANNED], text),
        "anaphora": find_all([r"\b(\w+ \w+) \w+(?: \w+)?, \1\b"], text),
        "then_now_symmetry": [m[:80] for m in find_all([r"\bkiedyś\b[^.]*\.\s*(dziś|teraz)\b"], text)],
        "metaphor_check": find_all([r"\b(stał[aoy]? się|to jak|jest jak|is like|became)\b[^.]{0,50}"], text),
        "triad_check": find_all([r"\b\w+, \w+(?: \w+)? (i|oraz|and|or|lub|albo) \w+\b"], text, 0),
    }


def detect_structure(paragraphs, sents, lengths):
    """Shape tells: rows of fragments, punchy paragraph closers, one-line paragraphs, callback endings."""
    fragment_rows, run = [], []
    for sentence, n in zip(sents, lengths):
        run = run + [sentence] if n <= 4 else []
        if len(run) == 3:
            fragment_rows.append(" ".join(run))
    closers = []
    for para in paragraphs:
        ss = sentences(para)
        if len(ss) > 1 and word_count(ss[-1]) <= 7:
            closers.append(ss[-1])
    one_liners = [p for p in paragraphs if len(sentences(p)) == 1 and word_count(p) <= 14]
    callback = []
    if len(paragraphs) > 2:
        common = trigrams(paragraphs[0]) & trigrams(paragraphs[-1])
        if common:
            callback.append(sorted(common)[:3])
    return {"fragment_row": fragment_rows, "paragraph_closer_check": closers, "one_line_paragraph": one_liners,
            "callback_ending": callback}


def detect_typography(text):
    straight = re.search(r"\"[^\"]+\"", text)
    polish = re.search(r"[ąćęłńóśźż]", text)
    return {"straight_quotes_in_polish": [straight.group(0)] if straight and polish else [],
            "exclamations": [m.group(0) for m in re.finditer(r"[^.!?\n]*!", text)]}


def rhythm_stats(text, sents, lengths):
    words = sum(lengths)
    mean = statistics.mean(lengths)
    return {
        "words": words,
        "sentences": len(sents),
        "mean_len": round(mean, 1),
        "cv_pct": round(statistics.pstdev(lengths) / mean * 100 if mean else 0),
        "short_le6_pct": round(sum(n <= 6 for n in lengths) / len(lengths) * 100),
        "long_ge25_pct": round(sum(n >= 25 for n in lengths) / len(lengths) * 100),
        "nominal_per100": round(len(re.findall(r"\b\w+(anie|enie|ość|acja|acji|aniu|eniu|ości)\b", text,
                                               re.IGNORECASE)) / max(words, 1) * 100, 1),
        "questions_per1000": round(text.count("?") / max(words, 1) * 1000, 1),
    }


def scan(text, article=False):
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    sents = [s for p in paragraphs for s in sentences(p)]
    lengths = [word_count(s) for s in sents] or [0]
    hits = {**detect_phrases(text), **detect_structure(paragraphs, sents, lengths), **detect_typography(text)}
    hits = {k: v for k, v in hits.items() if v}
    stats = rhythm_stats(text, sents, lengths)
    targets = {**TARGETS, "questions_per1000": (2, 5)} if article else {}
    off = {k: stats[k] for k, (lo, hi) in targets.items() if not lo <= stats[k] <= hi}
    hard = {k: len(v) for k, v in hits.items() if k in HARD_TELLS}
    return {"verdict": "CLEAN" if not hard and not off else "FIX", "hard_tells": hard, "rhythm_off_target": off,
            "stats": stats, "review_candidates": hits}


def main():
    if len(sys.argv) < 2 or not Path(sys.argv[1]).is_file():
        sys.exit("usage: humanizer_check.py text.txt [--article]")
    text = Path(sys.argv[1]).read_text(encoding="utf-8")
    print(json.dumps(scan(text, "--article" in sys.argv), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
