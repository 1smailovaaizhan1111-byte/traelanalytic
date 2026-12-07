from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import analytics, demo
from ..config import get_settings
from ..connectors.instagram import InstagramConnector
from ..connectors.manychat import ManyChatConnector
from ..connectors.purchases import import_csv_text, import_google_sheet
from ..db import get_db
from ..deps import require_admin
from ..models import Event

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/filters")
def filters(db: Session = Depends(get_db)):
    return analytics.filter_options(db)


@router.get("/dashboard")
def dashboard(date_from: date | None = None, date_to: date | None = None, post: str | None = None,
              keyword: str | None = None, db: Session = Depends(get_db)):
    return analytics.dashboard(db, analytics.Filters(date_from, date_to, post or None, keyword or None))


@router.get("/sources")
def sources(db: Session = Depends(get_db)):
    s = get_settings()
    last = dict(db.execute(select(Event.source, func.max(Event.ts)).group_by(Event.source)).all())
    fmt = lambda k: last[k].isoformat() + "Z" if last.get(k) else None
    return {
        "demo_mode": s.demo_mode,
        "has_demo_data": "demo" in last,
        "sources": [
            {"id": "instagram", "title": "Instagram Graph API", "configured": InstagramConnector(s).configured, "last_event": fmt("instagram")},
            {"id": "manychat", "title": "ManyChat", "configured": bool(s.manychat_webhook_secret or s.manychat_api_token), "last_event": fmt("manychat")},
            {"id": "redirect", "title": "Переходы в WhatsApp (/go/wa)", "configured": bool(s.wa_phone), "last_event": fmt("redirect")},
            {"id": "purchases", "title": "Покупки (CSV, Google Таблица, CRM)",
             "configured": bool(s.gsheet_csv_url or s.amocrm_access_token or s.bitrix24_webhook_url or s.crm_webhook_secret),
             "last_event": max(filter(None, [fmt(k) for k in ("csv", "gsheet", "crm", "amocrm", "bitrix24")]), default=None)},
        ],
    }


@router.post("/admin/demo", dependencies=[Depends(require_admin)])
def regenerate_demo(days: int = 30, seed: int = 42, db: Session = Depends(get_db)):
    demo.reset(db)
    return demo.generate(db, days=days, seed=seed)


@router.post("/admin/sync/instagram", dependencies=[Depends(require_admin)])
def sync_instagram(db: Session = Depends(get_db)):
    try:
        return InstagramConnector().sync(db)
    except RuntimeError as e:
        raise HTTPException(400, str(e))


@router.post("/import/purchases", dependencies=[Depends(require_admin)])
async def import_purchases(file: UploadFile = File(...), db: Session = Depends(get_db)):
    raw = await file.read()
    try:
        return import_csv_text(db, raw.decode("utf-8-sig"))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/import/gsheet", dependencies=[Depends(require_admin)])
def import_gsheet(db: Session = Depends(get_db)):
    try:
        return import_google_sheet(db)
    except Exception as e:
        raise HTTPException(400, str(e))
