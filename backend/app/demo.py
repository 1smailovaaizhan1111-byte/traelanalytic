"""Генератор тестовых данных: дашборд работает без ключей API.

Данные проходят через те же функции записи (ingest), что и настоящие коннекторы,
поэтому демо заодно проверяет склейку пользователей по Instagram id, метке и телефону.

Запуск:  python -m app.demo --reset [--days 30] [--seed 42]
"""
import argparse
import random
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import SessionLocal, init_db
from .ingest import new_ref_code, record_event, upsert_post, upsert_post_daily
from .identity import resolve_person
from .models import Event, Person, Post, PostDaily, RefCode

DEMO_POSTS = [
    # id, название, кодовые слова, сдвиг публикации (дней от начала), базовые просмотры, «качество» воронки
    ("demo_reels_skin", "Reels: 5 ошибок в уходе за кожей", ["УХОД"], 0, 2600, 1.15),
    ("demo_carousel_guide", "Карусель: гид по сывороткам", ["ГИД"], 3, 1500, 1.0),
    ("demo_reels_unbox", "Reels: распаковка набора", ["ХОЧУ", "НАБОР"], 8, 3400, 0.85),
    ("demo_post_sale", "Пост: скидка 20% до пятницы", ["СКИДКА"], 13, 1100, 1.35),
    ("demo_reels_review", "Reels: отзыв клиентки", ["ОТЗЫВ"], 18, 2100, 0.95),
    ("demo_reels_lifehack", "Reels: лайфхак с патчами", ["ПАТЧИ"], 23, 2800, 0.75),
]
PRICES = [9900, 12900, 14900, 19900, 24900, 34900, 49900]


def reset(db: Session) -> None:
    for m in (Event, RefCode, PostDaily, Post, Person):
        db.execute(delete(m))
    db.commit()


def _local_dt(d: date, rnd: random.Random) -> datetime:
    tz = ZoneInfo(get_settings().timezone)
    hour = rnd.choices(range(24), weights=[1, 1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 6, 6, 6, 6, 6, 7, 8, 9, 10, 10, 8, 5, 3])[0]
    local = datetime.combine(d, time(hour, rnd.randint(0, 59), rnd.randint(0, 59)), tz)
    return local.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def generate(db: Session, days: int = 30, seed: int = 42) -> dict:
    rnd = random.Random(seed)
    today = datetime.now(ZoneInfo(get_settings().timezone)).date()
    start = today - timedelta(days=days - 1)
    uid = 10_000_000
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    n_people = 0

    for pid, title, kws, offset, base_views, quality in DEMO_POSTS:
        pub = start + timedelta(days=min(offset * days // 30, days - 1))
        upsert_post(db, pid, title=title, permalink=f"https://www.instagram.com/p/{pid}/",
                    published_at=datetime.combine(pub, time(12)))
        d = pub
        while d <= today:
            age = (d - pub).days
            decay = 0.72 ** age if age < 10 else 0.03
            weekday = 1.15 if d.weekday() in (5, 6) else 1.0
            views = int(base_views * (decay + 0.04) * weekday * rnd.uniform(0.8, 1.2))
            followers = int(views * rnd.uniform(0.022, 0.038))
            upsert_post_daily(db, pid, d, views=views, new_followers=followers)

            # в сценарии «подпишись и напиши слово» комментаторы — часть новых подписчиков
            n_comments = int(followers * rnd.uniform(0.45, 0.75))
            for _ in range(n_comments):
                uid += 1
                n_people += 1
                ig_id, username = str(uid), f"demo_user_{uid}"
                kw = rnd.choice(kws)
                ts = _local_dt(d, rnd)
                if ts > now:
                    continue  # не создаём события «из будущего» за сегодняшний день
                record_event(db, stage="comment", source="demo", ts=ts, post_id=pid, keyword=kw,
                             ig_user_id=ig_id, ig_username=username, external_id=f"c{uid}")
                if rnd.random() > min(0.95, 0.78 * quality):
                    continue
                ts += timedelta(minutes=rnd.randint(1, 30))
                phone = f"770{rnd.randint(10_000_000, 99_999_999)}" if rnd.random() < 0.5 else None
                record_event(db, stage="code_activated", source="demo", ts=ts, post_id=pid, keyword=kw,
                             ig_user_id=ig_id, manychat_id=f"mc{uid}", phone=phone)
                if rnd.random() > min(0.95, 0.55 * quality):
                    continue
                ts += timedelta(minutes=rnd.randint(0, 20))
                record_event(db, stage="button_click", source="demo", ts=ts, post_id=pid, keyword=kw, manychat_id=f"mc{uid}")
                if rnd.random() > min(0.95, 0.72 * quality):
                    continue
                ts += timedelta(seconds=rnd.randint(2, 90))
                person = resolve_person(db, manychat_id=f"mc{uid}")
                ref = new_ref_code(db, person, pid, kw)
                record_event(db, stage="whatsapp", source="demo", ts=ts, post_id=pid, keyword=kw,
                             manychat_id=f"mc{uid}", ref=ref)
                if rnd.random() > min(0.9, 0.3 * quality):
                    continue
                ts += timedelta(hours=rnd.uniform(0.3, 60))
                if ts > now:
                    continue
                amount = rnd.choice(PRICES)
                # как будто покупка пришла из CSV/CRM: только телефон или метка из сообщения
                if phone:
                    record_event(db, stage="purchase", source="demo", ts=ts, amount=amount, phone=phone,
                                 external_id=f"o{uid}")
                else:
                    record_event(db, stage="purchase", source="demo", ts=ts, amount=amount, ref=ref,
                                 external_id=f"o{uid}")
                if rnd.random() < 0.08:  # повторная покупка
                    record_event(db, stage="purchase", source="demo", ts=ts + timedelta(days=2),
                                 amount=rnd.choice(PRICES), ref=ref, external_id=f"o{uid}b")
            d += timedelta(days=1)
        db.commit()
    return {"people": n_people, "events": db.scalar(select(func.count()).select_from(Event)), "days": days}


def ensure_demo_data() -> None:
    """При DEMO_MODE=true и пустой базе — заполнить тестовыми данными."""
    s = get_settings()
    if not s.demo_mode:
        return
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(Event)):
            return
        generate(db, days=s.demo_days)


def main() -> None:
    ap = argparse.ArgumentParser(description="Генерация демо-данных")
    ap.add_argument("--reset", action="store_true", help="очистить базу перед генерацией")
    ap.add_argument("--days", type=int, default=get_settings().demo_days)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--clear", action="store_true", help="только очистить базу, ничего не генерировать")
    a = ap.parse_args()
    init_db()
    with SessionLocal() as db:
        if a.reset or a.clear:
            reset(db)
        if a.clear:
            print("База очищена")
            return
        print(generate(db, days=a.days, seed=a.seed))


if __name__ == "__main__":
    main()
