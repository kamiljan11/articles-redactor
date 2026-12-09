#!/usr/bin/env python3
"""lt_check.py: grammar and spelling check with a LOCAL LanguageTool server (text never leaves your machine).

Usage: python3 lt_check.py text.txt [--lang pl-PL]

Server JAR: env LT_JAR, otherwise vendor/LanguageTool-*/languagetool-server.jar (setup.sh --languagetool downloads it).
Starts the server on port LT_PORT (default 8081) if it is not running; it keeps running in the background
(stop it with: pkill -f org.languagetool.server.HTTPServer). Needs Java 17+.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = os.environ.get("LT_PORT", "8081")
BASE = f"http://localhost:{PORT}/v2"
# No proxy: the article text goes only to the local server, even when http_proxy is set.
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def find_jar():
    if os.environ.get("LT_JAR"):
        return os.environ["LT_JAR"]
    found = sorted(glob.glob(str(ROOT / "vendor" / "LanguageTool-*" / "languagetool-server.jar")))
    return found[-1] if found else None


def up():
    """True only if the port answers like LanguageTool (a JSON list of languages with pl-PL), not any other service."""
    try:
        with LOCAL.open(f"{BASE}/languages", timeout=3) as r:
            langs = json.load(r)
    except (urllib.error.URLError, OSError, ValueError):
        return False
    return isinstance(langs, list) and any(isinstance(x, dict) and x.get("longCode") == "pl-PL" for x in langs)


def ensure_server():
    if up():
        return
    jar = find_jar()
    if not jar:
        sys.exit("LanguageTool not found: run ./setup.sh --languagetool or set LT_JAR")
    if not shutil.which("java"):
        sys.exit("java not found: install Java 17+ (e.g. sudo apt install default-jre)")
    subprocess.Popen(["java", "-cp", jar, "org.languagetool.server.HTTPServer", "--port", PORT],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(60):
        time.sleep(1)
        if up():
            return
    sys.exit(f"LanguageTool server did not start on port {PORT} within 60 s (is Java 17+ installed?)")


def main():
    args = sys.argv[1:]
    lang = "pl-PL"
    if "--lang" in args:
        i = args.index("--lang")
        lang = args[i + 1]
        del args[i:i + 2]
    if len(args) != 1:
        sys.exit(__doc__)
    ensure_server()
    text = Path(args[0]).read_text(encoding="utf-8")
    data = urllib.parse.urlencode({"language": lang, "text": text}).encode()
    with LOCAL.open(f"{BASE}/check", data=data, timeout=120) as r:
        res = json.load(r)
    out = []
    for m in res["matches"]:
        c = m["context"]
        out.append({"error": c["text"][c["offset"]:c["offset"] + c["length"]], "message": m["message"],
                    "rule": m["rule"]["id"], "context": c["text"],
                    "suggestions": [r["value"] for r in m.get("replacements", [])[:3]]})
    print(json.dumps({"count": len(out), "issues": out}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
