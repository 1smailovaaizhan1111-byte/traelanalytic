"""Полный путь одного клиента через все коннекторы + демо и API дашборда."""
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from app import analytics, demo
from app.connectors import instagram
from app.db import SessionLocal
from app.identity import normalize_phone
from app.main import app

client = TestClient(app)


def test_normalize_phone():
    assert normalize_phone("8 (701) 123-45-67") == "77011234567"
    assert normalize_phone("+7 701 123 45 67") == "77011234567"
    assert normalize_phone("7011234567") == "77011234567"


def test_keyword_detection():
    kw = {"УХОД": None, "ГИД": "media1"}
    assert instagram.find_keyword("хочу уход!", "x", kw) == "УХОД"
    assert instagram.find_keyword("гид пожалуйста", "media1", kw) == "ГИД"
    assert instagram.find_keyword("гид пожалуйста", "other", kw) is None
    assert instagram.find_keyword("переход", "x", kw) is None


def test_full_journey():
    # 1. Комментарий с кодовым словом (вебхук Instagram)
    r = client.post("/webhooks/instagram", json={"object": "instagram", "entry": [{"id": "1", "changes": [{
        "field": "comments", "value": {"id": "c1", "text": "ГИД", "from": {"id": "ig42", "username": "Anna"},
        "media": {"id": "media1"}}}]}]})
    assert r.json() == {"comments": 1}
    # 2. ManyChat: код активирован (знает IG id), потом нажата кнопка (только subscriber id)
    h = {"X-Webhook-Secret": "mc-secret"}
    assert client.post("/webhooks/manychat", json={"event": "code_activated"}, headers={}).status_code == 401
    r = client.post("/webhooks/manychat", headers=h, json={"event": "code_activated", "subscriber_id": "mc1",
                                                          "ig_id": "ig42", "keyword": "ГИД", "post_id": "media1"})
    assert r.json()["created"]
    client.post("/webhooks/manychat", headers=h, json={"event": "button_click", "subscriber_id": "mc1",
                                                      "ig_username": "{{ig_username}}", "keyword": "ГИД"})
    # 3. Переход в WhatsApp через редирект
    r = client.get("/go/wa", params={"u": "mc1", "post": "media1", "kw": "ГИД"}, follow_redirects=False)
    assert r.status_code == 302
    loc = urlparse(r.headers["location"])
    assert loc.netloc == "wa.me" and loc.path == "/77010000000"
    ref = parse_qs(loc.query)["text"][0].split()[-1]
    # Бот-превью не логируется
    client.get("/go/wa", params={"u": "mc1"}, headers={"user-agent": "WhatsApp/2.0"}, follow_redirects=False)
    # 4. Покупка из CSV по метке, без поста и слова — атрибутируется по last touch
    csv = f"Заказ;Дата;Сумма;Телефон;Метка\nA-1;2030-01-01 12:00;19 900;;{ref}\nA-2;2030-01-02;5000;;\n"
    r = client.post("/api/import/purchases", files={"file": ("p.csv", csv.encode(), "text/csv")})
    body = r.json()
    assert body["imported"] == 1 and len(body["errors"]) == 1
    # повторный импорт не создаёт дублей
    assert client.post("/api/import/purchases", files={"file": ("p.csv", csv.encode())}).json()["skipped"] == 1

    d = client.get("/api/dashboard").json()
    funnel = {f["stage"]: f["count"] for f in d["funnel"]}
    assert funnel["comment"] == funnel["code_activated"] == funnel["button_click"] == funnel["whatsapp"] == funnel["purchase"] == 1
    assert d["kpi"]["revenue"] == 19900 and d["kpi"]["cr_comment_purchase"] == 100
    row = d["table"][0]
    assert (row["post_id"], row["keyword"], row["purchases"]) == ("media1", "ГИД", 1)
    # фильтр по кодовому слову
    assert client.get("/api/dashboard", params={"keyword": "УХОД"}).json()["kpi"]["comments"] == 0


def test_crm_generic_by_phone():
    h = {"X-Webhook-Secret": "mc-secret"}
    client.post("/webhooks/manychat", headers=h, json={"event": "code_activated", "subscriber_id": "mc9",
                                                      "phone": "8 701 555 44 33", "keyword": "УХОД", "post_id": "p9"})
    r = client.post("/webhooks/crm/generic", json={"order_id": "D1", "amount": 10000, "phone": "+77015554433"})
    assert r.json()["created"]
    d = client.get("/api/dashboard").json()
    assert d["kpi"]["purchases"] == 1 and d["table"][0]["keyword"] == "УХОД"


def test_demo_and_filters():
    with SessionLocal() as db:
        res = demo.generate(db, days=10, seed=1)
        assert res["events"] > 0
        opts = analytics.filter_options(db)
        assert opts["posts"] and opts["keywords"] and opts["min_date"]
        d = analytics.dashboard(db, analytics.Filters())
        assert d["kpi"]["views"] > d["kpi"]["new_followers"] > 0
        assert sum(1 for f in d["funnel"] if f["is_worst"]) == 1
        assert len(d["daily"]) >= 5
    assert client.get("/api/filters").status_code == 200
    assert client.get("/api/sources").json()["has_demo_data"]
