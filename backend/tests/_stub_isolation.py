"""Session-safe sys.modules stubbing for the worker unit tests.

Several worker tests (stt, ai_analysis, ai_task_agent, audio_reaper,
audio_gemini_e2e) run without infrastructure by injecting fake `app.*` and
third-party modules into sys.modules at import time, then loading the module
under test via importlib.

Injecting is fine. NOT restoring is the bug: the stubs stay in sys.modules for
the rest of the pytest session, so every REAL test module imported afterwards
gets the fakes. Symptoms:

    ModuleNotFoundError: No module named 'app.domains.auth'
    AttributeError: 'coroutine' object has no attribute 'status'
    TypeError: 'coroutine' object is not subscriptable

(the last two because a stubbed app.shared.db.session hands out an AsyncMock,
so db.execute() returns a coroutine instead of a Result).

Two non-obvious details this helper handles, both learned the hard way:

1. Restoring sys.modules["pkg.sub"] is only half of it. `from pkg import sub`
   reads the ATTRIBUTE `sub` on the parent package object, which the import
   machinery binds separately. Both must be snapshotted and restored.

2. Placeholder parent packages created here must be removed again, but ONLY
   the ones this helper actually created — a real, already-imported package
   has to be left exactly as it was.

Do NOT try to solve this with a conftest hook that deletes app.* stubs between
modules: the timing is right but modules already imported keep references to
the deleted objects, and the suite gets worse, not better (verified: errors
went 152 -> 201).
"""
from __future__ import annotations

import sys
import types
from contextlib import contextmanager

#: Sentinel for "the parent package had no such attribute before we set it".
_MISSING = object()


