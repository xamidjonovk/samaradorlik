#!/usr/bin/env python3
"""
API hujjatini (Swagger / OpenAPI 3.1) generatsiya qiladi.

Natija (docs/api/):
  openapi.json   — FastAPI sxemasi + WebSocket kanallari + har bir endpoint
                   uchun frontend foydalanish ma'lumoti (x-frontend-*)
  swagger.html   — o'zi yetarli Swagger UI (spec ichiga joylangan, serversiz ochiladi)
  API_USAGE.md   — qisqa hisobot: ishlatilmaydigan endpointlar, backendda yo'q chaqiruvlar

Frontend tahlili statik: frontend/src + shared/src fayllarida URL literallari
va import grafigi bo'yicha har bir page.tsx dan qaysi endpointlar chaqirilishi
aniqlanadi (symbol darajasida — faqat haqiqatan ishlatilgan funksiyalar).

Ishga tushirish (stack ko'tarilgan bo'lishi kerak):
    python3 scripts/gen_api_docs.py
    python3 scripts/gen_api_docs.py --openapi /path/to/openapi.json   # tayyor sxemadan
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FE = ROOT / "frontend" / "src"
SHARED = ROOT / "shared" / "src"
PUBLIC = ROOT / "frontend" / "public"
PLATFORM = ROOT / "platform"
OUT = ROOT / "docs" / "api"

HTTP_METHODS = ("get", "post", "put", "patch", "delete")

# ---------------------------------------------------------------------------
# 1. Backend OpenAPI
# ---------------------------------------------------------------------------

# Ba'zi route'lar `response_class=None` bilan e'lon qilingan — FastAPI'ning
# app.openapi() shunda AssertionError beradi (jonli /api/openapi.json 500).
# Backend kodiga tegmaslik uchun generatsiya vaqtida vaqtincha Response qo'yiladi.
DUMP_SNIPPET = r"""
import json, sys
from fastapi.responses import Response
from fastapi.routing import APIRoute
from fastapi.datastructures import DefaultPlaceholder
from app.main import app
patched = []
for r in app.routes:
    if isinstance(r, APIRoute):
        rc = r.response_class
        if isinstance(rc, DefaultPlaceholder):
            rc = rc.value
        if not rc:
            r.response_class = Response
            patched.append(f"{sorted(r.methods)[0]} {r.path}")
