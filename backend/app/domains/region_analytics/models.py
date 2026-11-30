# -*- coding: utf-8 -*-
"""region_analytics ORM modellari — Toshkent viloyati hududiy analitika.

region_analyzer ning SQLite sxemasi (territories / indicators / ind_values /
anomaly_log) yadro Postgres bazasiga `region_*` prefiksi bilan ko'chirildi.
Integer kalitlar asl SQLite id larini saqlaydi (frontend GEO mapping va
seed muvofiqligi uchun).
"""
from __future__ import annotations

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.session import Base


class RegionTerritory(Base):
    __tablename__ = "region_territories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    code: Mapped[int | None] = mapped_column(Integer, unique=True)
    name_cyr: Mapped[str] = mapped_column(String(255), nullable=False)
    name_lat: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    source_file: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("kind IN ('city','district')", name="ck_region_territory_kind"),
    )


class RegionIndicator(Base):
    __tablename__ = "region_indicators"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name_cyr: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    name_lat: Mapped[str] = mapped_column(String(512), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(64))
    block_num: Mapped[int | None] = mapped_column(Integer)
    block_name: Mapped[str | None] = mapped_column(String(255))
    section_code: Mapped[str | None] = mapped_column(String(64))
    section_name: Mapped[str | None] = mapped_column(String(255))
    sort_order: Mapped[int | None] = mapped_column(Integer)
    parent_hint: Mapped[str | None] = mapped_column(Text)


class RegionIndValue(Base):
    __tablename__ = "region_ind_values"
    __table_args__ = (
        Index("ix_region_ind_values_indicator_year", "indicator_id", "year"),
    )

    territory_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("region_territories.id"), primary_key=True
    )
    indicator_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("region_indicators.id"), primary_key=True
    )
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    value: Mapped[float | None] = mapped_column(Float)      # garmonizatsiya qilingan qiymat
    value_src: Mapped[float | None] = mapped_column(Float)  # fayldan o'qilgan asl son
    scale: Mapped[float | None] = mapped_column(Float, default=1.0)
    raw: Mapped[str | None] = mapped_column(Text)


class RegionGrpFact(Base):
    """Ялпи ҳудудий маҳсулот (ЯҲМ) факт-блоклари — Toshkent_region.pdf асосида.

    Har bir `section` (headline / composition / contribution / investment / cpi /
    employment / agri_efficiency / efficiency_scores / shadow / growth_targets)
    bitta JSONB payload sifatida saqlanadi. Faqat Toshkent viloyati; milliy
    14-hudud reytinglari va Buxoro pilot keyslari kiritilmagan.
    """

    __tablename__ = "region_grp_facts"

    section: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    source: Mapped[str | None] = mapped_column(Text)


class RegionAnomalyLog(Base):
    __tablename__ = "region_anomaly_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    territory_id: Mapped[int] = mapped_column(Integer, nullable=False)
    indicator_id: Mapped[int] = mapped_column(Integer, nullable=False)
    year: Mapped[int | None] = mapped_column(Integer)       # NULL = butun seriya
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # series_fix|point_fix|suspect
    factor: Mapped[float | None] = mapped_column(Float)
    before_value: Mapped[float | None] = mapped_column(Float)
    after_value: Mapped[float | None] = mapped_column(Float)
    reason: Mapped[str | None] = mapped_column(Text)
