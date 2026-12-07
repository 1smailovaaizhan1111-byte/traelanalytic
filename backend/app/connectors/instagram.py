"""Коннектор Instagram Graph API (бизнес-/авторский аккаунт).

Что забираем:
  • список публикаций аккаунта;
  • по каждой публикации — просмотры (views) и подписки (follows) из Media Insights;
  • комментарии; если в тексте есть кодовое слово — событие «comment».
Плюс приём вебхуков Instagram (поле comments), чтобы комментарии приходили сразу, без опроса.

Документация: https://developers.facebook.com/docs/instagram-platform/
Нужные разрешения: instagram_basic (или instagram_business_basic), instagram_manage_comments,
instagram_manage_insights (или instagram_business_manage_insights), pages_read_engagement.
"""
import hashlib
import hmac
import logging
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..ingest import record_event, upsert_post, upsert_post_daily

log = logging.getLogger(__name__)


def _parse_ts(s: str | None) -> datetime | None:
    if not s:
        return None
    # Instagram отдаёт 2026-12-01T10:00:00+0000
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")


def find_keyword(text: str | None, post_id: str | None, keyword_map: dict[str, str | None]) -> str | None:
    """Ищет кодовое слово в тексте комментария (целым словом, без учёта регистра)."""
    if not text:
        return None
    words = set(re.findall(r"[\w#]+", text.upper()))
    for kw, kw_post in keyword_map.items():
        if kw in words and (kw_post is None or kw_post == post_id):
            return kw
    return None


class InstagramConnector:
    def __init__(self, settings: Settings | None = None, client: httpx.Client | None = None):
        self.s = settings or get_settings()
        self.base = f"{self.s.ig_graph_host.rstrip('/')}/{self.s.ig_api_version}"
        self.client = client or httpx.Client(timeout=30)

    @property
    def configured(self) -> bool:
        return bool(self.s.ig_access_token and self.s.ig_user_id)

    def _get(self, path_or_url: str, **params) -> dict:
        url = path_or_url if path_or_url.startswith("http") else f"{self.base}/{path_or_url.lstrip('/')}"
        if not path_or_url.startswith("http"):
            params["access_token"] = self.s.ig_access_token
        r = self.client.get(url, params=params)
        if r.status_code >= 400:
            raise RuntimeError(f"Instagram API {r.status_code}: {r.text[:500]}")
        return r.json()

    def _paged(self, path: str, **params):
        data = self._get(path, **params)
        while True:
            yield from data.get("data", [])
            nxt = data.get("paging", {}).get("next")
            if not nxt:
                break
            data = self._get(nxt)

    # --- публикации и метрики ---
    def list_media(self, limit: int = 50) -> list[dict]:
        fields = "id,caption,media_type,media_product_type,permalink,timestamp,comments_count"
        out = []
        for m in self._paged(f"{self.s.ig_user_id}/media", fields=fields, limit=min(limit, 50)):
            out.append(m)
            if len(out) >= limit:
                break
        return out

    def media_insights(self, media_id: str) -> dict[str, int]:
        """Накопленные (lifetime) метрики публикации. Метрика follows есть не у всех типов публикаций."""
        result: dict[str, int] = {}
        for metric in ("views", "follows"):
            try:
                data = self._get(f"{media_id}/insights", metric=metric)
                for item in data.get("data", []):
                    vals = item.get("values") or [{}]
                    result[item["name"]] = int(item.get("total_value", {}).get("value", vals[0].get("value", 0)) or 0)
            except RuntimeError as e:
                log.info("Метрика %s недоступна для %s: %s", metric, media_id, e)
        return result

    def media_comments(self, media_id: str) -> list[dict]:
        return list(self._paged(f"{media_id}/comments", fields="id,text,timestamp,username,from", limit=50))

    # --- синхронизация ---
    def sync(self, db: Session, media_limit: int = 30) -> dict:
        """Забирает публикации, метрики и комментарии. Метрики Instagram отдаёт накопительно, поэтому
        сохраняем «снимок» за сегодня как разницу с уже записанной суммой (прирост за день)."""
        from sqlalchemy import func, select

        from ..models import PostDaily

        if not self.configured:
            raise RuntimeError("Не заданы IG_ACCESS_TOKEN и IG_USER_ID в .env")
        kw_map = self.s.keyword_map
        today = datetime.now(ZoneInfo(self.s.timezone)).date()
        stats = {"media": 0, "comments": 0, "keyword_comments": 0}
        for m in self.list_media(media_limit):
            mid = m["id"]
            caption = (m.get("caption") or "").strip().split("\n")[0][:120]
            upsert_post(db, mid, title=caption or mid, permalink=m.get("permalink"), published_at=_parse_ts(m.get("timestamp")))
            ins = self.media_insights(mid)
            prev = db.execute(
                select(func.coalesce(func.sum(PostDaily.views), 0), func.coalesce(func.sum(PostDaily.new_followers), 0))
                .where(PostDaily.post_id == mid, PostDaily.day < today)
            ).one()
            upsert_post_daily(db, mid, today,
                              views=max(0, ins.get("views", 0) - prev[0]),
                              new_followers=max(0, ins.get("follows", 0) - prev[1]))
            stats["media"] += 1
            for c in self.media_comments(mid):
                stats["comments"] += 1
                if self.handle_comment(db, mid, c, kw_map):
                    stats["keyword_comments"] += 1
            db.commit()
        return stats

    def handle_comment(self, db: Session, media_id: str, c: dict, kw_map: dict | None = None) -> bool:
        kw = find_keyword(c.get("text"), media_id, kw_map if kw_map is not None else self.s.keyword_map)
        if not kw:
            return False
        frm = c.get("from") or {}
        ev = record_event(
            db, stage="comment", source="instagram", external_id=c["id"],
            ts=_parse_ts(c.get("timestamp")) or datetime.now(timezone.utc),
            post_id=media_id, keyword=kw,
            ig_user_id=frm.get("id"), ig_username=frm.get("username") or c.get("username"),
            meta={"text": (c.get("text") or "")[:500]},
        )
        return ev is not None


# --- вебхуки Instagram ---
def verify_signature(body: bytes, header: str | None, app_secret: str) -> bool:
    if not app_secret:
        return True  # подпись не проверяется, пока не задан IG_APP_SECRET
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.split("=", 1)[1])


def handle_webhook(db: Session, payload: dict) -> int:
    """Разбирает уведомление с полем comments. Формат:
    {"object":"instagram","entry":[{"id":..,"changes":[{"field":"comments","value":{
        "id":"<comment_id>","text":"...","from":{"id":"..","username":".."},"media":{"id":"<media_id>"}}}]}]}
    """
    conn = InstagramConnector()
    n = 0
    for entry in payload.get("entry", []):
        for ch in entry.get("changes", []):
            if ch.get("field") not in ("comments", "live_comments"):
                continue
            v = ch.get("value") or {}
            media_id = (v.get("media") or {}).get("id")
            if media_id and conn.handle_comment(db, media_id, {**v, "timestamp": None}):
                n += 1
    db.commit()
    return n