spec = app.openapi()
spec["x-generation-notes"] = {"response_class_none_routes": patched}
sys.stdout.write(json.dumps(spec))
"""


def dump_openapi() -> dict:
    cmd = ["docker", "compose", "exec", "-T", "api", "python", "-c", DUMP_SNIPPET]
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"OpenAPI dump xato:\n{res.stderr[-3000:]}")
    out = res.stdout
    return json.loads(out[out.index("{"):])


# ---------------------------------------------------------------------------
# 2. TS/JS skaner: izohlarni o'chiradi, string literallarni yig'adi
# ---------------------------------------------------------------------------

class Scan:
    """nocomment — izohlar bo'shliq bilan almashtirilgan matn;
    blank — izohlar + string matni bo'shliq (`${}` ichidagi kod qoladi);
    lits — [(start, end, raw_content, quote)]"""

    def __init__(self, src: str):
        self.src = src
        self.n = len(src)
        self.nc = list(src)
        self.bl = list(src)
        self.lits: list[tuple[int, int, str, str]] = []
        self._code(0, False)
        self.nocomment = "".join(self.nc)
        self.blank = "".join(self.bl)
        # import/re-export satrlari olib tashlangan nusxa — reference sanash uchun
        nb = list(self.blank)
        for rx in (IMPORT_RE, REEXPORT_RE, SIDE_IMPORT_RE):
            for m in rx.finditer(self.nocomment):
                for k in range(m.start(), m.end()):
                    if nb[k] != "\n":
                        nb[k] = " "
        self.blank_noimport = "".join(nb)

    def _blank(self, a, b, both=True):
        for k in range(a, b):
            if self.src[k] != "\n":
                self.bl[k] = " "
                if both:
                    self.nc[k] = " "

    def _code(self, i, stop_on_brace):
        s, n = self.src, self.n
        depth = 0
        while i < n:
            c = s[i]
            if c in "\"'":
                j = i + 1
                ok = False
                while j < n:
                    if s[j] == "\\":
                        j += 2
                        continue
                    if s[j] == "\n":
                        break
                    if s[j] == c:
                        ok = True
                        break
                    j += 1
                if ok:
                    self.lits.append((i, j + 1, s[i + 1:j], c))
                    self._blank(i + 1, j, both=False)
                    i = j + 1
                    continue
                i += 1
                continue
            if c == "`":
                i = self._tpl(i)
                continue
            if c == "/" and i + 1 < n and s[i + 1] == "/":
                j = s.find("\n", i)
                j = n if j < 0 else j
                self._blank(i, j)
                i = j
                continue
            if c == "/" and i + 1 < n and s[i + 1] == "*":
                j = s.find("*/", i + 2)
                j = n if j < 0 else j + 2
                self._blank(i, j)
                i = j
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                if stop_on_brace and depth == 0:
                    return i + 1
                depth -= 1
            i += 1
        return i

    def _tpl(self, i):
        s, n = self.src, self.n
        start = i
        i += 1
        seg = i
        while i < n:
            c = s[i]
            if c == "\\":
                i += 2
                continue
            if c == "`":
                self._blank(seg, i, both=False)
                self.lits.append((start, i + 1, s[start + 1:i], "`"))
                return i + 1
            if c == "$" and i + 1 < n and s[i + 1] == "{":
                self._blank(seg, i, both=False)
                i = self._code(i + 2, True)
                seg = i
                continue
            i += 1
        return i


# ---------------------------------------------------------------------------
# 3. Modul modeli: top-level symbol'lar, importlar, foydalanishlar
# ---------------------------------------------------------------------------

DECL_RE = re.compile(
    r"^(export\s+)?(default\s+)?(?:declare\s+)?(?:async\s+)?"
    r"(?:function\*?|const|let|var|class|interface|type|enum)\s+([A-Za-z_$][\w$]*)",
    re.M,
)
DEFAULT_ANON_RE = re.compile(r"^export\s+default\s+(?!function\s+[\w$]|class\s+[\w$]|async\s+function\s+[\w$])", re.M)
DEFAULT_ALIAS_RE = re.compile(r"^export\s+default\s+([A-Za-z_$][\w$]*)\s*;?\s*$", re.M)
LOCAL_EXPORT_RE = re.compile(r"^export\s+\{([^}]*)\}\s*;?\s*$", re.M)
IMPORT_RE = re.compile(r"\bimport\s+(type\s+)?([\w$\s{},*]+?)\s+from\s+[\"']([^\"']+)[\"']")
SIDE_IMPORT_RE = re.compile(r"\bimport\s+[\"']([^\"']+)[\"']")
REEXPORT_RE = re.compile(r"\bexport\s+(type\s+)?(\*(?:\s+as\s+[\w$]+)?|\{[^}]*\})\s+from\s+[\"']([^\"']+)[\"']")
DYN_IMPORT_RE = re.compile(r"\b(?:import|require)\(\s*[\"']([^\"']+)[\"']\s*\)")
MEMBER_RE = re.compile(r"^  (?:async\s+)?([A-Za-z_$][\w$]*)\s*(?::|\()", re.M)
IDENT_RE = re.compile(r"[A-Za-z_$][\w$]*")

SOURCE_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs")


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


def resolve_spec(spec: str, from_file: Path) -> Path | None:
    if spec.startswith("@/"):
        base = FE / spec[2:]
    elif spec.startswith("@vo/"):
        base = FE / "vo" / spec[4:]
    elif spec == "@hokimiyat/shared":
        base = SHARED / "index"
    elif spec.startswith("@hokimiyat/shared/"):
        base = SHARED / spec[len("@hokimiyat/shared/"):]
    elif spec.startswith("."):
        base = (from_file.parent / spec)
    else:
        return None
    base = Path(os.path.normpath(base))
    cands = [base] + [Path(str(base) + e) for e in SOURCE_EXTS] + [base / ("index" + e) for e in SOURCE_EXTS]
    for c in cands:
        if c.is_file():
            return c
    return None


class Module:
    def __init__(self, path: Path):
        self.path = path
        self.rel = rel(path)
        self.src = path.read_text(encoding="utf-8", errors="replace")
        self.sc = Scan(self.src)
        self.line_starts = [0] + [m.end() for m in re.finditer("\n", self.src)]
        self.decls: list[tuple[int, str]] = []        # (pos, name)
        self.exports: dict[str, str] = {}             # exported name -> local symbol
        self.star_reexports: list[Path] = []
        self.named_reexports: dict[str, tuple[Path, str]] = {}
        self.imports: dict[str, tuple[Path, str]] = {}  # local -> (module, exported name | "*")
        self.dyn_imports: list[tuple[int, Path]] = []
        self.members: dict[str, list[tuple[int, int, str]]] = {}  # sym -> [(a,b,member)]
        self.consts: dict[str, str] = {}
        self._parse()

    def line_of(self, pos: int) -> int:
        lo, hi = 0, len(self.line_starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.line_starts[mid] <= pos:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    # --- parsing ------------------------------------------------------------
    def _parse(self):
        bl, nc = self.sc.blank, self.sc.nocomment
        for m in DECL_RE.finditer(bl):
            name = m.group(3)
            self.decls.append((m.start(), name))
            if m.group(1):
                self.exports["default" if m.group(2) else name] = name
                if m.group(2):
                    self.exports[name] = name
        for m in DEFAULT_ANON_RE.finditer(bl):
            alias = DEFAULT_ALIAS_RE.match(bl, m.start())
            if alias:
                self.exports["default"] = alias.group(1)
            else:
                self.decls.append((m.start(), "default"))
                self.exports["default"] = "default"
        for m in LOCAL_EXPORT_RE.finditer(bl):
            for part in m.group(1).split(","):
                part = part.strip().replace("type ", "")
                if not part:
                    continue
                a, _, b = part.partition(" as ")
                self.exports[(b or a).strip()] = a.strip()
        self.decls.sort()

        for m in IMPORT_RE.finditer(nc):
            if m.group(1):
                continue
            target = resolve_spec(m.group(3), self.path)
            if not target:
                continue
            clause = m.group(2).strip()
            brace = re.search(r"\{([^}]*)\}", clause)
            rest = re.sub(r"\{[^}]*\}", "", clause).strip().strip(",").strip()
            if brace:
                for part in brace.group(1).split(","):
                    part = part.strip()
                    if not part or part.startswith("type "):
                        continue
                    a, _, b = part.partition(" as ")
                    self.imports[(b or a).strip()] = (target, a.strip())
            for part in [x.strip() for x in rest.split(",") if x.strip()]:
                if part.startswith("* as "):
                    self.imports[part[5:].strip()] = (target, "*")
                else:
                    self.imports[part] = (target, "default")
        for m in SIDE_IMPORT_RE.finditer(nc):
            t = resolve_spec(m.group(1), self.path)
            if t:
                self.dyn_imports.append((m.start(), t))
        for m in REEXPORT_RE.finditer(nc):
            if m.group(1):
                continue
            t = resolve_spec(m.group(3), self.path)
            if not t:
                continue
            what = m.group(2)
            if what.startswith("*"):
                if " as " in what:
                    self.named_reexports[what.split(" as ")[1].strip()] = (t, "*")
                else:
                    self.star_reexports.append(t)
            else:
                for part in what.strip("{}").split(","):
                    part = part.strip()
                    if not part or part.startswith("type "):
                        continue
                    a, _, b = part.partition(" as ")
                    self.named_reexports[(b or a).strip()] = (t, a.strip())
        for m in DYN_IMPORT_RE.finditer(nc):
            t = resolve_spec(m.group(1), self.path)
            if t:
                self.dyn_imports.append((m.start(), t))

        # top-level const string qiymatlari (BASE = "/api/v1/majlis" ...)
        for pos, name in self.decls:
            lit = self._first_lit_after_assign(pos)
            if lit is not None:
                self.consts[name] = lit

        # object-literal member diapazonlari
        for idx, (pos, name) in enumerate(self.decls):
            end = self.decls[idx + 1][0] if idx + 1 < len(self.decls) else len(bl)
            head = bl[pos:min(end, pos + 300)]
            if not re.search(r"=\s*(?:\([^)]*\)\s*=>\s*\(\s*)?\{", head):
                continue
            ms = list(MEMBER_RE.finditer(bl, pos, end))
            if not ms:
                continue
            self.members[name] = [
                (mm.start(), ms[k + 1].start() if k + 1 < len(ms) else end, mm.group(1))
                for k, mm in enumerate(ms)
            ]
        # `export const tasksApi = createTasksApi(api)` — factory a'zolarini meros qiladi
        for pos, name in self.decls:
            m = re.match(r"(?:export\s+)?const\s+[\w$]+\s*=\s*([\w$]+)\(\s*[\w$]*\s*\)\s*;", bl[pos:pos + 200])
            if m and m.group(1) in self.members and name not in self.members:
                self.members[name] = [("alias", m.group(1), mem) for _, _, mem in self.members[m.group(1)]]

    def _first_lit_after_assign(self, pos):
        line_end = self.src.find("\n", pos)
        line_end = len(self.src) if line_end < 0 else line_end
        line = self.sc.blank[pos:line_end]
        if not re.match(r"(?:export\s+)?const\s+[\w$]+\s*(?::\s*[\w$<>\[\]| ]+)?=", line):
            return None
        for a, b, raw, q in self.sc.lits:
            if pos <= a < line_end:
                return raw  # `process.env.X || "/api/v1"` — fallback literal
        return None

    # --- symbol helpers -----------------------------------------------------
    def sym_at(self, pos: int) -> str:
        cur = "__module__"
        for p, name in self.decls:
            if p <= pos:
                cur = name
            else:
                break
        return cur

    def member_at(self, sym: str, pos: int) -> str | None:
        for a, b, mem in self.members.get(sym, []):
            if a == "alias":
                return None
            if a <= pos < b:
                return mem
        return None

    def sym_ranges(self):
        bl = self.sc.blank
        out = []
        first = self.decls[0][0] if self.decls else len(bl)
        out.append(("__module__", 0, first))
        for idx, (pos, name) in enumerate(self.decls):
            end = self.decls[idx + 1][0] if idx + 1 < len(self.decls) else len(bl)
            out.append((name, pos, end))
        return out


# ---------------------------------------------------------------------------
# 4. URL va WS foydalanishlarini aniqlash
# ---------------------------------------------------------------------------

def resolve_template(raw: str, consts: dict[str, str], depth=0) -> str:
    def rep(m):
        expr = m.group(1).strip()
        if depth < 4 and re.fullmatch(r"[\w$]+", expr) and expr in consts:
            return resolve_template(consts[expr], consts, depth + 1)
        return "{*}"
    return re.sub(r"\$\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}", rep, raw)


def normalize_url(s: str, axios_relative: bool) -> str | None:
    s = re.sub(r"^https?://[^/]+", "", s)
    s = s.split("?", 1)[0].split("#", 1)[0]
    if s.startswith("/api/v1/") or s == "/api/v1":
        s = s[4:]
    elif s.startswith("/v1/"):
        pass
    elif axios_relative and s.startswith("/"):
        s = "/v1" + s
    elif axios_relative and s.startswith("{*}/"):
        s = "/v1" + s[3:]
    else:
        return None
    # oxiridagi `${qs}` kabi segmentga yopishgan wildcard — query string
    s = re.sub(r"(?<=[^/])\{\*\}$", "", s)
    s = s.rstrip("/") or "/"
    return s


AXIOS_CALL_RE = re.compile(r"\bapi\s*\.\s*(get|post|put|patch|delete)\s*(?:<[^()]*?>)?\s*\(\s*$")
XHR_OPEN_RE = re.compile(r"\.open\(\s*[\"'`](\w+)[\"'`]\s*,\s*$")
METHOD_KW_RE = re.compile(r"\bmethod\s*:\s*[\"'`](\w+)[\"'`]")


def detect_method(mod: Module, a: int, b: int, next_lit: int) -> str | None:
    before = mod.sc.nocomment[max(0, a - 120):a]
    m = AXIOS_CALL_RE.search(before)
    if m:
        return m.group(1).upper()
    m = XHR_OPEN_RE.search(before)
    if m:
        return m.group(1).upper()
    window = mod.src[b:min(next_lit, b + 500)]
    m = METHOD_KW_RE.search(window)
    if m:
        return m.group(1).upper()
    return None


def extract_uses(mod: Module):
    """-> {(sym, member|None): [use dict]}"""
    uses = defaultdict(list)
    lits = mod.sc.lits
    url_lits = []
    for idx, (a, b, raw, q) in enumerate(lits):
        before = mod.sc.nocomment[max(0, a - 120):a]
        axios = bool(AXIOS_CALL_RE.search(before))
        resolved = resolve_template(raw, mod.consts) if q == "`" else raw
        url = normalize_url(resolved, axios)
        # `${BASE}/x` ko'rinishidagi const'lar o'zi deklaratsiya — chaqiruv emas
        if url and not _is_const_decl_literal(mod, a):
            url_lits.append((idx, a, b, url))
        if raw.endswith("-sw.js"):
            sw = PUBLIC / raw.lstrip("/")
            if sw.is_file():
                sym = mod.sym_at(a)
                uses[(sym, mod.member_at(sym, a))].append({"kind": "module", "path": sw, "line": mod.line_of(a)})
    # `uploadWithProgress("POST", BASE, form)` — URL const'ning o'zi argument sifatida
    url_consts = {n: normalize_url(resolve_template(v, mod.consts), False) for n, v in mod.consts.items()}
    url_consts = {n: u for n, u in url_consts.items() if u}
    if url_consts:
        rx = re.compile(r"[(,]\s*(" + "|".join(map(re.escape, url_consts)) + r")\s*[,)]")
        for m in rx.finditer(mod.sc.blank):
            a = m.start(1)
            url_lits.append((-1, a, m.end(1), url_consts[m.group(1)]))
        url_lits.sort(key=lambda x: x[1])
    for k, (idx, a, b, url) in enumerate(url_lits):
        nxt = url_lits[k + 1][1] if k + 1 < len(url_lits) else len(mod.src)
        method = detect_method(mod, a, b, nxt)
        sym = mod.sym_at(a)
        uses[(sym, mod.member_at(sym, a))].append(
            {"kind": "http", "url": url, "method": method, "line": mod.line_of(a)}
        )

    bl = mod.sc.blank
    lit_at = {a: raw for a, b, raw, q in lits}
    for m in re.finditer(r"\bwsClient\s*\.\s*(on|connect|subscribeTask)\s*\(\s*", bl):
        pos = m.end()
        sym = mod.sym_at(m.start())
        key = (sym, mod.member_at(sym, m.start()))
        line = mod.line_of(m.start())
        if m.group(1) == "connect":
            uses[key].append({"kind": "ws_connect", "channel": "/ws/{user_id}", "line": line})
        elif m.group(1) == "subscribeTask":
            uses[key].append({"kind": "ws_send", "channel": "/ws/{user_id}", "action": "subscribe_task", "line": line})
        elif pos in lit_at:
            uses[key].append({"kind": "ws_event", "event": lit_at[pos], "line": line})
        else:
            # `const flagEvents = ["task.flag_set", ...]; flagEvents.map(evt => wsClient.on(evt, ...))`
            back = mod.src[max(0, m.start() - 700):m.start()]
            arr = list(re.finditer(r"\[([^\[\]]*)\]", back))
            if arr:
                for ev in re.findall(r"[\"']([a-z_]+(?:\.[a-z_]+)+)[\"']", arr[-1].group(1)):
                    uses[key].append({"kind": "ws_event", "event": ev, "line": line})
    for m in re.finditer(r"\bnew\s+WebSocket\s*\(", bl):
        seg = mod.src[max(0, m.start() - 400):m.start()]
        if "/ws/meeting/" in seg:
            sym = mod.sym_at(m.start())
            uses[(sym, mod.member_at(sym, m.start()))].append(
                {"kind": "ws_connect", "channel": "/ws/meeting/{session_id}", "line": mod.line_of(m.start())}
            )
    return uses


def _is_const_decl_literal(mod: Module, a: int) -> bool:
    line_start = mod.src.rfind("\n", 0, a) + 1
    line = mod.sc.blank[line_start:a]
    return bool(re.match(r"\s*(?:export\s+)?const\s+[A-Z][A-Z0-9_]*\s*(?::\s*\w+)?\s*=\s*(?:process\.env\.\w+\s*\|\|\s*)?$", line))


# ---------------------------------------------------------------------------
# 5. Symbol grafi va sahifalar bo'yicha yetib borish
# ---------------------------------------------------------------------------

class Graph:
    def __init__(self, files: list[Path]):
        self.mods: dict[Path, Module] = {}
        for f in files:
            try:
                self.mods[f] = Module(f)
            except Exception as e:  # noqa: BLE001
                print(f"  ! {rel(f)}: {e}", file=sys.stderr)
        self.uses = {p: extract_uses(m) for p, m in self.mods.items()}
        self.deps_cache: dict[tuple, set] = {}

    def resolve_export(self, path: Path, name: str, seen=None) -> list[tuple]:
        """-> [(path, sym)] ; sym='*' butun modul"""
        seen = seen or set()
        if (path, name) in seen or path not in self.mods:
            return [(path, "*")] if path in self.mods else []
        seen.add((path, name))
        mod = self.mods[path]
        if name == "*":
            return [(path, "*")]
        if name in mod.exports:
            return [(path, mod.exports[name])]
        if name in mod.named_reexports:
            t, n = mod.named_reexports[name]
            return self.resolve_export(t, n, seen)
        for t in mod.star_reexports:
            r = self.resolve_export(t, name, seen)
            if r and r != [(t, "*")]:
                return r
        if name in {d for _, d in mod.decls}:
            return [(path, name)]
        return [(path, "*")]

    def node_deps(self, path: Path, sym: str, member: str | None) -> set:
        key = (path, sym, member)
        if key in self.deps_cache:
            return self.deps_cache[key]
        mod = self.mods[path]
        out: set = set()
        bl = mod.sc.blank_noimport
        ranges = []
        if sym == "*":
            ranges = [(0, len(bl))]
        else:
            for name, a, b in mod.sym_ranges():
                if name == sym:
                    if member:
                        for ma, mb, mem in mod.members.get(sym, []):
                            if ma == "alias":
                                # instance -> factory member
                                if mem == member:
                                    out.add((path, mb, mem))
                            elif mem == member:
                                ranges.append((ma, mb))
                        if not ranges and not out:
                            ranges.append((a, b))
                    else:
                        ranges.append((a, b))
        body = " ".join(bl[a:b] for a, b in ranges)
        idents = set(IDENT_RE.findall(body))
        # intra-file
        top = {n for _, n in mod.decls}
        for n in idents & top:
            if n != sym:
                out.add((path, n, None))
        # module-level kod (decl'lardan oldin) — modul yuklanganda doim ishlaydi
        if sym != "__module__":
            out.add((path, "__module__", None))
        # importlar
        for local, (tpath, tname) in mod.imports.items():
            if local not in idents or tpath not in self.mods:
                continue
            for rpath, rsym in self.resolve_export(tpath, tname):
                if rsym == "*":
                    acc = set(re.findall(rf"\b{re.escape(local)}\s*\.\s*([\w$]+)", body))
                    if acc:
                        for a_ in acc:
                            for rp2, rs2 in self.resolve_export(rpath, a_):
                                out.add((rp2, rs2, None))
                    else:
                        out.add((rpath, "*", None))
                    continue
                rmod = self.mods[rpath]
                if rsym in rmod.members:
                    total = len(re.findall(rf"\b{re.escape(local)}\b", body))
                    acc = re.findall(rf"\b{re.escape(local)}\s*\.\s*([\w$]+)", body)
                    for a_ in set(acc):
                        out.add((rpath, rsym, a_))
                    if total > len(acc):
                        out.add((rpath, rsym, None))
                else:
                    out.add((rpath, rsym, None))
        # dinamik importlar (next/dynamic, lazy) — chaqiruv joyidagi symbol'ga
        for pos, t in mod.dyn_imports:
            if t in self.mods and any(a <= pos < b for a, b in ranges):
                out.add((t, "*", None))
        self.deps_cache[key] = out
        return out

    def node_uses(self, path: Path, sym: str, member: str | None):
        u = self.uses[path]
        if sym == "*":
            for (s, m), lst in u.items():
                for x in lst:
                    yield x
            return
        for (s, m), lst in u.items():
            if s != sym:
                continue
            if member is None or m is None or m == member:
                for x in lst:
                    yield x

    def reach(self, root: Path):
        """-> [(use, source_file)]"""
        seen = set()
        stack = [(root, "*", None)]
        found = []
        while stack:
            node = stack.pop()
            if node in seen:
                continue
            seen.add(node)
            path, sym, member = node
            if path not in self.mods:
                continue
            for u in self.node_uses(path, sym, member):
                if u["kind"] == "module":
                    stack.append((u["path"], "*", None))
                else:
                    found.append((u, path))
            for d in self.node_deps(path, sym, member):
                stack.append(d)
        return found


def collect_files() -> list[Path]:
    files = []
    for base in (FE, SHARED):
        for p in base.rglob("*"):
            if p.suffix in SOURCE_EXTS and p.is_file() and "node_modules" not in p.parts \
                    and ".next" not in p.parts and not re.search(r"\.(test|spec)\.", p.name) \
                    and "__tests__" not in p.parts:
                files.append(p)
    files += [p for p in PUBLIC.glob("*.js") if p.is_file()]
    return files


def page_route(p: Path) -> str:
    parts = p.relative_to(FE / "app").parts[:-1]
    parts = [x for x in parts if not (x.startswith("(") and x.endswith(")"))]
    return "/" + "/".join(parts) if parts else "/"


# ---------------------------------------------------------------------------
# 6. Endpoint moslashtirish
# ---------------------------------------------------------------------------

def compile_paths(spec: dict):
    out = []
    for path in spec["paths"]:
        segs = [s for s in path.split("/") if s]
        out.append((path, segs))
    return out


def match_path(url: str, compiled) -> str | None:
    usegs = [s for s in url.split("/") if s]
    best, best_score = None, -1
    for path, segs in compiled:
        if len(segs) != len(usegs):
            continue
        score = 0
        ok = True
        for us, ps in zip(usegs, segs):
            p_param = ps.startswith("{") and ps.endswith("}")
            if us == ps:
                score += 2
            elif us == "{*}" or "{*}" in us:
                if not p_param and "{*}" not in us:
                    ok = False
                    break
                if not p_param:
                    pat = "^" + re.escape(us).replace(re.escape("{*}"), ".+") + "$"
                    if not re.match(pat, ps):
                        ok = False
                        break
                score += 1 if p_param else 0
            elif p_param:
                score += 1
            else:
                ok = False
                break
        if ok and score > best_score:
            best, best_score = path, score
    return best


# ---------------------------------------------------------------------------
# 7. Android (Retrofit) — qo'shimcha: web'da ishlatilmasa ham mobil ishlatadimi
# ---------------------------------------------------------------------------

RETROFIT_RE = re.compile(r"@(GET|POST|PUT|PATCH|DELETE|HTTP)\(\s*(?:method\s*=\s*\"(\w+)\"\s*,\s*path\s*=\s*)?\"([^\"]+)\"")


def android_uses():
    out = []
    if not PLATFORM.is_dir():
        return out
    for p in PLATFORM.rglob("*.kt"):
        if "/test/" in str(p) or "/androidTest/" in str(p) or "/build/" in str(p):
            continue
        src = p.read_text(encoding="utf-8", errors="replace")
        for m in RETROFIT_RE.finditer(src):
            method = (m.group(2) or m.group(1)).upper()
            path = m.group(3).split("?")[0]
            path = re.sub(r"\{[^}]+\}", "{*}", path)
            url = "/v1/" + path.lstrip("/")
            out.append({"method": method, "url": url.rstrip("/"), "file": rel(p),
                        "line": src.count("\n", 0, m.start()) + 1})
    return out


# ---------------------------------------------------------------------------
# 8. WebSocket katalogi (backend/app/api/v1/ws.py + emitterlar — qo'lda tasdiqlangan)
# ---------------------------------------------------------------------------

WS_EVENTS = [
    # event, payload maydonlari, kim yuboradi, kimga
    ("task.created", "task_id, creator_id, dept_id, assignee_ids[]",
     "tasks/events.py publish_task_created → Kafka → dashboard_consumer", "dept + assignees + creator"),
    ("task.status_changed", "task_id, old_status, new_status, changed_by, dept_id",
     "tasks/events.py publish_task_status_changed → Kafka", "dept (+assignees/creator agar payloadda bo'lsa)"),
    ("task.cancelled", "task_id, cancelled_by, reason, dept_id, creator_id, assignee_ids[]",
     "tasks/events.py publish_task_cancelled → Kafka", "dept + assignees + creator"),
    ("task.overdue", "task_id, … (celery deadline_check)",
     "celery/tasks/deadline_check.py → Kafka", "dept + assignees + creator"),
    ("task.response_created", "task_id, response_id, author_id, dept_id, root_task_id, creator_id",
     "tasks/events.py publish_task_response_created → Kafka", "dept + creator"),
    ("task.comment_created", "task_id, comment_id, author_id, dept_id, creator_id",
     "tasks/events.py → Kafka", "faqat `subscribe_task` qilgan ulanishlar"),
    ("task.comment_updated", "task_id, comment_id, author_id",
     "tasks/events.py → Kafka", "faqat `subscribe_task` qilgan ulanishlar"),
    ("task.comment_deleted", "task_id, comment_id, deleted_by",
     "tasks/events.py → Kafka", "faqat `subscribe_task` qilgan ulanishlar"),
    ("blocker.created", "blocker_id, task_id, reporter_id, dept_id",
     "shared/kafka/producer.py publish_blocker_created → Kafka", "dept"),
    ("blocker.resolved", "blocker_id, task_id, resolver_id",
     "shared/kafka/producer.py publish_blocker_resolved → Kafka", "(dept_id yo'q → hech kimga yetmaydi)"),
    ("score.update", "user_id, task_id, delta, reason",
     "shared/kafka/producer.py publish_score_update (chaqiruvchi topilmadi)", "—"),
    ("audio.transcripts.final", "session_id, transcript_id, text, user_id, …",
     "stt_worker / audio.finalize / audio.api → Kafka", "sessiya egasi (user_id)"),
    ("ai.task.commands", "user_id, session_id, commands…",
     "celery/tasks/ai_analysis_worker.py → Kafka", "sessiya egasi (user_id)"),
    ("assistant.draft.created", "{} yoki qisqa ma'lumot",
     "assistant/events.py notify_reviewers (to'g'ridan-to'g'ri broadcast)", "candidate:read huquqli rollar"),
    ("assistant.draft.changed", "{}", "assistant/events.py notify_reviewers", "candidate:read huquqli rollar"),
    ("assistant.draft.routed", "{}", "assistant/events.py notify_reviewers", "candidate:read huquqli rollar"),
    ("majlis.created", "{majlis_id}", "majlis/service.py notify_watchers", "majlis yaratuvchisi + ishtirokchilar"),
    ("majlis.updated", "{majlis_id}", "majlis/service.py notify_watchers", "majlis yaratuvchisi + ishtirokchilar"),
    ("majlis.cancelled", "{majlis_id}", "majlis/service.py notify_watchers", "majlis yaratuvchisi + ishtirokchilar"),
    ("subscribe_task.ok / .denied", "task_id", "ws.py (subscribe_task javobi)", "so'rovchi ulanish"),
    ("unsubscribe_task.ok", "task_id", "ws.py", "so'rovchi ulanish"),
]
WS_BACKEND_EVENTS = {e[0] for e in WS_EVENTS}


# ---------------------------------------------------------------------------
# 9. Yig'ish
# ---------------------------------------------------------------------------

def md_list(items, limit=None):
    items = sorted(items)
    if limit and len(items) > limit:
        return ", ".join(f"`{x}`" for x in items[:limit]) + f" … (+{len(items) - limit})"
    return ", ".join(f"`{x}`" for x in items)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--openapi", help="tayyor openapi.json (aks holda docker'dan olinadi)")
    args = ap.parse_args()

    print("• OpenAPI olinmoqda…")
    spec = json.loads(Path(args.openapi).read_text()) if args.openapi else dump_openapi()
    compiled = compile_paths(spec)

    print("• Frontend tahlil qilinmoqda…")
    files = collect_files()
    g = Graph(files)
    pages = sorted(p for p in (FE / "app").rglob("page.tsx"))
    layouts = sorted(p for p in (FE / "app").rglob("layout.tsx"))

    # endpoint -> {pages, layouts, callsites}
    usage = defaultdict(lambda: {"pages": set(), "layouts": set(), "callsites": set()})
    unmatched = defaultdict(lambda: {"pages": set(), "callsites": set()})
    ws_usage = defaultdict(lambda: {"pages": set(), "layouts": set(), "callsites": set()})

    def record(root: Path, is_layout: bool):
        route = page_route(root)
        label = f"{route} (layout: {rel(root)})" if is_layout else route
        for u, src_path in g.reach(root):
            site = f"{rel(src_path)}:{u['line']}"
            if u["kind"] == "http":
                path = match_path(u["url"], compiled)
                method = (u["method"] or "GET").lower()
                if path and method not in spec["paths"][path] and not u["method"]:
                    # metod aniqlanmagan — yo'lda bitta operatsiya bo'lsa o'sha
                    ops = [m for m in spec["paths"][path] if m in HTTP_METHODS]
                    if len(ops) == 1:
                        method = ops[0]
                if path and method in spec["paths"][path]:
                    d = usage[(path, method)]
                    (d["layouts"] if is_layout else d["pages"]).add(label)
                    d["callsites"].add(site)
                else:
                    d = unmatched[(u["method"] or "GET?", u["url"])]
                    d["pages"].add(label)
                    d["callsites"].add(site)
            else:
                key = (u["kind"], u.get("channel") or u.get("event"), u.get("action"))
                d = ws_usage[key]
                (d["layouts"] if is_layout else d["pages"]).add(label)
                d["callsites"].add(site)

    for p in pages:
        record(p, False)
    for p in layouts:
        record(p, True)

    # Hech qaysi sahifadan yetib bo'lmaydigan, lekin kodda bor chaqiruvlar
    orphan = defaultdict(set)
    for path, uses in g.uses.items():
        for (_, _), lst in uses.items():
            for u in lst:
                if u["kind"] != "http":
                    continue
                mp = match_path(u["url"], compiled)
                method = (u["method"] or "GET").lower()
                if mp and method not in spec["paths"][mp] and not u["method"]:
                    ops = [m for m in spec["paths"][mp] if m in HTTP_METHODS]
                    if len(ops) == 1:
                        method = ops[0]
                if mp and method in spec["paths"][mp] and (mp, method) not in usage:
                    orphan[(mp, method)].add(f"{rel(path)}:{u['line']}")

    print("• Android (Retrofit) tekshirilmoqda…")
    android = defaultdict(set)
    for a in android_uses():
        mp = match_path(a["url"], compiled)
        if mp and a["method"].lower() in spec["paths"][mp]:
            android[(mp, a["method"].lower())].add(f"{a['file']}:{a['line']}")

    # --- spec'ni boyitish -----------------------------------------------------
    total = used = 0
    unused_rows = []
    tag_stats = defaultdict(lambda: [0, 0])
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            if method not in HTTP_METHODS:
                continue
            total += 1
            tag = (op.get("tags") or ["(teg yo'q)"])[0]
            tag_stats[tag][0] += 1
            d = usage.get((path, method))
            web_used = bool(d and (d["pages"] or d["layouts"]))
            lines = []
            if web_used:
                used += 1
                tag_stats[tag][1] += 1
                op["x-frontend-used"] = True
                op["x-frontend-pages"] = sorted(d["pages"])
                if d["layouts"]:
                    op["x-frontend-layouts"] = sorted(d["layouts"])
                op["x-frontend-callsites"] = sorted(d["callsites"])
                lines.append("### 🟢 Web frontendda ishlatiladi")
                if d["pages"]:
                    lines.append(f"**Sahifalar ({len(d['pages'])}):** " + md_list(d["pages"]))
                if d["layouts"]:
                    lines.append("**Layout orqali (shu layout ostidagi BARCHA sahifalarda):** " + md_list(d["layouts"]))
                lines.append("**Chaqiruv joyi:** " + md_list(d["callsites"], 12))
            else:
                op["x-frontend-used"] = False
                lines.append("### ⚪ Web frontendda ishlatilmaydi")
                if (path, method) in orphan:
                    op["x-frontend-dead-callsites"] = sorted(orphan[(path, method)])
                    lines.append("Kodda chaqiruv bor, lekin hech bir sahifadan yetib borilmaydi: "
                                 + md_list(orphan[(path, method)], 8))
            if (path, method) in android:
                op["x-android-callsites"] = sorted(android[(path, method)])
                lines.append("**📱 Android ilova:** " + md_list(android[(path, method)], 6))
            if not web_used:
                unused_rows.append((tag, method.upper(), path, (path, method) in android))
            badge = "🟢" if web_used else ("📱" if (path, method) in android else "⚪")
            op["summary"] = f"{badge} {op.get('summary') or op.get('operationId', '')}"
            op["description"] = "\n\n".join(lines) + ("\n\n---\n\n" + op["description"] if op.get("description") else "")

    # --- WebSocket kanallari --------------------------------------------------
    def ws_pages(key):
        d = ws_usage.get(key)
        if not d:
            return set(), set(), set()
        return d["pages"], d["layouts"], d["callsites"]

    fe_events = {k[1] for k in ws_usage if k[0] == "ws_event"}
    ev_rows = ["| Event | Payload (`data`) | Manba (backend) | Kimga yuboriladi | Web tinglovchi (sahifa / layout) |",
               "|---|---|---|---|---|"]
    for ev, payload, emitter, target in WS_EVENTS:
        pg, ly, cs = ws_pages(("ws_event", ev, None))
        if pg or ly:
            who = "🟢 " + md_list(pg | {f"LAYOUT {x}" for x in ly}, 10) + "<br>" + md_list(cs, 6)
        else:
            who = "⚪ tinglanmaydi"
        ev_rows.append(f"| `{ev}` | {payload} | {emitter} | {target} | {who} |")
    ghost = sorted(fe_events - WS_BACKEND_EVENTS)
    ghost_rows = []
    for ev in ghost:
        pg, ly, cs = ws_pages(("ws_event", ev, None))
        ghost_rows.append(f"| `{ev}` | {md_list(cs, 6)} |")

    user_pg, user_ly, user_cs = ws_pages(("ws_connect", "/ws/{user_id}", None))
    sub_pg, sub_ly, sub_cs = ws_pages(("ws_send", "/ws/{user_id}", "subscribe_task"))
    meet_pg, meet_ly, meet_cs = ws_pages(("ws_connect", "/ws/meeting/{session_id}", None))

    def where(pg, ly, cs):
        parts = []
        if ly:
            parts.append("**Layout orqali (barcha ichki sahifalar):** " + md_list(ly))
        if pg:
            parts.append(f"**Sahifalar ({len(pg)}):** " + md_list(pg))
        if cs:
            parts.append("**Chaqiruv joyi:** " + md_list(cs, 8))
        return "\n\n".join(parts) or "⚪ Web frontendda ishlatilmaydi"

    ws_user_desc = f"""**Protokol:** WebSocket (`ws://` / `wss://`) — nginx `/ws/` → api:8000. REST emas, Swagger "Try it out" ishlamaydi.

