#!/usr/bin/env bash
# Stop hook: tekshiruv o'tmaguncha agent "bajarildi" deb to'xtay olmaydi.
# exit 2 = to'xtashni bloklaydi va stderr'ni agentga qaytaradi.
INPUT=$(cat)

# 1) Reentrancy guard — bo'lmasa cheksiz tsikl
active=$(printf '%s' "$INPUT" | { jq -r '.stop_hook_active' 2>/dev/null \
  || grep -o '"stop_hook_active"[[:space:]]*:[[:space:]]*[a-z]*' | grep -o '[a-z]*$'; })
[ "$active" = "true" ] && exit 0

ROOT=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
[ -f "$ROOT/.claude/verify.sh" ] || exit 0

# 2) Circuit breaker — maksimum 3 marta bloklaydi, keyin odamga qaytaradi
GUARD="$ROOT/.claude/.verify-blocks"
n=$(cat "$GUARD" 2>/dev/null || echo 0)
[ "$n" -ge 3 ] && { rm -f "$GUARD"; exit 0; }

if OUT=$(bash "$ROOT/.claude/verify.sh" 2>&1); then
  rm -f "$GUARD"; exit 0
fi

echo $((n+1)) > "$GUARD"
{
  echo "TEKSHIRUV YIQILDI (urinish $((n+1))/3) — to'xtama, o'zing tuzat va qayta tekshir."
  echo "Foydalanuvchidan so'ramasdan davom et. 3 urinishdan keyin to'xtashga ruxsat beriladi."
  printf '%s\n' "$OUT" | tail -40
} >&2
exit 2
