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

ok()   { printf '  [ok] %s\n' "$1"; }
warn() { printf '  [!]  %s\n' "$1"; }

echo "1/4 Python"
command -v python3 >/dev/null || { echo "  python3 is required (3.9+)"; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "  python3 3.9+ required"; exit 1; }
ok "$(python3 --version)"
python3 -c 'import PIL' 2>/dev/null && ok "Pillow (images get resized)" || warn "Pillow missing: optional, mockups just get bigger (pip install pillow)"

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
  command -v java >/dev/null || { warn "java (17+) missing: install a JDK first, e.g. sudo apt install default-jre"; exit 1; }
  mkdir -p "$REPO/vendor"
  echo "  downloading $LT_URL"
  curl -fL --proto '=https' -o "$REPO/vendor/lt.zip" "$LT_URL"
  (cd "$REPO/vendor" && unzip -q lt.zip && rm lt.zip)
  ok "LanguageTool $LT_VERSION in vendor/"
else warn "skipped: run ./setup.sh --languagetool to enable tools/lt_check.py"; fi

echo
echo "Done. Test it:  python3 -m unittest discover -s tests"
echo "Then in Claude Code:  \"napisz artykuł o ...\" (skill: articles-redactor)"
