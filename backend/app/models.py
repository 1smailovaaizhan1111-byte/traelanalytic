"""Схема базы.

events      — главная таблица событий воронки (user_id, этап, пост, кодовое слово, время, сумма).
people      — «склеенный» пользователь: Instagram id / username / ManyChat id / телефон.
ref_codes   — метки из ссылки /go/wa, по ним покупку можно привязать к человеку без телефона.
posts       — публикации.
post_daily  — агрегаты Instagram по дням: просмотры и новые подписчики (это не события конкретных людей).
"""
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

STAGES = ["comment", "code_activated", "button_click", "whatsapp", "purchase"]
STAGE_TITLES = {
    "view": "Просмотры",
    "follow": "Подписки",
    "comment": "Комментарий с кодовым словом",
    "code_activated": "Активировали код в Direct",
    "button_click": "Нажали кнопку",
    "whatsapp": "Перешли в WhatsApp",
    "purchase": "Купили",
}


class Person(Base):
    __tablename__ = "people"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ig_user_id: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    ig_username: Mapped[str | None] = mapped_column(String(128), index=True)
    manychat_id: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class Post(Base):
    __tablename__ = "posts"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # Instagram media id или свой код
    title: Mapped[str] = mapped_column(String(255), default="")
    permalink: Mapped[str | None] = mapped_column(String(512))
    published_at: Mapped[datetime | None] = mapped_column(DateTime)


class PostDaily(Base):
    __tablename__ = "post_daily"
    __table_args__ = (UniqueConstraint("post_id", "day"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    post_id: Mapped[str] = mapped_column(String(64), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    views: Mapped[int] = mapped_column(Integer, default=0)
    new_followers: Mapped[int] = mapped_column(Integer, default=0)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_event_source_ext"),
        Index("ix_events_stage_ts", "stage", "ts"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("people.id"), index=True)
    stage: Mapped[str] = mapped_column(String(32))
    post_id: Mapped[str | None] = mapped_column(String(64), index=True)
    keyword: Mapped[str | None] = mapped_column(String(64), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    amount: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(32), default="manual")  # instagram / manychat / redirect / csv / amocrm ...
    external_id: Mapped[str | None] = mapped_column(String(128))       # для защиты от дублей
    meta: Mapped[dict | None] = mapped_column(JSON)


class RefCode(Base):
    __tablename__ = "ref_codes"
    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("people.id"))
    post_id: Mapped[str | None] = mapped_column(String(64))
    keyword: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
