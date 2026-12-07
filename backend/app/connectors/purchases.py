"""Покупки: импорт из CSV / Google Таблицы и заготовка под вебхуки CRM (amoCRM, Bitrix24).

Формат CSV (первая строка — заголовки, разделитель «,» или «;»):
  order_id, date, amount, phone, ref, ig_username, post_id, keyword
Обязательны: date, amount и хотя бы одно из phone / ref / ig_username.
Можно писать заголовки и по-русски: заказ, дата, сумма, телефон, метка, инстаграм, пост, кодовое слово.

Пост и кодовое слово, если не указаны, берутся из последнего события этого человека (last touch).
"""
import csv
import io
import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..ingest import record_event

log = logging.getLogger(__name__)

ALIASES = {
    "order_id": ["order_id", "id", "заказ", "номер заказа", "id сделки"],
    "date": ["date", "datetime", "created_at", "дата", "дата оплаты"],
    "amount": ["amount", "sum", "price", "сумма", "выручка"],
    "phone": ["phone", "телефон", "номер телефона", "whatsapp"],
    "ref": ["ref", "метка", "код", "ref_code"],
    "ig_username": ["ig_username", "instagram", "инстаграм", "username"],
    "post_id": ["post_id", "post", "пост"],
    "keyword": ["keyword", "kw", "кодовое слово"],
}
DATE_FORMATS = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d.%m.%Y %H:%M", "%d.%m.%Y", "%d/%m/%Y"]


def _parse_date(s: str) -> datetime:
    s = s.strip()
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        pass
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f)
        except ValueError:
            continue
    raise ValueError(f"Не удалось разобрать дату: {s!r}")


def _parse_amount(s: str) -> float:
    s = str(s).replace(" ", "").replace(" ", "").replace("₸", "").replace("тг", "").replace(",", ".")
    return float(s or 0)


def _map_header(header: list[str]) -> dict[str, int]:
    norm = [h.strip().lower().lstrip("﻿") for h in header]
    out = {}
    for key, names in ALIASES.items():
        for i, h in enumerate(norm):
            if h in names:
                out[key] = i
                break
    return out


def import_csv_text(db: Session, text: str, source: str = "csv") -> dict:
    sample = text[:2000]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    if not rows:
        return {"imported": 0, "skipped": 0, "errors": []}
    cols = _map_header(rows[0])
    for req in ("date", "amount"):
        if req not in cols:
            raise ValueError(f"В CSV нет обязательной колонки: {req}")
    res = {"imported": 0, "skipped": 0, "errors": []}
    for n, r in enumerate(rows[1:], start=2):
        get = lambda k: (r[cols[k]].strip() if k in cols and cols[k] < len(r) and r[cols[k]].strip() else None)
        try:
            if not any(get(k) for k in ("phone", "ref", "ig_username")):
                raise ValueError("нет телефона, метки или username")
            ts = _parse_date(get("date"))
            ev = record_event(
                db, stage="purchase", source=source, ts=ts, amount=_parse_amount(get("amount")),
                external_id=get("order_id") or f"{get('date')}|{get('phone') or get('ref')}|{get('amount')}",
                phone=get("phone"), ref=get("ref"), ig_username=get("ig_username"),
                post_id=get("post_id"), keyword=get("keyword"),
            )
            res["imported" if ev else "skipped"] += 1
        except Exception as e:
            res["errors"].append(f"строка {n}: {e}")
    db.commit()
    return res


def import_google_sheet(db: Session, settings: Settings | None = None) -> dict:
    """Google Таблица, открытая по ссылке (или опубликованная) — читаем её CSV-экспорт.
    Ссылка вида: https://docs.google.com/spreadsheets/d/<ID>/export?format=csv&gid=<GID>"""
    s = settings or get_settings()
    if not s.gsheet_csv_url:
        raise RuntimeError("Не задан GSHEET_CSV_URL в .env")
    r = httpx.get(s.gsheet_csv_url, follow_redirects=True, timeout=30)
    r.raise_for_status()
    return import_csv_text(db, r.content.decode("utf-8-sig"), source="gsheet")


