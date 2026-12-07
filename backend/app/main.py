import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .connectors.instagram import InstagramConnector
from .connectors.purchases import import_google_sheet
from .db import SessionLocal, init_db
from .demo import ensure_demo_data
from .routers import api, webhooks

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("app")
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


async def _periodic(name: str, minutes: int, job):
    """Простой планировщик внутри процесса. Для нескольких реплик лучше вынести в cron: python -m app.cli ..."""
    while True:
        try:
            with SessionLocal() as db:
                result = await asyncio.to_thread(job, db)
            log.info("%s: %s", name, result)
        except Exception as e:  # noqa: BLE001
            log.warning("%s: ошибка %s", name, e)
        await asyncio.sleep(minutes * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    ensure_demo_data()
    s = get_settings()
    tasks = []
    if s.ig_sync_interval_min > 0:
        tasks.append(asyncio.create_task(_periodic("instagram", s.ig_sync_interval_min, lambda db: InstagramConnector().sync(db))))
    if s.gsheet_sync_interval_min > 0:
        tasks.append(asyncio.create_task(_periodic("gsheet", s.gsheet_sync_interval_min, import_google_sheet)))
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="Сквозная аналитика Instagram → WhatsApp → продажа", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(api.router)
app.include_router(webhooks.router)

# Собранный фронтенд (npm run build) отдаём тем же сервером
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = FRONTEND_DIST / path
        return FileResponse(f if path and f.is_file() else FRONTEND_DIST / "index.html")
