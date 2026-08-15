from dataclasses import dataclass, field
import os


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    ship_zip: str = field(default_factory=lambda: os.getenv("SHIP_TO_ZIP", ""))
    alert_email: str = field(default_factory=lambda: os.getenv("ALERT_EMAIL", ""))
    smtp_host: str = field(default_factory=lambda: os.getenv("SMTP_HOST", ""))
    smtp_port: int = field(default_factory=lambda: int(os.getenv("SMTP_PORT", "587")))
    smtp_username: str = field(default_factory=lambda: os.getenv("SMTP_USERNAME", ""))
    smtp_password: str = field(default_factory=lambda: os.getenv("SMTP_PASSWORD", ""))
    smtp_from: str = field(default_factory=lambda: os.getenv("SMTP_FROM", ""))
    smtp_starttls: bool = field(default_factory=lambda: _bool("SMTP_STARTTLS", True))
    kuma_db: str = field(default_factory=lambda: os.getenv("KUMA_DB_PATH", ""))
    ebay_client_id: str = field(default_factory=lambda: os.getenv("EBAY_CLIENT_ID", ""))
    ebay_client_secret: str = field(default_factory=lambda: os.getenv("EBAY_CLIENT_SECRET", ""))
    etsy_api_key: str = field(default_factory=lambda: os.getenv("ETSY_API_KEY", ""))
    etsy_enabled: bool = field(default_factory=lambda: _bool("ETSY_ENABLED", False))
    interval_minutes: int = field(default_factory=lambda: max(15, int(os.getenv("CHECK_INTERVAL_MINUTES", "180"))))
    startup_delay: int = field(default_factory=lambda: max(0, int(os.getenv("STARTUP_DELAY_SECONDS", "10"))))
    max_total: float = field(default_factory=lambda: float(os.getenv("MAX_TOTAL_PRICE", "200")))
    estimated_tax_rate: float = field(default_factory=lambda: max(0, float(os.getenv("ESTIMATED_TAX_RATE", "0.10"))))
    web_port: int = field(default_factory=lambda: int(os.getenv("WEB_PORT", "8080")))
    enable_web: bool = field(default_factory=lambda: _bool("ENABLE_WEB_DISCOVERY", True))
    web_domains: tuple[str, ...] = field(default_factory=lambda: tuple(x.strip() for x in os.getenv(
        "WEB_MARKETPLACES", "mercari.com,offerup.com,craigslist.org,facebook.com,poshmark.com,bonanza.com,nextdoor.com,shopgoodwill.com,publicsurplus.com,allsurplus.com,govdeals.com,hibid.com,estatesales.net,proxibid.com,liveauctioneers.com,propertyroom.com,keh.com,bhphotovideo.com,adorama.com,mpb.com,usedphotopro.com,gearfocus.com,reddit.com"
    ).split(",") if x.strip()))
    craigslist_regions: tuple[str, ...] = field(default_factory=lambda: tuple(x.strip() for x in os.getenv(
        "CRAIGSLIST_REGIONS", "losangeles,orangecounty,sandiego,inlandempire,ventura"
    ).split(",") if x.strip()))
    send_startup_email: bool = field(default_factory=lambda: _bool("SEND_STARTUP_EMAIL", False))
    database: str = field(default_factory=lambda: os.getenv("DATABASE_PATH", "/data/watcher.db"))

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
