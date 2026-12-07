# Сквозная аналитика: Instagram → Direct → WhatsApp → продажа

Веб-дашборд для воронки продаж из Instagram:

**просмотры → подписки → комментарий с кодовым словом → код активирован в Direct → нажали кнопку → перешли в WhatsApp → купили**

Что на дашборде:
- KPI: просмотры, новые подписчики, конверсия просмотр → подписка, покупки, выручка, средний чек, сквозная конверсия комментарий → покупка;
- воронка по шагам: сколько дошло, сколько ушло, % от предыдущего и от первого шага, шаг с наибольшим отвалом выделен;
- график по дням: комментарии, переходы в WhatsApp, покупки;
- таблица по постам и кодовым словам с сортировкой;
- фильтры: период, пост, кодовое слово.

Стек: **Python 3.11+ / FastAPI / SQLAlchemy** (SQLite или PostgreSQL), **React + Recharts** (Vite).
Архитектура и формулы метрик: [docs/PLAN.md](docs/PLAN.md).

```
backend/
  app/
    main.py            точка входа FastAPI, отдаёт и API, и собранный фронтенд
    config.py          настройки из .env
    models.py          таблицы: events, people, posts, post_daily, ref_codes
    identity.py        склейка пользователя между этапами
    ingest.py          единая запись событий (дубли, атрибуция покупок)
    analytics.py       расчёт KPI, воронки, графика и таблицы
    demo.py            генератор тестовых данных
    cli.py             команды для cron: синхронизация, импорт
    connectors/
      instagram.py     Instagram Graph API + вебхук комментариев
      manychat.py      вебхук External Request + ManyChat API
      whatsapp.py      редирект /go/wa с логированием клика
      purchases.py     CSV, Google Таблица, вебхуки amoCRM / Bitrix24 / свой формат
    routers/           HTTP-эндпоинты
  tests/
frontend/              React-дашборд
sample_data/           пример CSV с покупками
```

---

## 1. Запуск локально (демо, без ключей)

Нужны Python 3.11+ и Node.js 18+.

```bash
cp .env.example .env            # DEMO_MODE=true уже включён

# бэкенд
cd backend
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload   # http://localhost:8000/docs — описание API

# фронтенд (во втором терминале)
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

При первом запуске пустая база сама заполнится тестовыми данными за 30 дней. Пересоздать их:

```bash
cd backend && python -m app.demo --reset --days 30
```

Вариант «одним сервером»: `cd frontend && npm run build`, после чего бэкенд отдаёт дашборд по адресу http://localhost:8000.

Тесты: `cd backend && pytest`.

Когда подключите настоящие источники, поставьте `DEMO_MODE=false` и очистите базу от демо-данных (удалите `analytics.db` или выполните `python -m app.demo --clear`).

---

## 2. Instagram Graph API

### Что нужно
- Instagram **бизнес-** или **авторский** аккаунт;
- для входа через Facebook: аккаунт привязан к **странице Facebook**;
- приложение в [Meta for Developers](https://developers.facebook.com/apps/) (тип «Business»).

### Получение токена (вход через Facebook)
1. Создайте приложение → добавьте продукт **Instagram** (API setup with Facebook login).
2. Откройте [Graph API Explorer](https://developers.facebook.com/tools/explorer/), выберите приложение и выдайте права:
   `instagram_basic`, `instagram_manage_comments`, `instagram_manage_insights`, `pages_show_list`, `pages_read_engagement`.
3. Нажмите **Generate Access Token** — получите короткий токен пользователя (живёт около часа).
4. Обменяйте его на долгий (около 60 дней):
   ```
   GET https://graph.facebook.com/v24.0/oauth/access_token
       ?grant_type=fb_exchange_token&client_id=APP_ID&client_secret=APP_SECRET&fb_exchange_token=SHORT_TOKEN
   ```
5. Узнайте ID Instagram-аккаунта и токен страницы (токен страницы, полученный из долгого токена пользователя, не истекает):
   ```
   GET https://graph.facebook.com/v24.0/me/accounts?fields=name,access_token,instagram_business_account&access_token=LONG_USER_TOKEN
   ```
   `instagram_business_account.id` → `IG_USER_ID`, `access_token` страницы → `IG_ACCESS_TOKEN`.

### Вариант «Instagram API with Instagram Login» (без страницы Facebook)
Поставьте `IG_GRAPH_HOST=https://graph.instagram.com`, права `instagram_business_basic`, `instagram_business_manage_comments`, `instagram_business_manage_insights`. Токен живёт 60 дней, продлевайте его через `GET https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token=...`.

