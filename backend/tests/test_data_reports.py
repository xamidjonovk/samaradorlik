"""AI-analysed Excel reports: parsing, chart derivation, visibility, versioning.

Run inside a container with the code mounted:
    pytest tests/test_data_reports.py -q
"""
from __future__ import annotations

import io
import uuid
import zipfile
from datetime import datetime
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from openpyxl import Workbook
from sqlalchemy import delete, select

from app.domains.auth.deps import get_current_user
from app.domains.data_reports import analysis as analysis_mod
from app.domains.data_reports import api as reports_api
from app.domains.data_reports.excel import ExcelParseError, parse_excel
from app.domains.data_reports.models import DataReport, DataReportVersion
from app.domains.departments.models import Department
from app.domains.users.models import User
from app.main import app
from app.shared import openai_client
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

# pytest.ini sets asyncio_mode=auto — no module-level asyncio mark, otherwise
# the pure-unit sync tests below get flagged for carrying it.


# ── fixtures ────────────────────────────────────────────────────────────────


def _xlsx(rows: list[list], *, banner: bool = False) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Hisobot"
    if banner:
        ws.append(["2026-yil yanvar oyi hisoboti"])  # merged-title style row
        ws.append([])
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


SAMPLE_ROWS = [
    ["Oy", "Reja", "Fakt"],
    ["Yanvar", 100, 90],
    ["Fevral", 120, 130],
    ["Mart", 110, 105],
]


