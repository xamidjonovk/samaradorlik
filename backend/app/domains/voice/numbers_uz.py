# -*- coding: utf-8 -*-
"""Raqamlarni o'zbekcha so'zga aylantirish — TTS ga yuborishdan oldin.

SpeechKit o'zbek lokalida katta sonlar va kasrlarni noto'g'ri talaffuz qiladi
("2 500" → "ikki besh yuz"). Shuning uchun sintezdan OLDIN matndagi har bir
raqamli literal to'liq yozib chiqiladi.

Qamrov: mingliklar ajratgichi (oddiy va uzilmas probel), kasrlar (`6,8` →
"olti butun sakkiz"), va ming / million / milliard / trillion darajalari.
"""
from __future__ import annotations

import re

_UNITS = [
    "nol", "bir", "ikki", "uch", "to'rt",
    "besh", "olti", "yetti", "sakkiz", "to'qqiz",
]
_TENS = [
    "", "o'n", "yigirma", "o'ttiz", "qirq",
    "ellik", "oltmish", "yetmish", "sakson", "to'qson",
]
# (daraja, nomi, birlik "bir" saqlanadimi)
#   1000 → "ming" (─ "bir ming" emas), 100 → "yuz" (─ "bir yuz" emas),
#   million va undan yuqorisi esa "bir million" bo'ladi.
_SCALES: list[tuple[int, str, bool]] = [
    (10**12, "trillion", True),
    (10**9, "milliard", True),
    (10**6, "million", True),
    (10**3, "ming", False),
    (100, "yuz", False),
]

# 10^15 dan kattasini so'zga aylantirmaymiz — matnda raqam holida qoladi.
_MAX_SPELLED = 10**15


def _int_to_words(n: int) -> str:
    if n < 0:
        return f"minus {_int_to_words(-n)}"
    if n < 10:
        return _UNITS[n]
    if n < 100:
        tens, rest = divmod(n, 10)
        return _TENS[tens] if rest == 0 else f"{_TENS[tens]} {_UNITS[rest]}"

    for value, name, keep_one in _SCALES:
        if n >= value:
            count, rest = divmod(n, value)
            head = name if count == 1 and not keep_one else f"{_int_to_words(count)} {name}"
            return head if rest == 0 else f"{head} {_int_to_words(rest)}"

    return str(n)  # yetib bo'lmaydi, lekin xavfsiz zaxira


def number_to_words(literal: str) -> str:
    """`"2 500"`, `"6,8"`, `"-12"` kabi bitta literalni so'zga aylantiradi."""
    cleaned = literal.strip().replace(" ", "").replace(" ", "")
    negative = cleaned.startswith("-")
    cleaned = cleaned.lstrip("+-")

    int_part, _, frac_part = cleaned.replace(",", ".").partition(".")
    int_part = int_part or "0"

    if not int_part.isdigit() or (frac_part and not frac_part.isdigit()):
        return literal
    if int(int_part) >= _MAX_SPELLED:
        return literal

    words = _int_to_words(int(int_part))
    if frac_part:
        # Kasr qismi ham son sifatida o'qiladi: 6,85 → "olti butun sakson besh"
        words = f"{words} butun {_int_to_words(int(frac_part))}"
    if negative:
        words = f"minus {words}"
    return words


# Mingliklar ajratgichi: raqamlar orasidagi probel/uzilmas probel olib
# tashlanadi ("2 500" → "2500"), aks holda ikki alohida son bo'lib o'qiladi.
_THOUSAND_SEP = re.compile(r"(?<=\d)[\s ](?=\d{3}(?!\d))")
# Sanalarni buzmaslik uchun ISO sana (2026-07-31) alohida ushlanadi.
_ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")

_MONTHS_UZ = [
    "yanvar", "fevral", "mart", "aprel", "may", "iyun",
    "iyul", "avgust", "sentyabr", "oktyabr", "noyabr", "dekabr",
]


_VOWEL_ENDINGS = ("a", "e", "i", "o", "u", "o'", "u'")


def _ordinal(words: str) -> str:
    """"yigirma besh" → "yigirma beshinchi" (qo'shimcha faqat oxirgi so'zga)."""
    head, _, last = words.rpartition(" ")
    suffix = "nchi" if last.endswith(_VOWEL_ENDINGS) else "inchi"
    tail = f"{last}{suffix}"
    return f"{head} {tail}" if head else tail


def _iso_date_to_words(match: re.Match[str]) -> str:
    _year, month, day = match.group(0).split("-")
    idx = int(month) - 1
    if not 0 <= idx < 12:
        return match.group(0)
    # Yil ovozda deyarli har doim ortiqcha — "31-iyul" ko'rinishida o'qiladi.
    return f"{_ordinal(_int_to_words(int(day)))} {_MONTHS_UZ[idx]}"


def numbers_to_words(text: str) -> str:
    """Matndagi barcha raqamli literallarni o'zbekcha so'zlarga almashtiradi."""
    if not text:
        return text
    out = _ISO_DATE.sub(_iso_date_to_words, text)
    out = _THOUSAND_SEP.sub("", out)
    return _NUMBER.sub(lambda m: number_to_words(m.group(0)), out)
