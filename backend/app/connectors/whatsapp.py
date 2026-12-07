"""Переходы в WhatsApp через собственную редирект-ссылку.

Ссылка для кнопки в ManyChat:
  {PUBLIC_BASE_URL}/go/wa?u={{user_id}}&post=<id поста>&kw=<КОДОВОЕ_СЛОВО>

Что происходит при клике:
  1) находим человека по u (ManyChat subscriber id, Instagram id или @username);
  2) создаём короткую метку (ref), записываем событие «whatsapp»;
  3) перенаправляем на https://wa.me/<WA_PHONE>?text=<текст с меткой>.
Метка попадает в первое сообщение клиента — по ней (или по телефону) потом привязывается покупка.
"""
from urllib.parse import quote

from sqlalchemy.orm import Session

from ..config import get_settings
from ..identity import resolve_person
from ..ingest import new_ref_code, record_event

BOT_UA = ("facebookexternalhit", "whatsapp", "telegrambot", "twitterbot", "slackbot", "bot/", "crawler", "preview")


def is_bot(user_agent: str | None) -> bool:
    ua = (user_agent or "").lower()
    return any(b in ua for b in BOT_UA)


def build_wa_url(ref: str | None) -> str:
    s = get_settings()
    text = s.wa_text_template.format(ref=ref or "")
    return f"https://wa.me/{s.wa_phone}?text={quote(text)}" if s.wa_phone else f"https://wa.me/?text={quote(text)}"


def handle_click(db: Session, u: str | None, post: str | None, kw: str | None, user_agent: str | None = None) -> str:
    """Возвращает URL для редиректа. Ботов-превьюшников не логируем."""
    if is_bot(user_agent):
        return build_wa_url(None)
    person = None
    if u:
        u = u.strip()
        if u.startswith("@"):
            person = resolve_person(db, ig_username=u)
        else:
            # Сначала как ManyChat id, затем как Instagram id; если никого нет — новый человек с ManyChat id
            person = (resolve_person(db, manychat_id=u, create=False)
                      or resolve_person(db, ig_user_id=u, create=False)
                      or resolve_person(db, manychat_id=u))
    ref = new_ref_code(db, person, post, kw)
    record_event(db, stage="whatsapp", source="redirect", post_id=post or None, keyword=kw or None,
                 ref=ref, meta={"ua": (user_agent or "")[:200]})  # человек определяется по метке
    db.commit()
    return build_wa_url(ref)