**Ulanish:** `wss://<host>/ws/{{user_id}}?token=<access_token>`
- `token` — JWT access token; `sub` == `user_id` bo'lishi shart.
- Yopilish kodlari: `4001` — token yaroqsiz / user_id mos emas / user topilmadi (frontend tokenni yangilab qayta ulanadi).

**Client → Server xabarlari**
| Xabar | Javob | Izoh |
|---|---|---|
| `ping` (matn) | `pong` (matn) | Keepalive, frontend har 30s yuboradi |
| `{{"action":"subscribe_task","task_id":"<uuid>"}}` | `{{"event":"subscribe_task.ok"}}` yoki `subscribe_task.denied` | Izoh (comment) eventlarini olish; ruxsat: super_admin / yaratuvchi / ijrochi |
| `{{"action":"unsubscribe_task","task_id":"<uuid>"}}` | `{{"event":"unsubscribe_task.ok"}}` | |

**Server → Client xabar formati:** `{{"event": "<nom>", "data": {{...}}}}`

{chr(10).join(ev_rows)}

**⚠️ Frontend tinglaydi, lekin backend bu kanalga hech qachon yubormaydi:**

| Event | Tinglovchi |
|---|---|
{chr(10).join(ghost_rows) if ghost_rows else "| — | — |"}