def test_openai_client_uses_configured_model_and_json_mode(monkeypatch):
    captured: dict = {}

    class Response:
        text = ""
        status_code = 200

        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return {"choices": [{"message": {"content": '{"charts": []}'}}]}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr(openai_client.settings, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(openai_client.settings, "OPENAI_MODEL", "test-model")
    monkeypatch.setattr(openai_client.httpx, "post", fake_post)

    result = openai_client.complete(
        system="system",
        user="workbook",
        max_output_tokens=3000,
        json_mode=True,
    )

    assert result == '{"charts": []}'
    assert captured["url"].endswith("/v1/chat/completions")
    assert captured["json"]["model"] == "test-model"
    assert captured["json"]["max_completion_tokens"] == 3000
    assert captured["json"]["response_format"] == {"type": "json_object"}
    assert captured["headers"]["Authorization"] == "Bearer test-key"


def test_openai_client_uses_specialized_transcription_model(monkeypatch):
    captured: dict = {}

    class Response:
        text = ""
        status_code = 200

        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return {"text": "Salom dunyo"}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr(openai_client.settings, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(openai_client.settings, "OPENAI_STT_MODEL", "gpt-transcribe")
    monkeypatch.setattr(openai_client.httpx, "post", fake_post)

    result = openai_client.transcribe_audio(
        b"webm-audio",
        filename="audio.webm",
        mime_type="audio/webm;codecs=opus",
        language="uz",
    )

    assert result == {"text": "Salom dunyo"}
    assert captured["url"].endswith("/v1/audio/transcriptions")
    assert captured["data"]["model"] == "gpt-transcribe"
    # OpenAI rejects `language=uz` with HTTP 400. Uzbek is carried in the
    # prompt instead, while supported provider language codes remain explicit.
    assert "language" not in captured["data"]
    assert captured["files"]["file"] == (
        "audio.webm",
        b"webm-audio",
        "audio/webm",
    )


def test_openai_client_keeps_supported_transcription_language(monkeypatch):
    captured: dict = {}

    class Response:
        text = ""
        status_code = 200

        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return {"text": "Hello"}

    def fake_post(_url, **kwargs):
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr(openai_client.settings, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(openai_client.httpx, "post", fake_post)

    openai_client.transcribe_audio(
        b"audio",
        filename="audio.webm",
        mime_type="audio/webm",
        language="en",
    )

    assert captured["data"]["language"] == "en"


def test_all_excel_ai_wrappers_use_openai(monkeypatch):
    """Excel'ga tegadigan AI chaqiruvlari bitta mijoz orqali ketishini qo'riqlaydi.

    Ilgari uchinchi bo'lib `dashboard_files.dashboard` ham tekshirilardi. U
    modul endi LLM chaqirmaydi — dashboard kataklardan quriladi
    (`dashboard_files/spec.py`), shuning uchun tekshiriladigan ikkita qoldi.
    """
    from app.domains.dashboard_files import analysis as summary_mod

    calls: list[dict] = []

    def fake_complete(**kwargs):
        calls.append(kwargs)
        return "Xulosa" if not kwargs.get("json_mode") else '{"charts": []}'

    monkeypatch.setattr(analysis_mod, "complete", fake_complete)
    monkeypatch.setattr(summary_mod, "complete", fake_complete)

    assert summary_mod._call_openai("s", "u") == "Xulosa"
    assert analysis_mod._call_openai("s", "u") == {"charts": []}
    assert [call["max_output_tokens"] for call in calls] == [4000, 3000]
    assert [call.get("json_mode", False) for call in calls] == [False, True]


@pytest.fixture
async def org(monkeypatch):
    """root dept ← child dept. rahbar sits at root, xodim + boshliq at child."""
    root_id, child_id, other_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    rahbar_id, boshliq_id, xodim_id, outsider_id = (uuid.uuid4() for _ in range(4))

    # Charts must be derived from the sheet, not invented by a live LLM.
    monkeypatch.setattr(
        analysis_mod,
        "_ask_llm",
        AsyncMock(return_value={
            "summary": "Oylik reja va fakt taqqoslandi",
            "insights": ["Fevralda fakt rejadan oshdi"],
            "charts": [{
                "type": "bar",
                "title": "Oylar bo'yicha reja va fakt",
                "x_column": "Oy",
                "y_columns": ["Reja", "Fakt"],
                "aggregate": "sum",
            }],
        }),
    )
    monkeypatch.setattr(reports_api, "put_object", lambda *a, **k: None)

    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=root_id, name=f"DR_ROOT_{root_id.hex[:4]}"),
            Department(id=child_id, name=f"DR_CHILD_{child_id.hex[:4]}", parent_id=root_id),
            Department(id=other_id, name=f"DR_OTHER_{other_id.hex[:4]}"),
        ])
        await db.flush()
        db.add_all([
            User(id=rahbar_id, username=f"dr_r_{rahbar_id.hex[:6]}",
                 email=f"dr_r_{rahbar_id.hex[:6]}@t.test", full_name="Rahbar",
                 hashed_password="x", role=Role.RAHBAR, department_id=root_id, score=0),
            User(id=boshliq_id, username=f"dr_b_{boshliq_id.hex[:6]}",
                 email=f"dr_b_{boshliq_id.hex[:6]}@t.test", full_name="Boshliq",
                 hashed_password="x", role=Role.BOLIM_BOSHLIGHI, department_id=child_id, score=0),
            User(id=xodim_id, username=f"dr_x_{xodim_id.hex[:6]}",
                 email=f"dr_x_{xodim_id.hex[:6]}@t.test", full_name="Xodim",
                 hashed_password="x", role=Role.XODIM, department_id=child_id, score=0),
            User(id=outsider_id, username=f"dr_o_{outsider_id.hex[:6]}",
                 email=f"dr_o_{outsider_id.hex[:6]}@t.test", full_name="Begona",
                 hashed_password="x", role=Role.BOLIM_BOSHLIGHI, department_id=other_id, score=0),
        ])
        await db.commit()

    yield {
        "root": root_id, "child": child_id, "other": other_id,
        "rahbar": rahbar_id, "boshliq": boshliq_id,
        "xodim": xodim_id, "outsider": outsider_id,
    }

    user_ids = [rahbar_id, boshliq_id, xodim_id, outsider_id]
    async with AsyncSessionLocal() as db:
        rows = await db.execute(select(DataReport.id).where(DataReport.owner_id.in_(user_ids)))
        for (rid,) in rows.all():
            await db.execute(delete(DataReportVersion).where(DataReportVersion.report_id == rid))
        await db.execute(delete(DataReport).where(DataReport.owner_id.in_(user_ids)))
        await db.execute(delete(User).where(User.id.in_(user_ids)))
        await db.execute(delete(Department).where(Department.id.in_([child_id, root_id, other_id])))
        await db.commit()


async def _client_for(user_id: uuid.UUID) -> AsyncClient:
    async with AsyncSessionLocal() as db:
        user = await db.get(User, user_id)
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _release() -> None:
    app.dependency_overrides.pop(get_current_user, None)


