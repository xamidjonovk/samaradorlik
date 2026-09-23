"""Navigation permission keys — single source of truth.

Each top-level sidebar module has one ``nav:<module>`` permission key. These
keys gate three things that must agree:

1. Sidebar visibility (frontend reads them from /me/permissions).
2. Route access (frontend redirects away from a module the user cannot see).
3. Backend read routes (``require_nav`` dependency).

``NAV_ORDER`` mirrors the order of the sidebar in
``frontend/src/app/(app)/layout.tsx``. Login redirect picks the first entry the
user is permitted to see, so the two lists must stay in the same order.
"""
from __future__ import annotations

NAV_CATEGORY = "nav"
NAV_PREFIX = "nav:"


def nav_key(module: str) -> str:
    """``"kanban"`` -> ``"nav:kanban"``."""
    return f"{NAV_PREFIX}{module}"


# (module, href, label_uz, label_ru, label_en) in sidebar order.
NAV_MODULES: list[tuple[str, str, str, str, str]] = [
    ("dashboard", "/dashboard", "Dashboard", "Дашборд", "Dashboard"),
    ("problems", "/problems", "Muammolar", "Проблемы", "Problems"),
    ("ai_hokimlik", "/ai-hokimlik", "AI Kengash", "AI Совет", "AI Council"),
    ("kanban", "/kanban", "Kanban", "Канбан", "Kanban"),
    ("tasks", "/tasks", "Topshiriqlar", "Задачи", "Tasks"),
    ("calendar", "/calendar", "Kalendar", "Календарь", "Calendar"),
    ("majlis", "/majlis", "Majlislar", "Заседания", "Meetings"),
    ("review", "/review", "Ko'rib chiqish", "На рассмотрение", "Review"),
    ("reports", "/reports", "Hisobotlar", "Отчёты", "Reports"),
    ("messaging", "/messaging", "Manual xabar", "Ручное сообщение", "Manual message"),
    ("initiatives", "/initiatives", "Tashabbuslar", "Инициативы", "Initiatives"),
    ("region", "/region", "5 yillik tahlil", "5-летний анализ", "5-year analysis"),
    ("virtual_office", "/virtual-office", "Virtual ofis", "Виртуальный офис", "Virtual office"),
    ("org_tree", "/org-tree", "Tashkiliy daraxt", "Оргструктура", "Org tree"),
    ("staff", "/staff", "Xodimlar nazorati", "Контроль сотрудников", "Staff control"),
    ("dashboard_files", "/dashboard-files", "Dashboard uchun", "Для дашборда", "For dashboard"),
    ("admin", "/admin", "Admin", "Админ", "Admin"),
]

# Sidebar order, as permission keys.
NAV_ORDER: list[str] = [nav_key(m) for m, *_ in NAV_MODULES]

NAV_KEYS: set[str] = set(NAV_ORDER)

# Href of each module, for the login redirect.
NAV_HREF: dict[str, str] = {nav_key(m): href for m, href, *_ in NAV_MODULES}

# Granted when a user resolves to zero nav keys, so nobody is ever locked out
# of the whole product by an incomplete permission setup.
DEFAULT_NAV_KEYS: set[str] = {
    nav_key("kanban"),
    nav_key("tasks"),
    nav_key("calendar"),
    nav_key("initiatives"),
}
