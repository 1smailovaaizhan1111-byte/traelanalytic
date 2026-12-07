import json

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, RedirectResponse
from sqlalchemy.orm import Session

from ..config import get_settings
from ..connectors import instagram, purchases, whatsapp
from ..connectors.manychat import ManyChatConnector
from ..db import get_db
from ..deps import _check

router = APIRouter()


# ---- WhatsApp-редирект ----
@router.get("/go/wa", include_in_schema=True, summary="Редирект в WhatsApp с логированием клика")
def go_wa(request: Request, u: str | None = None, post: str | None = None, kw: str | None = None,
          db: Session = Depends(get_db)):
    url = whatsapp.handle_click(db, u, post, kw, request.headers.get("user-agent"))
    return RedirectResponse(url, status_code=302)


# ---- Instagram ----
@router.get("/webhooks/instagram", response_class=PlainTextResponse)
def ig_verify(mode: str = Query(alias="hub.mode", default=""), token: str = Query(alias="hub.verify_token", default=""),
              challenge: str = Query(alias="hub.challenge", default="")):
    s = get_settings()
    if mode == "subscribe" and s.ig_webhook_verify_token and token == s.ig_webhook_verify_token:
        return challenge
    raise HTTPException(403, "verify token mismatch")


@router.post("/webhooks/instagram")
async def ig_webhook(request: Request, x_hub_signature_256: str | None = Header(default=None),
                     db: Session = Depends(get_db)):
    body = await request.body()
    if not instagram.verify_signature(body, x_hub_signature_256, get_settings().ig_app_secret):
        raise HTTPException(401, "bad signature")
    return {"comments": instagram.handle_webhook(db, json.loads(body or b"{}"))}


# ---- ManyChat ----
@router.post("/webhooks/manychat")
async def manychat_webhook(request: Request, x_webhook_secret: str | None = Header(default=None),
                           secret: str | None = None, db: Session = Depends(get_db)):
    _check(get_settings().manychat_webhook_secret, x_webhook_secret or secret)
    try:
        created = ManyChatConnector().handle_webhook(db, await request.json())
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "created": created}


# ---- CRM ----
@router.post("/webhooks/crm/generic")
async def crm_generic(request: Request, x_webhook_secret: str | None = Header(default=None),
                      secret: str | None = None, db: Session = Depends(get_db)):
    _check(get_settings().crm_webhook_secret, x_webhook_secret or secret)
    return {"ok": True, "created": purchases.handle_generic_crm(db, await request.json())}


@router.post("/webhooks/crm/amocrm")
async def crm_amocrm(request: Request, secret: str | None = None, db: Session = Depends(get_db)):
    _check(get_settings().crm_webhook_secret, secret)
    form = dict((await request.form()).items())
    return {"ok": True, "created": purchases.AmoCRM().handle_webhook(db, form)}


@router.post("/webhooks/crm/bitrix24")
async def crm_bitrix(request: Request, secret: str | None = None, db: Session = Depends(get_db)):
    _check(get_settings().crm_webhook_secret, secret)
    form = dict((await request.form()).items())
    return {"ok": True, "created": purchases.Bitrix24().handle_webhook(db, form)}