> Версию API (`IG_API_VERSION`) и названия метрик проверяйте в [changelog Instagram Platform](https://developers.facebook.com/docs/instagram-platform/changelog): Meta регулярно их меняет. Сейчас используются метрики `views` и `follows` из Media Insights.

### Кодовые слова
В `.env`: `KEYWORDS=УХОД,ГИД,СКИДКА` или с привязкой к посту `KEYWORDS=17890000000000001:УХОД`. Слово ищется в комментарии целиком и без учёта регистра.

### Как забирать данные
- **Опрос:** `python -m app.cli sync-instagram` (по cron) или `IG_SYNC_INTERVAL_MIN=30` в `.env`, или `POST /api/admin/sync/instagram`. Instagram отдаёт просмотры и подписки накопительно, поэтому при каждом запуске в базу пишется прирост за сегодня. Запускайте синхронизацию хотя бы раз в день, иначе прирост за пропущенные дни запишется одной датой.
- **Вебхук комментариев (сразу, без задержки):** в приложении Meta → Webhooks → Instagram → Callback URL `https://ВАШ_ДОМЕН/webhooks/instagram`, Verify token = `IG_WEBHOOK_VERIFY_TOKEN`, подпишитесь на поле `comments`. Подпись проверяется по `IG_APP_SECRET`. Для работы вебхуков с чужими аккаунтами приложению нужен Advanced Access (App Review).

---

## 3. ManyChat

### Токен API (нужен только для дозапроса профиля)
ManyChat → **Settings → API** → **Generate Your API Key** → `MANYCHAT_API_TOKEN`. API доступен на тарифе Pro.

### Вебхук: «код активирован» и «нажата кнопка»
1. Придумайте секрет и запишите в `MANYCHAT_WEBHOOK_SECRET`.
2. В сценарии, который запускается по кодовому слову, после отправки кода добавьте действие **External Request**:
   - Method: `POST`, URL: `https://ВАШ_ДОМЕН/webhooks/manychat`
   - Headers: `X-Webhook-Secret: ваш_секрет`
   - Body (JSON):
     ```json
     {
       "event": "code_activated",
       "subscriber_id": "{{user_id}}",
       "ig_username": "{{ig_username}}",
       "phone": "{{phone}}",
       "keyword": "УХОД",
       "post_id": "17890000000000001"
     }
     ```
3. То же самое на шаге, где человек нажимает кнопку, с `"event": "button_click"`.

Переменные `{{...}}` выбирайте через кнопку вставки полей в ManyChat: названия системных полей могут отличаться в вашем аккаунте. Если есть поле с Instagram ID, передайте его как `"ig_id"`. Так склейка с комментарием будет точнее.

### Кнопка «Написать в WhatsApp»
Кнопка-ссылка в Direct ведёт на редирект:
```
https://ВАШ_ДОМЕН/go/wa?u={{user_id}}&post=17890000000000001&kw=УХОД
```
Сервер записывает переход, выдаёт клиенту короткую метку и перенаправляет на `https://wa.me/WA_PHONE?text=...Мой код: K7M2QX`.
Шаблон текста: `WA_TEXT_TEMPLATE`. Превью ссылок (боты WhatsApp/Facebook/Telegram) переходом не считаются.

---

## 4. Покупки

Покупка привязывается к человеку **по телефону** (если ManyChat его собрал или он есть в CRM) или **по метке** из первого сообщения в WhatsApp. Пост и кодовое слово подтягиваются из последнего действия этого человека.

### CSV
Колонки: `order_id, date, amount, phone, ref, ig_username, post_id, keyword` (можно по-русски: заказ, дата, сумма, телефон, метка). Разделитель `,` или `;`. Пример: [sample_data/purchases_example.csv](sample_data/purchases_example.csv).
```bash
python -m app.cli import-csv ../sample_data/purchases_example.csv
# или по HTTP
curl -H "X-Admin-Token: $ADMIN_TOKEN" -F file=@purchases.csv https://ВАШ_ДОМЕН/api/import/purchases
```
Повторный импорт того же файла дублей не создаёт (по `order_id`).

### Google Таблица
Таблица с теми же колонками → «Настройки доступа: все, у кого есть ссылка (читатель)». В `.env`:
```
GSHEET_CSV_URL=https://docs.google.com/spreadsheets/d/ID_ТАБЛИЦЫ/export?format=csv&gid=0
GSHEET_SYNC_INTERVAL_MIN=30
```
или вручную: `python -m app.cli import-gsheet`.

### CRM (заготовки)
- **Свой формат / любая CRM / Make / n8n:** `POST /webhooks/crm/generic` с JSON `{"order_id","amount","phone","ref","date","status":"paid"}`, заголовок `X-Webhook-Secret: CRM_WEBHOOK_SECRET`.
- **amoCRM:** Настройки → Интеграции → Webhooks → `https://ВАШ_ДОМЕН/webhooks/crm/amocrm?secret=...`, событие «смена статуса сделки». Покупкой считается статус 142 («Успешно реализовано»). Нужны `AMOCRM_BASE_URL` и `AMOCRM_ACCESS_TOKEN` (долгосрочный токен из настроек интеграции).
- **Bitrix24:** исходящий вебхук на событие `ONCRMDEALUPDATE` → `https://ВАШ_ДОМЕН/webhooks/crm/bitrix24?secret=...`, входящий вебхук с правами `crm` → `BITRIX24_WEBHOOK_URL`. Покупкой считается сделка в стадии `WON`.

---

## 5. Деплой

### Docker (сервер с PostgreSQL)
```bash
cp .env.example .env   # заполните, DEMO_MODE=false, задайте ADMIN_TOKEN
docker compose up -d --build
```
Дашборд и API будут на порту 8000. Перед ним поставьте HTTPS (Caddy, nginx + certbot): вебхуки Meta и ManyChat принимают только `https://`.

Пример Caddyfile:
```
analytics.example.kz {
    reverse_proxy localhost:8000
}
```

### Render / Railway / Fly.io
1. Создайте сервис из репозитория, тип **Docker** (используется `Dockerfile` в корне).
2. Добавьте PostgreSQL и пропишите `DATABASE_URL=postgresql+psycopg://...` (у Render и Railway строка начинается с `postgres://`, замените начало на `postgresql+psycopg://`).
3. Перенесите переменные из `.env.example` в настройки сервиса.
4. `PUBLIC_BASE_URL` = выданный домен; его же указывайте в Meta, ManyChat и CRM.

### Безопасность
- Все ключи только в `.env` или в переменных окружения хостинга. `.env` в `.gitignore`.
- На сервере обязательно задайте `ADMIN_TOKEN`, `MANYCHAT_WEBHOOK_SECRET`, `CRM_WEBHOOK_SECRET`, `IG_APP_SECRET`.
- Сам дашборд (`/api/dashboard`) открыт без пароля. Если адрес публичный, закройте его базовой авторизацией на уровне прокси (`basicauth` в Caddy) или VPN.