class StubRecorder:
    """Records every sys.modules entry a test module injects, so it can be undone.

    Usage in a test module that stubs at import time::

        _stubs = StubRecorder()
        _inject_stubs(_stubs)          # calls _stubs.set(...) / _stubs.ensure_package(...)
        try:
            _spec.loader.exec_module(_mod)
        finally:
            _stubs.restore()

    `restore()` must run in a `finally`: if exec_module raises, un-restored
    stubs break collection of every test module imported after this one.
    """

    def __init__(self) -> None:
        self._saved: dict[str, object] = {}
        self._saved_attrs: dict[tuple[str, str], object] = {}
        self._injected_pkgs: list[str] = []
        self._restored = False
        #: What we installed, in insertion order, so it can be re-applied
        #: per-test by an autouse fixture (parents before children).
        self._stubs: dict[str, object] = {}
        self._pkg_stubs: dict[str, object] = {}
        #: Arbitrary attribute patches on already-real objects (e.g. mutating
        #: `sqlalchemy.select` in place) — see patch_attr().
        self._object_attrs: dict[tuple[int, object, str], object] = {}
        self._object_attr_saved: dict[tuple[int, object, str], object] = {}

    def ensure_package(self, name: str) -> types.ModuleType:
        """Create `name` as a placeholder package if it does not already exist."""
        if name not in sys.modules:
            mod = types.ModuleType(name)
            mod.__path__ = []  # mark as package
            sys.modules[name] = mod
            self._injected_pkgs.append(name)
            self._pkg_stubs[name] = mod
        return sys.modules[name]

    def set(self, name: str, module: object) -> object:
        """Install `module` at `name`, snapshotting whatever was there before.

        Mirrors sys.modules.setdefault semantics used by the existing tests:
        an already-present REAL module is left alone.
        """
        if name in sys.modules:
            return sys.modules[name]
        self._record(name, module)
        return module

    def force(self, name: str, module: object) -> object:
        """Install `module` at `name` even if something is already there."""
        self._record(name, module)
        return module

    def patch_attr(self, obj: object, attr: str, value: object) -> None:
        """Set `obj.attr = value`, snapshotting the original for restore().

        For mutating an attribute on an already-real object in place — e.g.
        overwriting `sqlalchemy.select` on the genuine, already-imported
        sqlalchemy module — where set()/force() don't apply because there is
        no sys.modules entry being swapped. Without this, such a write has no
        recorded "before" state and leaks for the rest of the pytest session,
        corrupting real sqlalchemy for every test module collected afterwards
        (see samaradorlik-u7n).

        Participates in reinstall()/restore() exactly like a module stub, so
        it can be scoped to "live only during this test" via the same
        autouse-fixture pattern.
        """
        key = (id(obj), obj, attr)
        if key not in self._object_attr_saved:
            self._object_attr_saved[key] = getattr(obj, attr, _MISSING)
        setattr(obj, attr, value)
        self._object_attrs[key] = value

    def _record(self, name: str, module: object) -> None:
        # Only snapshot the FIRST time we touch a name, so repeated writes
        # still restore the original rather than an intermediate stub.
        if name not in self._saved:
            self._saved[name] = sys.modules.get(name)
        if "." in name:
            parent_name, _, child = name.rpartition(".")
            parent = sys.modules.get(parent_name)
            if parent is not None and (parent_name, child) not in self._saved_attrs:
                self._saved_attrs[(parent_name, child)] = getattr(parent, child, _MISSING)
        sys.modules[name] = module
        self._stubs[name] = module
        if "." in name:
            parent_name, _, child = name.rpartition(".")
            parent = sys.modules.get(parent_name)
            if parent is not None:
                setattr(parent, child, module)

    def reinstall(self) -> None:
        """Re-apply the recorded stubs, snapshotting whatever is there now.

        Pairs with restore() in an autouse fixture so the stubs are live only
        while a test in this module runs. Packages go back first, so the
        submodule attribute writes below have a parent to bind onto.
        """
        self._restored = False
        self._saved = {}
        self._saved_attrs = {}
        self._injected_pkgs = []
        self._object_attr_saved = {}

        for key, value in self._object_attrs.items():
            _obj_id, obj, attr = key
            self._object_attr_saved[key] = getattr(obj, attr, _MISSING)
            setattr(obj, attr, value)

        for name, mod in self._pkg_stubs.items():
            if name not in sys.modules:
                sys.modules[name] = mod
                self._injected_pkgs.append(name)

        for name, mod in self._stubs.items():
            if name not in self._saved:
                self._saved[name] = sys.modules.get(name)
            if "." in name:
                parent_name, _, child = name.rpartition(".")
                parent = sys.modules.get(parent_name)
                if parent is not None and (parent_name, child) not in self._saved_attrs:
                    self._saved_attrs[(parent_name, child)] = getattr(
                        parent, child, _MISSING
                    )
                    setattr(parent, child, mod)
            sys.modules[name] = mod

    def restore(self) -> None:
        """Undo every injection. Idempotent."""
        if self._restored:
            return
        self._restored = True

        for name, old in self._saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old

        for (parent_name, child), old in self._saved_attrs.items():
            parent = sys.modules.get(parent_name)
            if parent is None:
                continue
            if old is _MISSING:
                try:
                    delattr(parent, child)
                except AttributeError:
                    pass
            else:
                setattr(parent, child, old)

        for key, old in self._object_attr_saved.items():
            _obj_id, obj, attr = key
            if old is _MISSING:
                try:
                    delattr(obj, attr)
                except AttributeError:
                    pass
            else:
                setattr(obj, attr, old)

        for pkg in reversed(self._injected_pkgs):
            sys.modules.pop(pkg, None)


@contextmanager
def stubbed_modules(overrides: dict[str, object], parents: list[str] = ()):
    """Install `overrides` into sys.modules, restoring everything on exit.

    `parents` names packages that must exist for the stubbed submodules to
    hang off. Any that do not already exist are created as placeholders and
    removed again afterwards.

    Restores on exception too — a stub install that raises midway must not
    leave fakes behind, or it takes the whole rest of the session down with it.
    """
    injected_pkgs: list[str] = []
    for pkg in parents:
        if pkg not in sys.modules:
            mod = types.ModuleType(pkg)
            mod.__path__ = []
            sys.modules[pkg] = mod
            injected_pkgs.append(pkg)

    saved: dict[str, object] = {}
    saved_attrs: dict[tuple[str, str], object] = {}

    try:
        for name, value in overrides.items():
            saved[name] = sys.modules.get(name)
            if "." in name:
                parent_name, _, child = name.rpartition(".")
                parent = sys.modules.get(parent_name)
                if parent is not None:
                    saved_attrs[(parent_name, child)] = getattr(parent, child, _MISSING)
                    setattr(parent, child, value)
            sys.modules[name] = value
        yield
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old

        for (parent_name, child), old in saved_attrs.items():
            parent = sys.modules.get(parent_name)
            if parent is None:
                continue
            if old is _MISSING:
                try:
                    delattr(parent, child)
                except AttributeError:
                    pass
            else:
                setattr(parent, child, old)

        for pkg in reversed(injected_pkgs):
            sys.modules.pop(pkg, None)
