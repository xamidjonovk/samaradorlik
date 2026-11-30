#!/usr/bin/env bash
# Ishlatish: shu papkani loyiha ildiziga ko'chir, keyin:  bash claude-setup/INSTALL.sh
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
DST="$(pwd)"
[ -d "$DST/.git" ] || { echo "XATO: buni loyiha ildizidan ishlat (git repo bo'lgan joydan)"; exit 1; }

cp -f "$SRC/CLAUDE.md" "$DST/CLAUDE.md"
cp -f "$SRC/AGENTS.md" "$DST/AGENTS.md"
cp -f "$SRC/mcp.json"  "$DST/.mcp.json"
mkdir -p "$DST/.claude"
cp -rf "$SRC/claude/." "$DST/.claude/"
chmod +x "$DST/.claude/verify.sh" "$DST/.claude/hooks/verify-before-stop.sh"
grep -q '.claude/.verify-blocks' "$DST/.gitignore" 2>/dev/null || \
  printf '.claude/.verify-blocks\n.claude/settings.local.json\n' >> "$DST/.gitignore"

echo "O'rnatildi:"
find "$DST/.claude" -type f | sed "s|$DST/||"
echo ""
echo "Keyingi qadam:"
echo "  claude mcp add chrome-devtools npx chrome-devtools-mcp@latest -- --autoConnect"
echo "  claude   # birinchi promt: CLAUDE.md dagi ??? larni loyihani skanerlab to'ldir"