async def _upload(client: AsyncClient, title="Oylik hisobot", data: bytes | None = None) -> dict:
    r = await client.post(
        "/v1/data-reports",
        files={"file": ("hisobot.xlsx", data or _xlsx(SAMPLE_ROWS),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"title": title, "prompt": "reja va faktni taqqosla"},
    )
    assert r.status_code == 201, r.text
    return r.json()


# ── excel parser (pure unit) ────────────────────────────────────────────────


def test_parser_finds_header_below_title_banner():
    parsed = parse_excel(_xlsx(SAMPLE_ROWS, banner=True))
    assert [c["name"] for c in parsed["columns"]] == ["Oy", "Reja", "Fakt"]
    assert parsed["row_count"] == 3
    assert parsed["rows"][0] == {"Oy": "Yanvar", "Reja": 100, "Fakt": 90}


def test_parser_infers_column_types():
    parsed = parse_excel(_xlsx(SAMPLE_ROWS))
    types = {c["name"]: c["type"] for c in parsed["columns"]}
    assert types == {"Oy": "text", "Reja": "number", "Fakt": "number"}


def test_parser_rejects_sheet_without_data_rows():
    with pytest.raises(ExcelParseError):
        parse_excel(_xlsx([["Oy", "Reja", "Fakt"]]))


# ── real hokimiyat forms: the four shapes that used to break the parser ─────


def _break_autofilter(data: bytes) -> bytes:
    """`<autoFilter ref="125:65536">` — qator-only diapazon, aynan hokimlik
    faylida uchraydigan shakl. `openpyxl` uni `iter_rows()` ichida rad etadi."""
    src = zipfile.ZipFile(io.BytesIO(data))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as dst:
        for info in src.infolist():
            blob = src.read(info.filename)
            if info.filename == "xl/worksheets/sheet1.xml":
                blob = blob.replace(
                    b"</sheetData>", b'</sheetData><autoFilter ref="125:65536"/>'
                )
            dst.writestr(info, blob)
    return buf.getvalue()


def test_invalid_autofilter_range_does_not_kill_the_upload():
    """Bu fayl ilgari 500 berardi: xato `load_workbook` da emas, `iter_rows()`
    ichida chiqardi va hech qayerda ushlanmasdi."""
    parsed = parse_excel(_break_autofilter(_xlsx(SAMPLE_ROWS)))
    assert parsed["row_count"] == 3
    assert [c["name"] for c in parsed["columns"]] == ["Oy", "Reja", "Fakt"]


def test_two_row_merged_header_becomes_one_column_name():
    """Birlashtirilgan sarlavha: yuqorida «Sanoat», pastda «Reja»/«Fakt».
    Ilgari ustunlar «Ustun 3» bo'lib qolardi va LLM ularni tanimasdi."""
    parsed = parse_excel(_xlsx([
        ["Tuman", "Sanoat", None],
        [None, "Reja", "Fakt"],
        ["Chirchiq", 100, 90],
        ["Angren", 120, 130],
    ]))
    assert [c["name"] for c in parsed["columns"]] == [
        "Tuman", "Sanoat · Reja", "Sanoat · Fakt",
    ]
    assert parsed["rows"][0] == {"Tuman": "Chirchiq", "Sanoat · Reja": 100, "Sanoat · Fakt": 90}


def test_lone_date_banner_is_not_mistaken_for_the_header():
    """Formalarda jadval ustida yolg'iz sana turadi. U ISO matn bo'lib
    sarlavha deb tanlanardi — natijada jadvalda bitta qator qolardi."""
    parsed = parse_excel(_xlsx([
        [None, datetime(2026, 2, 20), None],
        SAMPLE_ROWS[0],
        *SAMPLE_ROWS[1:],
    ]))
    assert [c["name"] for c in parsed["columns"]] == ["Oy", "Reja", "Fakt"]
    assert parsed["row_count"] == 3


def test_blank_row_inside_the_table_does_not_end_it():
    """«Jami» qatoridan keyingi bo'sh qator jadvalni tugatmaydi — undan keyin
    tumanlar boshlanadi."""
    parsed = parse_excel(_xlsx([
        ["Tuman", "Reja"],
        ["Jami", 300],
        [],
        ["Chirchiq", 100],
        ["Angren", 200],
    ]))
    assert [r["Tuman"] for r in parsed["rows"]] == ["Jami", "Chirchiq", "Angren"]


def test_old_xls_file_gets_a_readable_message():
    with pytest.raises(ExcelParseError, match="xlsx"):
        parse_excel(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)


# ── chart derivation (pure unit) ────────────────────────────────────────────


def test_series_are_aggregated_from_rows_not_from_ai():
    parsed = parse_excel(_xlsx([
        ["Bo'lim", "Soni"],
        ["IT", 5],
        ["IT", 7],
        ["HR", 2],
    ]))
    chart = analysis_mod._build_series(
        {"type": "bar", "title": "t", "x_column": "Bo'lim",
         "y_columns": ["Soni"], "aggregate": "sum"},
        parsed["rows"],
    )
    assert chart["data"] == [{"x": "IT", "Soni": 12}, {"x": "HR", "Soni": 2}]


def test_hallucinated_columns_are_dropped():
    parsed = parse_excel(_xlsx(SAMPLE_ROWS))
    specs, rejects = analysis_mod._validate_specs(
        [
            {"type": "bar", "title": "yaxshi", "x_column": "Oy",
             "y_columns": ["Reja"], "aggregate": "sum"},
            {"type": "bar", "title": "yolg'on", "x_column": "Butunlay boshqa",
             "y_columns": ["Reja"], "aggregate": "sum"},
        ],
        parsed,
    )
    assert [s["title"] for s in specs] == ["yaxshi"]
    assert rejects  # the reason is reported, not swallowed


# ── the two real-world causes of "AI mos grafik taklif qilmadi" ─────────────


def test_numbers_stored_as_text_still_count_as_numeric():
    """"1 200" / "12,5" / "85%" are numbers in every hokimiyat sheet."""
    parsed = parse_excel(_xlsx([
        ["Tuman", "Reja", "Bajarildi"],
        ["Yunusobod", "1 200", "85%"],
        ["Chilonzor", "2 400", "92%"],
        ["Mirzo Ulug'bek", "1 800", "-"],
    ]))
    types = {c["name"]: c["type"] for c in parsed["columns"]}
    assert types["Reja"] == "number"
    assert types["Bajarildi"] == "number"  # "-" is tolerated by the ratio rule

    chart = analysis_mod._build_series(
        {"type": "bar", "title": "t", "x_column": "Tuman",
         "y_columns": ["Reja"], "aggregate": "sum"},
        parsed["rows"],
    )
    assert chart["data"][0] == {"x": "Yunusobod", "Reja": 1200.0}


def test_headers_with_newlines_are_normalized_and_matched_fuzzily():
    parsed = parse_excel(_xlsx([
        ["Oy", "Reja\n(mln so'm)", "Fakt  (mln so'm)"],
        ["Yanvar", 100, 90],
    ]))
    names = [c["name"] for c in parsed["columns"]]
    assert names == ["Oy", "Reja (mln so'm)", "Fakt (mln so'm)"]

    # The model answers with the label it saw, minus the unit — still resolves.
    specs, _ = analysis_mod._validate_specs(
        [{"type": "bar", "title": "t", "x_column": "Oy",
          "y_columns": ["Reja"], "aggregate": "sum"}],
        parsed,
    )
    assert specs[0]["y_columns"] == ["Reja (mln so'm)"]


async def test_retries_once_with_rejection_feedback(monkeypatch):
    """First answer uses wrong columns; the retry is told exactly why."""
    calls: list[str | None] = []

    async def fake(title, prompt, parsed, feedback=None):
        calls.append(feedback)
        if feedback is None:
            return {"summary": "s", "insights": [], "charts": [
                {"type": "bar", "title": "x", "x_column": "Butunlay boshqa",
                 "y_columns": ["Yo'q"], "aggregate": "sum"},
            ]}
        return {"summary": "s", "insights": ["ok"], "charts": [
            {"type": "bar", "title": "to'g'ri", "x_column": "Oy",
             "y_columns": ["Reja"], "aggregate": "sum"},
        ]}

    monkeypatch.setattr(analysis_mod, "_ask_llm", fake)
    result = await analysis_mod.analyse("t", None, parse_excel(_xlsx(SAMPLE_ROWS)))

    assert len(calls) == 2
    assert calls[1] and "topilmadi" in calls[1]
    assert result["ai_error"] is None            # the retry succeeded
    assert result["charts"][0]["title"] == "to'g'ri"


def test_fallback_offers_more_than_one_view():
    parsed = parse_excel(_xlsx([
        ["Tuman", "Soha", "Reja"],
        ["Yunusobod", "Ta'lim", 100],
        ["Chilonzor", "Sog'liq", 200],
    ]))
    charts = analysis_mod._fallback_charts(parsed)
    assert len(charts) == 2
    assert {c["type"] for c in charts} == {"bar", "pie"}


def test_fallback_counts_rows_when_no_numeric_column_exists():
    parsed = parse_excel(_xlsx([
        ["Tuman", "Holat"],
        ["Yunusobod", "Bajarildi"],
        ["Chilonzor", "Jarayonda"],
    ]))
    charts = analysis_mod._fallback_charts(parsed)
    assert charts and charts[0]["aggregate"] == "count"


async def test_fallback_chart_when_ai_unavailable(monkeypatch):
    monkeypatch.setattr(
        analysis_mod, "_ask_llm", AsyncMock(side_effect=RuntimeError("no key"))
    )
    parsed = parse_excel(_xlsx(SAMPLE_ROWS))
    result = await analysis_mod.analyse("t", None, parsed)
    assert result["ai_error"] is not None
    assert result["charts"]  # heuristic charts still produced
    assert result["charts"][0]["series"] == ["Reja", "Fakt"]


# ── endpoints ───────────────────────────────────────────────────────────────


async def test_upload_creates_report_with_charts(org):
    client = await _client_for(org["xodim"])
    try:
        body = await _upload(client)
    finally:
        await client.aclose()
        _release()

    assert body["version_count"] == 1
    assert body["can_edit"] is True
    latest = body["latest"]
    assert latest["row_count"] == 3
    assert latest["insights"] == ["Fevralda fakt rejadan oshdi"]
    chart = latest["charts"][0]
    assert chart["series"] == ["Reja", "Fakt"]
    assert chart["data"][0] == {"x": "Yanvar", "Reja": 100, "Fakt": 90}


async def test_new_version_bumps_number_and_rebuilds_charts(org):
    client = await _client_for(org["xodim"])
    try:
        created = await _upload(client)
        r = await client.post(
            f"/v1/data-reports/{created['id']}/versions",
            files={"file": ("yangi.xlsx", _xlsx([
                ["Oy", "Reja", "Fakt"],
                ["Aprel", 200, 210],
            ]), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r.status_code == 201, r.text
        body = r.json()
    finally:
        await client.aclose()
        _release()

    assert body["version_count"] == 2
    assert body["latest"]["version_no"] == 2
    # Charts follow the NEW sheet, not the old one.
    assert body["latest"]["charts"][0]["data"] == [{"x": "Aprel", "Reja": 200, "Fakt": 210}]


async def test_leaders_above_see_it_outsiders_do_not(org):
    client = await _client_for(org["xodim"])
    try:
        created = await _upload(client, title="Xodim hisoboti")
    finally:
        await client.aclose()
        _release()
    report_id = created["id"]

    # Own department head — sees it, but may not edit.
    client = await _client_for(org["boshliq"])
    try:
        r = await client.get(f"/v1/data-reports/{report_id}")
        assert r.status_code == 200
        assert r.json()["can_edit"] is False
        listed = await client.get("/v1/data-reports")
        assert report_id in {x["id"] for x in listed.json()}
    finally:
        await client.aclose()
        _release()

    # Leader one level up the tree — sees it.
    client = await _client_for(org["rahbar"])
    try:
        r = await client.get(f"/v1/data-reports/{report_id}")
        assert r.status_code == 200
    finally:
        await client.aclose()
        _release()

    # Leader in an unrelated department — blocked, and it is absent from the list.
    client = await _client_for(org["outsider"])
    try:
        r = await client.get(f"/v1/data-reports/{report_id}")
        assert r.status_code == 403, r.text
        listed = await client.get("/v1/data-reports")
        assert report_id not in {x["id"] for x in listed.json()}
    finally:
        await client.aclose()
        _release()


async def test_non_owner_cannot_add_version_or_delete(org):
    client = await _client_for(org["xodim"])
    try:
        created = await _upload(client)
    finally:
        await client.aclose()
        _release()

    client = await _client_for(org["boshliq"])
    try:
        r = await client.post(
            f"/v1/data-reports/{created['id']}/versions",
            files={"file": ("x.xlsx", _xlsx(SAMPLE_ROWS),
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r.status_code == 403, r.text
        r = await client.delete(f"/v1/data-reports/{created['id']}")
        assert r.status_code == 403, r.text
    finally:
        await client.aclose()
        _release()


async def test_bad_excel_is_rejected_with_uzbek_message(org):
    client = await _client_for(org["xodim"])
    try:
        r = await client.post(
            "/v1/data-reports",
            files={"file": ("buzuq.xlsx", b"not an excel file",
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"title": "Buzuq"},
        )
        assert r.status_code == 400, r.text
        assert "Excel" in r.json()["detail"]
    finally:
        await client.aclose()
        _release()
