"""Единая точка записи событий. Все коннекторы и демо-генератор пишут только через неё."""
import secrets
from datetime import date, datetime, timezone

from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .identity import resolve_person
from .models import STAGES, Event, Person, Post, PostDaily, RefCode

_REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _naive_utc(ts: datetime | None) -> datetime:
    if ts is None:
        return datetime.now(timezone.utc).replace(tzinfo=None)
    if ts.tzinfo is not None:
        ts = ts.astimezone(timezone.utc).replace(tzinfo=None)
    return ts


def upsert_post(db: Session, post_id: str, title: str | None = None, permalink: str | None = None,
                published_at: datetime | None = None) -> Post:
    post = db.get(Post, post_id)
    if not post:
        post = Post(id=post_id, title=title or post_id)
        db.add(post)
    if title:
        post.title = title
    if permalink:
        post.permalink = permalink
    if published_at:
        post.published_at = _naive_utc(published_at)
    db.flush()
    return post


def upsert_post_daily(db: Session, post_id: str, day: date, views: int | None = None,
                      new_followers: int | None = None) -> None:
    row = db.scalar(select(PostDaily).where(PostDaily.post_id == post_id, PostDaily.day == day))
    if not row:
        row = PostDaily(post_id=post_id, day=day, views=0, new_followers=0)
        db.add(row)
    if views is not None:
        row.views = int(views)
    if new_followers is not None:
        row.new_followers = int(new_followers)
    db.flush()


def last_touch(db: Session, person: Person, before: datetime | None = None) -> tuple[str | None, str | None]:
    """Пост и кодовое слово из последнего события человека — для атрибуции покупок."""
    q = select(Event.post_id, Event.keyword).where(Event.user_id == person.id, Event.post_id.is_not(None))
    if before:
        q = q.where(Event.ts <= before)
    row = db.execute(q.order_by(desc(Event.ts)).limit(1)).first()
    return (row[0], row[1]) if row else (None, None)


def record_event(
    db: Session,
    *,
    stage: str,
    source: str,
    ts: datetime | None = None,
    post_id: str | None = None,
    keyword: str | None = None,
    amount: float | None = None,
    external_id: str | None = None,
    meta: dict | None = None,
    ig_user_id: str | None = None,
    ig_username: str | None = None,
    manychat_id: str | None = None,
    phone: str | None = None,
    ref: str | None = None,
) -> Event | None:
    """Записывает событие. Возвращает None, если такое событие уже было (дубль по source+external_id)."""
    if stage not in STAGES:
        raise ValueError(f"Неизвестный этап: {stage}")
    if external_id:
        dup = db.scalar(select(Event).where(Event.source == source, Event.external_id == str(external_id)))
        if dup:
            return None
    ts = _naive_utc(ts)
    person = resolve_person(db, ig_user_id=ig_user_id, ig_username=ig_username, manychat_id=manychat_id,
                            phone=phone, ref=ref)
    if ref and not (post_id and keyword):
        rc = db.get(RefCode, ref.strip().upper())
        if rc:
            post_id = post_id or rc.post_id
            keyword = keyword or rc.keyword
    if not post_id and person:
        lp, lk = last_touch(db, person, ts)
        post_id, keyword = post_id or lp, keyword or lk
    if post_id:
        upsert_post(db, post_id)
    ev = Event(user_id=person.id if person else None, stage=stage, post_id=post_id,
               keyword=(keyword or None) and keyword.upper(), ts=ts, amount=amount, source=source,
               external_id=str(external_id) if external_id else None, meta=meta)
    db.add(ev)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return None
    return ev


def new_ref_code(db: Session, person: Person | None, post_id: str | None, keyword: str | None) -> str:
    while True:
        code = "".join(secrets.choice(_REF_ALPHABET) for _ in range(6))
        if not db.get(RefCode, code):
            break
    db.add(RefCode(code=code, user_id=person.id if person else None, post_id=post_id,
                   keyword=keyword.upper() if keyword else None))
    db.flush()
    return code
