"""Settings read from environment variables (or a local .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    # Meta / WhatsApp Cloud API
    access_token: str = ""
    phone_number_id: str = ""
    waba_id: str = ""
    app_secret: str = ""
    verify_token: str = ""
    graph_api_version: str = "v25.0"
    # Twilio WhatsApp (sandbox demo, no Meta business verification needed)
    twilio_auth_token: str = ""
    public_url: str = ""  # e.g. https://caribe-digital-bot.onrender.com (used to check Twilio signatures)
    # Bot behaviour
    content_file: Path = ROOT / "content" / "caribe_digital.json"
    db_path: Path = ROOT / "data" / "bot.sqlite3"
    owner_wa_id: str = ""  # owner's number in international format, digits only (e.g. 573001234567)
    leads_webhook_url: str = ""  # optional Google Apps Script web-app URL that appends leads to a Sheet
    human_pause_hours: float = 12.0
    session_reset_hours: float = 24.0

    @property
    def whatsapp_enabled(self) -> bool:
        return bool(self.access_token and self.phone_number_id)


def load_settings() -> Settings:
    env = os.environ.get
    return Settings(
        access_token=env("WA_ACCESS_TOKEN", ""),
        phone_number_id=env("WA_PHONE_NUMBER_ID", ""),
        waba_id=env("WA_WABA_ID", ""),
        app_secret=env("WA_APP_SECRET", ""),
        verify_token=env("WA_VERIFY_TOKEN", ""),
        graph_api_version=env("WA_GRAPH_API_VERSION", "v25.0"),
        twilio_auth_token=env("TWILIO_AUTH_TOKEN", ""),
        public_url=env("PUBLIC_URL", "").rstrip("/"),
        content_file=Path(env("BOT_CONTENT_FILE", str(ROOT / "content" / "caribe_digital.json"))),
        db_path=Path(env("BOT_DB_PATH", str(ROOT / "data" / "bot.sqlite3"))),
        owner_wa_id=env("BOT_OWNER_WA_ID", "").lstrip("+").replace(" ", ""),
        leads_webhook_url=env("BOT_LEADS_WEBHOOK_URL", ""),
        human_pause_hours=float(env("BOT_HUMAN_PAUSE_HOURS", "12")),
        session_reset_hours=float(env("BOT_SESSION_RESET_HOURS", "24")),
    )
