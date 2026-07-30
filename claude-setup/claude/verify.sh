#!/usr/bin/env bash
# Yagona tekshirish nuqtasi. Agent ham, Stop hook ham shu skriptni ishlatadi.
# Xato bo'lsa non-zero qaytaradi. Stack'ni o'zi aniqlaydi.
set -uo pipefail
cd "${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"

BACKEND=${BACKEND:-backend}; FRONTEND=${FRONTEND:-frontend}
fail=0
step() { echo "▶ $*"; }
run()  { if eval "$*" >/tmp/v.$$ 2>&1; then echo "  ok"; else echo "  FAIL"; tail -25 /tmp/v.$$; fail=1; fi; }

# --- python runner ---
if   [ -f uv.lock ] || [ -f "$BACKEND/uv.lock" ];         then PY="uv run"
elif [ -f poetry.lock ] || [ -f "$BACKEND/poetry.lock" ]; then PY="poetry run"
else PY=""
     [ -f .venv/bin/activate ] && . .venv/bin/activate
     [ -f "$BACKEND/.venv/bin/activate" ] && . "$BACKEND/.venv/bin/activate"
fi
# --- js package manager ---
if   [ -f "$FRONTEND/pnpm-lock.yaml" ]; then PM=pnpm
elif [ -f "$FRONTEND/yarn.lock" ];      then PM=yarn
else PM=npm; fi

echo "=== VERIFY (py: ${PY:-venv/system} | js: $PM) ==="

command -v ruff  >/dev/null 2>&1 && { step "ruff";  run "$PY ruff check ."; }
command -v mypy  >/dev/null 2>&1 && { step "mypy";  run "$PY mypy $BACKEND"; }
command -v pytest>/dev/null 2>&1 && { step "pytest";run "$PY pytest -q"; }

if [ -f "$FRONTEND/tsconfig.json" ]; then step "tsc"; run "cd $FRONTEND && $PM exec tsc --noEmit"; fi
if [ -f "$FRONTEND/package.json" ]; then
  grep -q '"lint"' "$FRONTEND/package.json" && { step "eslint"; run "cd $FRONTEND && $PM run lint"; }
  grep -q '"test"' "$FRONTEND/package.json" && { step "js test"; run "cd $FRONTEND && $PM test"; }
fi

# --- tirik smoke: server ishlayotgan bo'lsa, javob berishi ham shart ---
for p in 8000 3000; do
  if curl -s -o /dev/null --max-time 2 "http://localhost:$p" 2>/dev/null; then
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "http://localhost:$p")
    case "$code" in 2*|3*|401|403) echo "▶ smoke :$p"; echo "  ok ($code)";;
      *) echo "▶ smoke :$p"; echo "  FAIL ($code)"; fail=1;; esac
  fi
done

rm -f /tmp/v.$$
if [ "$fail" -eq 0 ]; then echo "=== VERIFY: PASS ==="; else echo "=== VERIFY: FAIL ==="; fi
exit $fail
