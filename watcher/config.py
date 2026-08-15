from dataclasses import dataclass
import os


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    ship_zip: str = os.getenv("SHIP_TO_ZIP", "")
    alert_email: str = os.getenv("ALERT_EMAIL", "")
    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_username: str = os.getenv("SMTP_USERNAME", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_from: str = os.getenv("SMTP_FROM", "")
    smtp_starttls: bool = _bool("SMTP_STARTTLS", True)
    kuma_db: str = os.getenv("KUMA_DB_PATH", "")
    ebay_client_id: str = os.getenv("EBAY_CLIENT_ID", "")
    ebay_client_secret: str = os.getenv("EBAY_CLIENT_SECRET", "")
    etsy_api_key: str = os.getenv("ETSY_API_KEY", "")
    etsy_enabled: bool = _bool("ETSY_ENABLED", False)
    interval_minutes: int = max(15, int(os.getenv("CHECK_INTERVAL_MINUTES", "180")))
    startup_delay: int = max(0, int(os.getenv("STARTUP_DELAY_SECONDS", "10")))
    max_total: float = float(os.getenv("MAX_TOTAL_PRICE", "200"))
    estimated_tax_rate: float = max(0, float(os.getenv("ESTIMATED_TAX_RATE", "0.10")))
    web_port: int = int(os.getenv("WEB_PORT", "8080"))
    enable_web: bool = _bool("ENABLE_WEB_DISCOVERY", True)
    web_domains: tuple[str, ...] = tuple(x.strip() for x in os.getenv(
        "WEB_MARKETPLACES", "mercari.com,offerup.com,craigslist.org,facebook.com/marketplace"
    ).split(",") if x.strip())
    send_startup_email: bool = _bool("SEND_STARTUP_EMAIL", False)
    database: str = os.getenv("DATABASE_PATH", "/data/watcher.db")

    @property
    def pre_tax_limit(self) -> float:
        return self.max_total / (1 + self.estimated_tax_rate)

    def warnings(self) -> list[str]:
        out = []
        if not self.ship_zip:
            out.append("SHIP_TO_ZIP is missing; shipping estimates may be unavailable")
        if not self.ebay_client_id or not self.ebay_client_secret:
            out.append("eBay is disabled until EBAY_CLIENT_ID and EBAY_CLIENT_SECRET are set")
        if (not self.smtp_host or not self.alert_email) and not (self.kuma_db and os.path.isfile(self.kuma_db)):
            out.append("Email is disabled until SMTP_HOST and ALERT_EMAIL are set")
        return out
