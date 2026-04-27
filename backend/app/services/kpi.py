# DDD migration shim — canonical home is app.domains.reports.kpi.
from app.domains.reports.kpi import (  # noqa: F401
    KPIReport,
    KPIRow,
    build_kpi_report,
    report_to_xlsx_bytes,
)

__all__ = ["KPIReport", "KPIRow", "build_kpi_report", "report_to_xlsx_bytes"]
