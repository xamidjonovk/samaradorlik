# -*- coding: utf-8 -*-
"""Resolve the executor the hokim named against the employee directory.

The analysis returns a `member_id` when it is sure, plus `member_mention` — the
wording actually used ("Alisherga", "moliya bo'limi"). This module is the second
opinion: it re-checks the model's pick and, when the model left it empty, tries
to resolve the mention itself against the SAME list of assignable employees the
analysis was shown (`virtual_office.membership.assignable_members`). No parallel
directory is built.

The governing rule, from the spec:

    A wrong executor filled in confidently is worse than an empty field —
    the reviewer will skim past it and the task goes to the wrong person.

So a candidate is accepted ONLY when it is unambiguous. Anything with two
possible matches resolves to nobody, and the reviewer picks by hand. This
deliberately does more work for the reviewer in exchange for never quietly
sending a task to the wrong desk.
"""
from __future__ import annotations

import re
import unicodedata

# O'zbek lotin yozuvidagi variantlar: tutuq belgisi va o'/g' harflari turlicha
# kodlanadi (ʻ ʼ ' ‘ ’ `). Solishtirishdan oldin hammasi bittaga keltiriladi.
_APOSTROPHES = "ʻʼ‘’`´'"

_ROLE_WORDS = {
    "boshliq": "bolim_boshlighi",
    "boshlig": "bolim_boshlighi",
    "mudir": "bolim_boshlighi",
    "rahbar": "rahbar",
    "raxbar": "rahbar",
    "orinbosar": "rahbar",
    "xodim": "xodim",
}


def normalise(text: str | None) -> str:
    """Lowercase, strip apostrophe variants and punctuation, squeeze spaces."""
    if not text:
        return ""
    s = unicodedata.normalize("NFKD", str(text))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.casefold()
    for ch in _APOSTROPHES:
        s = s.replace(ch, "")
    # Uzbek digraphs written both ways: o'/oʻ/o -> o, g'/gʻ/g -> g
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


# Uzbek case endings stuck onto a name: "Alisherga", "Alisherni", "Alisherdan".
_SUFFIXES = (
    "larga", "lardan", "larning", "larni",
    "ga", "qa", "ka", "ni", "ning", "dan", "da", "ta", "ham",
)


def _stem(word: str) -> str:
    """Strip a trailing case ending so «Alisherga» matches «Alisher»."""
    for suffix in sorted(_SUFFIXES, key=len, reverse=True):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _name_tokens(full_name: str) -> set[str]:
    return {t for t in normalise(full_name).split() if len(t) > 2}


def _mention_tokens(mention: str) -> set[str]:
    return {_stem(t) for t in normalise(mention).split() if len(t) > 2}


def _match_by_name(mention: str, members: list[dict]) -> list[dict]:
    """Members whose name shares a token with the mention."""
    wanted = _mention_tokens(mention)
    if not wanted:
        return []

    # Full name contained outright — strongest signal, checked first.
    flat = normalise(mention)
    exact = [m for m in members if normalise(m.get("full_name")) in flat]
    if exact:
        return exact

    hits = []
    for m in members:
        tokens = _name_tokens(m.get("full_name") or "")
        if tokens & wanted:
            hits.append(m)
    return hits


def _match_by_department(mention: str, members: list[dict]) -> list[dict]:
    wanted = _mention_tokens(mention)
    if not wanted:
        return []
    hits = []
    for m in members:
        dept = normalise(m.get("department_name"))
        if not dept:
            continue
        dept_tokens = {t for t in dept.split() if len(t) > 3}
        if dept_tokens & wanted:
            hits.append(m)
    return hits


def _match_by_role(mention: str, members: list[dict]) -> list[dict]:
    wanted = _mention_tokens(mention)
    roles = {_ROLE_WORDS[w] for w in wanted if w in _ROLE_WORDS}
    if not roles:
        return []
    return [m for m in members if normalise(m.get("role")).replace(" ", "_") in roles]


def resolve_executor(
    *,
    member_id: str | None,
    mention: str | None,
    confidence: str | None,
    members: list[dict],
) -> tuple[str | None, str]:
    """Return `(user_id_or_None, confidence)`.

    A user id comes back ONLY when the answer is unambiguous:

      * the analysis returned an id that really is in the assignable list, or
      * the mention resolves to EXACTLY ONE employee by name, then department,
        then role.

    Two candidates means nobody — the reviewer decides. The returned confidence
    is what the UI uses to decide whether to pre-fill at all.
    """
    by_id = {str(m["id"]): m for m in members}

    # 1. The analysis named someone. Trust it only if that person is really
    #    assignable — a hallucinated UUID must never reach a task.
    if member_id and str(member_id) in by_id:
        return str(member_id), (confidence or "high")

    if not mention:
        return None, "low"

    # 2. Resolve the hokim's own wording, most specific signal first.
    for matcher in (_match_by_name, _match_by_department, _match_by_role):
        hits = matcher(mention, members)
        if len(hits) == 1:
            # Name is a strong signal; department/role is weaker, so a match
            # found that way stays "medium" and will not be pre-filled.
            level = "high" if matcher is _match_by_name else "medium"
            return str(hits[0]["id"]), level
        if len(hits) > 1:
            # Ambiguous on purpose: two people fit, so the system picks neither.
            return None, "medium"

    return None, "low"


def should_prefill(user_id: str | None, confidence: str) -> bool:
    """Pre-fill the executor only when it is genuinely unambiguous.

    Everything else lands in front of the reviewer as an explicit, empty
    `Ijrochi aniqlanmadi — tanlang` state with the hokim's wording shown.
    """
    return bool(user_id) and confidence == "high"