---

### Web frontendda ishlatilishi
🟢 Ulanish (`wsClient.connect`):

{where(user_pg, user_ly, user_cs)}

🟢 `subscribe_task` yuborish:

{where(sub_pg, sub_ly, sub_cs)}
"""
    ws_meet_desc = f"""**Protokol:** WebSocket. Audio yozish (Gemini batch flow) vaqtida sessiya "tirik"ligini bildiruvchi kanal.

**Ulanish:** `wss://<host>/ws/meeting/{{session_id}}?token=<access_token>`

| Yopilish kodi | Sabab |
|---|---|
| `4001` | token yaroqsiz |
| `4003` | session_id UUID emas yoki sessiya boshqa userga tegishli |
| `4004` | sessiya topilmadi |
| `4005` | sessiya `RECORDING` holatida emas |

**Client → Server:** `ping` (har 10s) → **Server:** `pong` + `audio_sessions.last_heartbeat_at` yangilanadi.

**Uzilganda:** grace timer (default 120s, `heartbeat_grace_seconds`) boshlanadi; shu vaqt ichida qayta ulanilmasa Kafka `audio.session.finalize` (trigger=`heartbeat_grace`) chiqariladi.

---

### Web frontendda ishlatilishi
{where(meet_pg, meet_ly, meet_cs)}
"""
    ws_param = lambda n, d: {"name": n, "in": "path", "required": True, "schema": {"type": "string", "format": "uuid"}, "description": d}
    tok = {"name": "token", "in": "query", "required": True, "schema": {"type": "string"}, "description": "JWT access token"}
    spec["paths"]["/ws/{user_id}"] = {"get": {
        "tags": ["WebSocket"], "operationId": "ws_user_channel",
        "summary": ("🟢 " if (user_pg or user_ly) else "⚪ ") + "WS — real-time dashboard / task / majlis / assistant eventlari",
        "description": ws_user_desc,
        "parameters": [ws_param("user_id", "Joriy foydalanuvchi ID (token sub bilan bir xil)"), tok],
        "responses": {"101": {"description": "Switching Protocols — WebSocket ulanish"}},
        "x-protocol": "websocket",
        "x-websocket": {
            "client_messages": ["ping", "subscribe_task", "unsubscribe_task"],
            "server_events": [{"event": e, "payload": p, "source": s, "recipients": t} for e, p, s, t in WS_EVENTS],
            "frontend_listened_but_never_sent": ghost,
            "close_codes": {"4001": "auth failed"},
        },
        "x-frontend-used": bool(user_pg or user_ly),
        "x-frontend-pages": sorted(user_pg), "x-frontend-layouts": sorted(user_ly),
        "x-frontend-callsites": sorted(user_cs),
    }}
    spec["paths"]["/ws/meeting/{session_id}"] = {"get": {
        "tags": ["WebSocket"], "operationId": "ws_meeting_heartbeat",
        "summary": ("🟢 " if (meet_pg or meet_ly) else "⚪ ") + "WS — audio yozish heartbeat kanali",
        "description": ws_meet_desc,
        "parameters": [ws_param("session_id", "Audio sessiya ID"), tok],
        "responses": {"101": {"description": "Switching Protocols — WebSocket ulanish"}},
        "x-protocol": "websocket",
        "x-websocket": {"client_messages": ["ping"], "server_messages": ["pong"],
                        "close_codes": {"4001": "auth", "4003": "forbidden/bad id", "4004": "not found", "4005": "not recording"},
                        "on_disconnect": "grace timer → kafka audio.session.finalize"},
        "x-frontend-used": bool(meet_pg or meet_ly),
        "x-frontend-pages": sorted(meet_pg), "x-frontend-layouts": sorted(meet_ly),
        "x-frontend-callsites": sorted(meet_cs),
    }}

    # streaming endpointlar
    streaming = []
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            if method in HTTP_METHODS and op.get("operationId", "").startswith(("stream_", "download_")):
                streaming.append(f"`{method.upper()} {path}`")

    # info.description
    notes = spec.get("x-generation-notes", {})
    tag_table = "\n".join(
        f"| {t} | {a} | {u} | {a - u} |" for t, (a, u) in sorted(tag_stats.items())
    )
    unmatched_rows = "\n".join(
        f"| {m} | `{u}` | {md_list(d['pages'], 6)} | {md_list(d['callsites'], 4)} |"
        for (m, u), d in sorted(unmatched.items())
    ) or "| — | — | — | — |"
    spec["info"]["description"] = f"""