# ---------- CRM ----------
def handle_generic_crm(db: Session, p: dict, source: str = "crm") -> bool:
    """Универсальный формат: {"order_id","amount","phone","ref","ig_username","date","status"}.
    Пишем покупку, только если status не задан или он оплачен/успешен."""
    status = str(p.get("status", "paid")).lower()
    if status not in ("paid", "success", "won", "оплачен", "успешно", "142"):
        return False
    ev = record_event(
        db, stage="purchase", source=source,
        ts=_parse_date(str(p["date"])) if p.get("date") else None,
        amount=_parse_amount(p.get("amount", 0)), external_id=p.get("order_id"),
        phone=p.get("phone"), ref=p.get("ref"), ig_username=p.get("ig_username"),
        post_id=p.get("post_id"), keyword=p.get("keyword"),
    )
    db.commit()
    return ev is not None


class AmoCRM:
    """Заготовка. В amoCRM: Настройки → Интеграции → Webhooks → URL {PUBLIC_BASE_URL}/webhooks/crm/amocrm?secret=...,
    событие «Сделка: смена статуса». amoCRM присылает form-urlencoded: leads[status][0][id], ...[status_id].
    Статус 142 — «Успешно реализовано». Телефон берём из контакта сделки через API v4."""

    WON_STATUS = 142

    def __init__(self, settings: Settings | None = None):
        self.s = settings or get_settings()

    def _api(self, path: str, **params) -> dict:
        r = httpx.get(f"{self.s.amocrm_base_url.rstrip('/')}/api/v4/{path}", params=params,
                      headers={"Authorization": f"Bearer {self.s.amocrm_access_token}"}, timeout=20)
        r.raise_for_status()
        return r.json()

    def handle_webhook(self, db: Session, form: dict[str, str]) -> int:
        n = 0
        i = 0
        while f"leads[status][{i}][id]" in form:
            lead_id = form[f"leads[status][{i}][id]"]
            status = int(form.get(f"leads[status][{i}][status_id]", 0))
            i += 1
            if status != self.WON_STATUS or not self.s.amocrm_access_token:
                continue
            lead = self._api(f"leads/{lead_id}", **{"with": "contacts"})
            phone = None
            contacts = lead.get("_embedded", {}).get("contacts", [])
            if contacts:
                c = self._api(f"contacts/{contacts[0]['id']}")
                for f in c.get("custom_fields_values") or []:
                    if f.get("field_code") == "PHONE" and f.get("values"):
                        phone = f["values"][0].get("value")
            ts = datetime.utcfromtimestamp(lead["closed_at"]) if lead.get("closed_at") else None
            if record_event(db, stage="purchase", source="amocrm", ts=ts, amount=float(lead.get("price") or 0),
                            external_id=str(lead_id), phone=phone):
                n += 1
        db.commit()
        return n


class Bitrix24:
    """Заготовка. В Битрикс24: Разработчикам → Другое → Исходящий вебхук, событие ONCRMDEALUPDATE,
    URL {PUBLIC_BASE_URL}/webhooks/crm/bitrix24?secret=... Для чтения сделки нужен входящий вебхук
    с правами crm (BITRIX24_WEBHOOK_URL). Сделка считается покупкой в стадии WON."""

    def __init__(self, settings: Settings | None = None):
        self.s = settings or get_settings()

    def _call(self, method: str, **params) -> dict:
        r = httpx.post(f"{self.s.bitrix24_webhook_url.rstrip('/')}/{method}.json", json=params, timeout=20)
        r.raise_for_status()
        return r.json().get("result") or {}

    def handle_webhook(self, db: Session, form: dict[str, str]) -> int:
        deal_id = form.get("data[FIELDS][ID]")
        if not deal_id or not self.s.bitrix24_webhook_url:
            return 0
        deal = self._call("crm.deal.get", id=deal_id)
        if not str(deal.get("STAGE_ID", "")).endswith("WON"):
            return 0
        phone = None
        if deal.get("CONTACT_ID"):
            contact = self._call("crm.contact.get", id=deal["CONTACT_ID"])
            phones = contact.get("PHONE") or []
            phone = phones[0]["VALUE"] if phones else None
        ts = _parse_date(deal["CLOSEDATE"]) if deal.get("CLOSEDATE") else None
        ev = record_event(db, stage="purchase", source="bitrix24", ts=ts, amount=_parse_amount(deal.get("OPPORTUNITY", 0)),
                          external_id=str(deal_id), phone=phone)
        db.commit()
        return 1 if ev else 0
