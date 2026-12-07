"""Расчёт метрик дашборда: KPI, воронка, динамика по дням, таблица по постам и кодовым словам."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import STAGE_TITLES, Event, Post, PostDaily

FUNNEL = ["view", "follow", "comment", "code_activated", "button_click", "whatsapp", "purchase"]


@dataclass
class Filters:
    date_from: date | None = None
    date_to: date | None = None
    post_id: str | None = None
    keyword: str | None = None


def _tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def _utc_bounds(f: Filters) -> tuple[datetime | None, datetime | None]:
    tz, utc = _tz(), ZoneInfo("UTC")
    lo = hi = None
    if f.date_from:
        lo = datetime.combine(f.date_from, time.min, tz).astimezone(utc).replace(tzinfo=None)
    if f.date_to:
        hi = datetime.combine(f.date_to + timedelta(days=1), time.min, tz).astimezone(utc).replace(tzinfo=None)
    return lo, hi


def _local_day(ts: datetime) -> date:
    return ts.replace(tzinfo=ZoneInfo("UTC")).astimezone(_tz()).date()


def _pct(a: float, b: float, digits: int = 1) -> float:
    return round(a / b * 100, digits) if b else 0.0


def filter_options(db: Session) -> dict:
    posts = db.execute(select(Post.id, Post.title).order_by(Post.published_at.desc().nullslast(), Post.id)).all()
    kws = db.execute(select(Event.post_id, Event.keyword).where(Event.keyword.is_not(None)).distinct()).all()
    lo, hi = db.execute(select(func.min(Event.ts), func.max(Event.ts))).one()
    dlo, dhi = db.execute(select(func.min(PostDaily.day), func.max(PostDaily.day))).one()
    cand_lo = [d for d in (lo and _local_day(lo), dlo) if d]
    cand_hi = [d for d in (hi and _local_day(hi), dhi) if d]
    return {
        "posts": [{"id": p, "title": t or p} for p, t in posts],
        "keywords": sorted({k for _, k in kws}),
        "post_keywords": [{"post_id": p, "keyword": k} for p, k in kws],
        "min_date": min(cand_lo).isoformat() if cand_lo else None,
        "max_date": max(cand_hi).isoformat() if cand_hi else None,
    }


def dashboard(db: Session, f: Filters) -> dict:
    lo, hi = _utc_bounds(f)
    kw = f.keyword.upper() if f.keyword else None

    # --- события воронки ---
    q = select(Event.id, Event.user_id, Event.stage, Event.post_id, Event.keyword, Event.ts, Event.amount)
    if lo:
        q = q.where(Event.ts >= lo)
    if hi:
        q = q.where(Event.ts < hi)
    if f.post_id:
        q = q.where(Event.post_id == f.post_id)
    if kw:
        q = q.where(Event.keyword == kw)
    events = db.execute(q).all()

    # --- агрегаты Instagram (просмотры, подписки) ---
    pq = select(PostDaily.post_id, PostDaily.day, PostDaily.views, PostDaily.new_followers)
    if f.date_from:
        pq = pq.where(PostDaily.day >= f.date_from)
    if f.date_to:
        pq = pq.where(PostDaily.day <= f.date_to)
    if f.post_id:
        pq = pq.where(PostDaily.post_id == f.post_id)
    if kw:
        kw_posts = select(Event.post_id).where(Event.keyword == kw).distinct()
        pq = pq.where(PostDaily.post_id.in_(kw_posts))
    post_daily = db.execute(pq).all()

    views = sum(r.views for r in post_daily)
    followers = sum(r.new_followers for r in post_daily)

    users_by_stage: dict[str, set] = defaultdict(set)
    purchases = 0
    revenue = 0.0
    for e in events:
        users_by_stage[e.stage].add(e.user_id if e.user_id is not None else f"e{e.id}")
        if e.stage == "purchase":
            purchases += 1
            revenue += e.amount or 0

    counts = {"view": views, "follow": followers, **{s: len(users_by_stage[s]) for s in FUNNEL[2:]}}

    funnel = []
    first = counts[FUNNEL[0]]
    prev = None
    for i, s in enumerate(FUNNEL):
        c = counts[s]
        funnel.append({
            "step": i + 1, "stage": s, "title": STAGE_TITLES[s], "count": c,
            "lost": (prev - c) if prev is not None else 0,
            "from_prev": _pct(c, prev) if prev is not None else 100.0,
            "from_first": _pct(c, first),
            "drop_pct": _pct(prev - c, prev) if prev else 0.0,
        })
        prev = c
    # Шаг с наибольшим отвалом ищем среди шагов после комментария: переход «просмотр → подписка»
    # всегда теряет >95% и выделять его бессмысленно, он вынесен в отдельный KPI.
    tail = [r for r in funnel if FUNNEL.index(r["stage"]) > FUNNEL.index("comment") and r["lost"] > 0]
    worst = max(tail, key=lambda r: r["drop_pct"], default=None)
    for r in funnel:
        r["is_worst"] = worst is not None and r["stage"] == worst["stage"]

    kpi = {
        "views": views,
        "new_followers": followers,
        "follow_rate": _pct(followers, views, 2),
        "purchases": purchases,
        "buyers": counts["purchase"],
        "revenue": round(revenue, 2),
        "avg_check": round(revenue / purchases) if purchases else 0,
        "comments": counts["comment"],
        "cr_comment_purchase": _pct(counts["purchase"], counts["comment"]),
    }

    # --- по дням ---
    days: dict[date, dict] = {}
    seen: set = set()

    def day_row(d: date) -> dict:
        return days.setdefault(d, {"date": d.isoformat(), "comments": 0, "whatsapp": 0, "purchases": 0,
                                   "revenue": 0.0, "views": 0})

    for e in events:
        d = _local_day(e.ts)
        if e.stage in ("comment", "whatsapp"):
            key = (e.stage, d, e.user_id if e.user_id is not None else f"e{e.id}")
            if key in seen:
                continue
            seen.add(key)
            day_row(d)["comments" if e.stage == "comment" else "whatsapp"] += 1
        elif e.stage == "purchase":
            r = day_row(d)
            r["purchases"] += 1
            r["revenue"] += e.amount or 0
    for r in post_daily:
        day_row(r.day)["views"] += r.views
    if f.date_from and f.date_to and (f.date_to - f.date_from).days <= 366:
        d = f.date_from
        while d <= f.date_to:
            day_row(d)
            d += timedelta(days=1)
    daily = [days[d] for d in sorted(days)]

    # --- по постам и кодовым словам ---
    titles = dict(db.execute(select(Post.id, Post.title)).all())
    views_by_post: dict[str, int] = defaultdict(int)
    for r in post_daily:
        views_by_post[r.post_id] += r.views
    groups: dict[tuple, dict] = {}
    for e in events:
        if not e.post_id:
            continue
        k = (e.post_id, e.keyword or "")
        g = groups.setdefault(k, {s: set() for s in FUNNEL[2:]} | {"purchases": 0, "revenue": 0.0})
        g[e.stage].add(e.user_id if e.user_id is not None else f"e{e.id}")
        if e.stage == "purchase":
            g["purchases"] += 1
            g["revenue"] += e.amount or 0
    table = []
    for (pid, k), g in groups.items():
        com = len(g["comment"])
        table.append({
            "post_id": pid, "post_title": titles.get(pid, pid), "keyword": k,
            "views": views_by_post.get(pid, 0),
            "comments": com,
            "code_activated": len(g["code_activated"]),
            "button_clicks": len(g["button_click"]),
            "whatsapp": len(g["whatsapp"]),
            "purchases": g["purchases"],
            "revenue": round(g["revenue"], 2),
            "cr": _pct(len(g["purchase"]), com),
        })
    table.sort(key=lambda r: r["revenue"], reverse=True)

    return {
        "filters": {"date_from": f.date_from and f.date_from.isoformat(), "date_to": f.date_to and f.date_to.isoformat(),
                    "post_id": f.post_id, "keyword": kw},
        "kpi": kpi,
        "funnel": funnel,
        "daily": daily,
        "table": table,
    }