**KOTIBIYAT (hokimlik) API.** Base URL: `/api` (nginx) → backend; barcha REST yo'llar `/v1` prefiksli. Auth: `Authorization: Bearer <access_token>`.

### Belgilar
- 🟢 — web frontendda ishlatiladi (qaysi sahifada — har bir endpoint ichida `Sahifalar` va `Chaqiruv joyi`)
- 📱 — webda yo'q, lekin Android ilova (platform/) ishlatadi
- ⚪ — hech bir mijozda topilmadi (Telegram bot / tashqi integratsiya / eskirgan bo'lishi mumkin)

**Qamrov:** {used} / {total} REST endpoint web frontendda ishlatiladi.

### Transportlar
| Tur | Qayerda | Izoh |
|---|---|---|
| REST (JSON) | `/api/v1/*` | asosiy |
| WebSocket | `/ws/{{user_id}}`, `/ws/meeting/{{session_id}}` | **WebSocket** tegi ostida batafsil (eventlar, tinglovchi sahifalar) |
| Streaming (fayl/audio) | {", ".join(streaming) or "—"} | `StreamingResponse`, Range qo'llab-quvvatlanadi (audio-stream) |
| XHR upload (progress) | `lib/majlisApi.ts`, `lib/assistantApi.ts` | REST endpointlar, faqat transport XHR |
| Service Worker | `frontend/public/audio-upload-sw.js` | audio chunk'larni fon rejimida `POST /v1/audio/sessions/{{id}}/chunks` |
| Kafka (ichki) | backend ↔ worker'lar | mijozga ochiq emas; WS eventlarning manbai |
| SSE / Socket.IO / GraphQL | — | ishlatilmaydi |

### Teglar bo'yicha qamrov
| Teg | Jami | Webda ishlatiladi | Ishlatilmaydi |
|---|---|---|---|
{tag_table}

### ⚠️ Frontend chaqiradi, lekin backendda mos endpoint yo'q
| Metod | URL | Sahifa | Chaqiruv joyi |
|---|---|---|---|
{unmatched_rows}

### Generatsiya
`python3 scripts/gen_api_docs.py` — statik tahlil (import grafi + URL literallari). `response_class=None` sabab jonli `/api/openapi.json` 500 beradigan route'lar: {", ".join(f"`{x}`" for x in notes.get("response_class_none_routes", [])) or "—"}.
"""
    spec.setdefault("tags", [])
    if not any(t.get("name") == "WebSocket" for t in spec["tags"]):
        spec["tags"].insert(0, {"name": "WebSocket", "description": "Real-time kanallar (REST emas — Try it out ishlamaydi)"})
    spec.pop("x-generation-notes", None)
    spec["servers"] = [{"url": "/api", "description": "nginx (http://localhost:8080/api)"}]

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "openapi.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    html = SWAGGER_HTML.replace("__SPEC__", json.dumps(spec, ensure_ascii=False).replace("</", "<\\/"))
    (OUT / "swagger.html").write_text(html, encoding="utf-8")

    # --- API_USAGE.md ---------------------------------------------------------
    md = [f"# API foydalanish hisoboti\n",
          f"Generatsiya: `python3 scripts/gen_api_docs.py`. Swagger: `docs/api/swagger.html`.\n",
          f"**{used} / {total}** REST endpoint web frontendda ishlatiladi. WebSocket: 2 kanal.\n",
          "## Sahifa → endpointlar\n"]
    page_map = defaultdict(set)
    for (path, method), d in usage.items():
        for pg in d["pages"]:
            page_map[pg].add(f"{method.upper()} {path}")
        for ly in d["layouts"]:
            page_map[ly].add(f"{method.upper()} {path}")
    for k, d in ws_usage.items():
        for pg in d["pages"] | d["layouts"]:
            page_map[pg].add(f"WS {k[1]}" + (f" ({k[2]})" if k[2] else "") if k[0] != "ws_event" else f"WS event {k[1]}")
    for pg in sorted(page_map):
        md.append(f"### `{pg}`\n")
        md += [f"- {x}" for x in sorted(page_map[pg])]
        md.append("")
    md.append("## Web frontendda ishlatilmaydigan endpointlar\n")
    md.append("| Teg | Metod | Yo'l | Android |\n|---|---|---|---|")
    md += [f"| {t} | {m} | `{p}` | {'📱' if a else ''} |" for t, m, p, a in sorted(unused_rows)]
    md.append("\n## Backendda yo'q chaqiruvlar\n")
    md.append("| Metod | URL | Chaqiruv joyi |\n|---|---|---|")
    md += [f"| {m} | `{u}` | {md_list(d['callsites'], 4)} |" for (m, u), d in sorted(unmatched.items())]
    md.append("\n## WS: frontend tinglaydi, backend yubormaydi\n")
    md += [f"- `{e}`" for e in ghost] or ["- —"]
    (OUT / "API_USAGE.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"✓ {used}/{total} endpoint webda ishlatiladi; backendda yo'q chaqiruv: {len(unmatched)}; "
          f"WS ghost event: {len(ghost)}")
    print(f"✓ {rel(OUT / 'openapi.json')}, {rel(OUT / 'swagger.html')}, {rel(OUT / 'API_USAGE.md')}")


SWAGGER_HTML = """<!doctype html>
<html lang="uz">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>KOTIBIYAT API</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/swagger-ui.css">
<style>
  body { margin: 0; background: #fafafa; }
  .swagger-ui .markdown table { border-collapse: collapse; margin: 8px 0; }
  .swagger-ui .markdown td, .swagger-ui .markdown th { border: 1px solid #ddd; padding: 4px 8px; font-size: 12px; vertical-align: top; }
  .swagger-ui .markdown h3 { margin: 6px 0; font-size: 15px; }
</style>
</head>
<body>
<div id="swagger-ui"></div>
<script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/swagger-ui-bundle.js"></script>
<script>
  const spec = __SPEC__;
  window.ui = SwaggerUIBundle({
    spec, dom_id: "#swagger-ui", deepLinking: true, filter: true,
    docExpansion: "none", defaultModelsExpandDepth: 0, tryItOutEnabled: false,
  });
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
