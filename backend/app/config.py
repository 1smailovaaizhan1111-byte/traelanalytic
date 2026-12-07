"""Настройки приложения. Все ключи и токены читаются только из переменных окружения / файла .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore")

    # Общие
    database_url: str = "sqlite:///./analytics.db"
    demo_mode: bool = True              # при пустой базе заполнить её тестовыми данными
    demo_days: int = 30
    public_base_url: str = "http://localhost:8000"
    admin_token: str = ""                # защищает /api/admin/* и импорт; пусто = без защиты (только локально!)
    timezone: str = "Asia/Almaty"
    cors_origins: str = "http://localhost:5173"

    # Instagram Graph API
    ig_access_token: str = ""
    ig_user_id: str = ""                 # ID бизнес-аккаунта Instagram
    ig_graph_host: str = "https://graph.facebook.com"   # или https://graph.instagram.com (Instagram Login)
    ig_api_version: str = "v24.0"
    ig_app_secret: str = ""              # для проверки подписи вебхуков
    ig_webhook_verify_token: str = ""
    # Кодовые слова: "пост_id:СЛОВО,пост_id:СЛОВО" или просто "СЛОВО,СЛОВО" (тогда ищем в любом посте)
    keywords: str = ""
    ig_sync_interval_min: int = 0        # >0 — автоматически опрашивать Instagram каждые N минут
    gsheet_sync_interval_min: int = 0    # >0 — автоматически подтягивать Google Таблицу

    # ManyChat
    manychat_api_token: str = ""
    manychat_webhook_secret: str = ""    # значение заголовка X-Webhook-Secret из External Request

    # WhatsApp-редирект
    wa_phone: str = ""                   # номер в международном формате без +, напр. 77011234567
    wa_text_template: str = "Здравствуйте! Хочу узнать подробнее. Мой код: {ref}"

    # Покупки
    gsheet_csv_url: str = ""             # ссылка на CSV-экспорт Google Таблицы
    crm_webhook_secret: str = ""
    amocrm_base_url: str = ""            # https://yourcompany.amocrm.ru
    amocrm_access_token: str = ""
    bitrix24_webhook_url: str = ""       # https://yourcompany.bitrix24.kz/rest/1/xxxxxxxx/

    @property
    def keyword_map(self) -> dict[str, str | None]:
        """{СЛОВО: post_id | None}"""
        out: dict[str, str | None] = {}
        for part in filter(None, (p.strip() for p in self.keywords.split(","))):
            if ":" in part:
                post, kw = part.split(":", 1)
                out[kw.strip().upper()] = post.strip()
            else:
                out[part.upper()] = None
        return out


@lru_cache
def get_settings() -> Settings:
    return Settings()
