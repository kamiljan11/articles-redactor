#!/usr/bin/env bash
# setup.sh: one-time setup of articles-redactor on your machine. Safe to run again.
#   ./setup.sh                 -> checks tools, creates config.json, links the skill into ~/.claude/skills
#   ./setup.sh --languagetool  -> also downloads LanguageTool (official site, ~250 MB) into vendor/
# It never asks for keys and never sends anything anywhere except the optional LanguageTool download.
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
SKILLS="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"
LT_VERSION="6.6"
LT_URL="https://languagetool.org/download/LanguageTool-${LT_VERSION}.zip"
# Content hash of the unpacked LanguageTool 6.6 tree (path + sha256 of every file, C-locale order).
# A tampered or truncated download does not match and is discarded before anything runs it.
LT_TREE_SHA256="01fcd1a3bad71dd93ca84a4637a2f1e99f3bc906ac4f2e5dd12df495ef574147"

tree_sha() { (cd "$1" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1); }

ok()   { printf '  [ok] %s\n' "$1"; }
warn() { printf '  [!]  %s\n' "$1"; }

echo "1/4 Python"
command -v python3 >/dev/null || { echo "  python3 is required (3.9+)"; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "  python3 3.9+ required"; exit 1; }
ok "$(python3 --version)"
if python3 -c 'import PIL' 2>/dev/null; then ok "Pillow (images get resized)"
else warn "Pillow missing: optional, mockups just get bigger (Ubuntu: sudo apt install python3-pil; macOS: python3 -m pip install --user pillow)"; fi

echo "2/4 config.json"
if [ -e "$REPO/config.json" ]; then ok "config.json exists, not touched"
else cp "$REPO/config.example.json" "$REPO/config.json"; ok "config.json created from config.example.json: fill in portal, author, reader"; fi

echo "3/4 Claude Code skill"
mkdir -p "$SKILLS"
if [ -L "$SKILLS/articles-redactor" ] || [ -e "$SKILLS/articles-redactor" ]; then ok "$SKILLS/articles-redactor already exists, not touched"
else ln -s "$REPO/skill" "$SKILLS/articles-redactor"; ok "linked $SKILLS/articles-redactor -> $REPO/skill"; fi
grep -q 'REPO' "$REPO/skill/SKILL.md" && ok "skill paths use \$REPO = $REPO"

echo "4/4 LanguageTool (local grammar check, optional)"
if ls "$REPO"/vendor/LanguageTool-*/languagetool-server.jar >/dev/null 2>&1; then ok "already in vendor/"
elif [ "${1:-}" = "--languagetool" ]; then
  for c in java curl unzip sha256sum; do
    command -v "$c" >/dev/null || { warn "$c missing (Ubuntu: sudo apt install default-jre curl unzip; macOS: install Java 17+, then run again)"; exit 1; }
  done
  mkdir -p "$REPO/vendor"
  tmp="$(mktemp -d "$REPO/vendor/.lt-download.XXXXXX")"
  trap 'rm -rf "$tmp"' EXIT
  echo "  downloading $LT_URL"
  curl -fL --proto '=https' --connect-timeout 20 --max-time 900 --retry 2 -o "$tmp/lt.zip" "$LT_URL"
  unzip -q "$tmp/lt.zip" -d "$tmp/unpacked"
  got="$(tree_sha "$tmp/unpacked/LanguageTool-$LT_VERSION")"
  if [ "$got" != "$LT_TREE_SHA256" ]; then
    warn "LanguageTool checksum mismatch (got $got): download discarded, nothing installed"
    exit 1
  fi
  mv "$tmp/unpacked/LanguageTool-$LT_VERSION" "$REPO/vendor/"
  ok "LanguageTool $LT_VERSION in vendor/ (checksum ok)"
else warn "skipped: run ./setup.sh --languagetool to enable tools/lt_check.py"; fi

echo
echo "Done. Test it:  python3 -m unittest discover -s tests"
echo "Then in Claude Code:  \"napisz artykuł o ...\" (skill: articles-redactor)"
