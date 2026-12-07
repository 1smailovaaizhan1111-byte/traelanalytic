import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = "sqlite:///./test_analytics.db"
os.environ["DEMO_MODE"] = "false"
os.environ["WA_PHONE"] = "77010000000"
os.environ["KEYWORDS"] = "УХОД,media1:ГИД"
os.environ["ADMIN_TOKEN"] = ""
os.environ["MANYCHAT_WEBHOOK_SECRET"] = "mc-secret"
os.environ["CRM_WEBHOOK_SECRET"] = ""

import pytest  # noqa: E402

from app.db import Base, engine, init_db  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    init_db()
    yield
    Base.metadata.drop_all(engine)
