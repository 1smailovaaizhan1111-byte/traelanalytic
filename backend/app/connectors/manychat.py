"""Коннектор ManyChat: кто активировал код в Direct и кто нажал кнопку.

Основной способ — вебхук. В сценарии ManyChat добавьте действие «External Request»
(Actions → External Request, тариф Pro) на шагах «код активирован» и «нажата кнопка»:

  POST {PUBLIC_BASE_URL}/webhooks/manychat
  Заголовок: X-Webhook-Secret: <MANYCHAT_WEBHOOK_SECRET>
  Тело (JSON):
  {
    "event": "code_activated",          // или "button_click"
    "subscriber_id": "{{user_id}}",
    "ig_id": "{{ig_id}}",              // Instagram ID подписчика, если доступен в вашем аккаунте
    "ig_username": "{{ig_username}}",
    "phone": "{{phone}}",
    "keyword": "УХОД",                  // кодовое слово этого сценария
    "post_id": "<id публикации>"        // необязательно
  }

Дополнительно через API (https://api.manychat.com, Bearer-токен) можно дотянуть профиль
подписчика: username, телефон — это улучшает склейку.
"""
import logging
from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..ingest import record_event

log = logging.getLogger(__name__)
API = "https://api.manychat.com"
EVENTS = {"code_activated": "code_activated", "code": "code_activated", "button_click": "button_click", "button": "button_click"}


class ManyChatConnector:
    def __init__(self, settings: Settings | None = None, client: httpx.Client | None = None):
        self.s = settings or get_settings()
        self.client = client or httpx.Client(timeout=20)

    @property
    def configured(self) -> bool:
        return bool(self.s.manychat_api_token)

    def get_subscriber(self, subscriber_id: str) -> dict:
        r = self.client.get(f"{API}/fb/subscriber/getInfo", params={"subscriber_id": subscriber_id},
                            headers={"Authorization": f"Bearer {self.s.manychat_api_token}"})
        if r.status_code >= 400:
            raise RuntimeError(f"ManyChat API {r.status_code}: {r.text[:300]}")
        return r.json().get("data") or {}

    def handle_webhook(self, db: Session, p: dict) -> bool:
        stage = EVENTS.get(str(p.get("event", "")).lower())
        if not stage:
            raise ValueError("Поле event должно быть code_activated или button_click")
        sub_id = str(p.get("subscriber_id") or "") or None
        ig_id, ig_username, phone = p.get("ig_id"), p.get("ig_username"), p.get("phone")
        # Неподставленные переменные ManyChat приходят как пустые строки или как "{{...}}"
        clean = lambda v: None if not v or str(v).startswith("{{") else str(v)
        ig_id, ig_username, phone = clean(ig_id), clean(ig_username), clean(phone)
        if self.configured and sub_id and not (ig_username and phone):
            try:
                info = self.get_subscriber(sub_id)
                ig_username = ig_username or info.get("ig_username")
                ig_id = ig_id or clean(info.get("ig_id"))
                phone = phone or info.get("phone") or info.get("whatsapp_phone")
            except Exception as e:  # профиль — это бонус, событие пишем в любом случае
                log.warning("ManyChat getInfo: %s", e)
        ts = None
        if p.get("timestamp"):
            try:
                ts = datetime.fromisoformat(str(p["timestamp"]).replace("Z", "+00:00"))
            except ValueError:
                ts = None
        ev = record_event(
            db, stage=stage, source="manychat", ts=ts,
            post_id=clean(p.get("post_id")), keyword=clean(p.get("keyword")),
            manychat_id=sub_id, ig_user_id=ig_id, ig_username=ig_username, phone=phone,
            external_id=clean(p.get("event_id")),
        )
        db.commit()
        return ev is not None
