"""Склейка пользователя между этапами воронки.

Instagram и ManyChat → по Instagram user id / username (и ManyChat subscriber id).
WhatsApp и покупки → по номеру телефона или по метке (ref) из ссылки /go/wa.
Если по разным идентификаторам нашлись разные записи, они сливаются в одну.
"""
import re

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import Event, Person, RefCode


def normalize_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"\D", "", str(raw))
    if not digits:
        return None
    # Казахстан / Россия: 8XXXXXXXXXX → 7XXXXXXXXXX, 10 цифр → добавляем 7
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    elif len(digits) == 10:
        digits = "7" + digits
    return digits


def normalize_username(raw: str | None) -> str | None:
    if not raw:
        return None
    return str(raw).strip().lstrip("@").lower() or None


def _merge(db: Session, keep: Person, other: Person) -> None:
    for f in ("ig_user_id", "ig_username", "manychat_id", "phone"):
        if not getattr(keep, f) and getattr(other, f):
            val = getattr(other, f)
            setattr(other, f, None)
            db.flush()
            setattr(keep, f, val)
    db.execute(update(Event).where(Event.user_id == other.id).values(user_id=keep.id))
    db.execute(update(RefCode).where(RefCode.user_id == other.id).values(user_id=keep.id))
    db.delete(other)
    db.flush()


def resolve_person(
    db: Session,
    *,
    ig_user_id: str | None = None,
    ig_username: str | None = None,
    manychat_id: str | None = None,
    phone: str | None = None,
    ref: str | None = None,
    create: bool = True,
) -> Person | None:
    ig_user_id = str(ig_user_id) if ig_user_id else None
    manychat_id = str(manychat_id) if manychat_id else None
    ig_username = normalize_username(ig_username)
    phone = normalize_phone(phone)

    found: list[Person] = []

    def add(p: Person | None):
        if p and p not in found:
            found.append(p)

    if ig_user_id:
        add(db.scalar(select(Person).where(Person.ig_user_id == ig_user_id)))
    if manychat_id:
        add(db.scalar(select(Person).where(Person.manychat_id == manychat_id)))
    if ig_username:
        add(db.scalar(select(Person).where(Person.ig_username == ig_username)))
    if phone:
        add(db.scalar(select(Person).where(Person.phone == phone)))
    if ref:
        rc = db.get(RefCode, ref.strip().upper())
        if rc and rc.user_id:
            add(db.get(Person, rc.user_id))

    if not found:
        if not create:
            return None
        person = Person()
        db.add(person)
    else:
        person = found[0]
        for other in found[1:]:
            _merge(db, person, other)

    if ig_user_id and not person.ig_user_id:
        person.ig_user_id = ig_user_id
    if manychat_id and not person.manychat_id:
        person.manychat_id = manychat_id
    if ig_username:
        person.ig_username = ig_username
    if phone and not person.phone:
        person.phone = phone
    db.flush()
    return person
