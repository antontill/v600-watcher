import html
import smtplib
import json
import sqlite3
from email.message import EmailMessage


def settings(cfg):
    """Return SMTP values, preferring explicit env configuration over Kuma."""
    if cfg.smtp_host and cfg.alert_email:
        return {"host":cfg.smtp_host,"port":cfg.smtp_port,"username":cfg.smtp_username,
                "password":cfg.smtp_password,"from":cfg.smtp_from or cfg.smtp_username,
                "to":cfg.alert_email,"secure":False,"starttls":cfg.smtp_starttls,"source":"environment"}
    if cfg.kuma_db:
        uri = f"file:{cfg.kuma_db}?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=5) as db:
            rows = db.execute("SELECT config FROM notification WHERE active=1 ORDER BY is_default DESC,id").fetchall()
        for (raw,) in rows:
            data = json.loads(raw)
            if data.get("type") == "smtp" and data.get("smtpHost") and data.get("smtpTo"):
                return {"host":data["smtpHost"],"port":int(data.get("smtpPort",465 if data.get("smtpSecure") else 587)),
                        "username":data.get("smtpUsername", ""),"password":data.get("smtpPassword", ""),
                        "from":data.get("smtpFrom") or data.get("smtpUsername", ""),"to":data["smtpTo"],
                        "secure":bool(data.get("smtpSecure")),"starttls":not bool(data.get("smtpSecure")),
                        "source":"Uptime Kuma"}
    raise ValueError("No SMTP configuration found in environment or Uptime Kuma")


def _deliver(s, msg):
    cls = smtplib.SMTP_SSL if s["secure"] else smtplib.SMTP
    with cls(s["host"], s["port"], timeout=30) as smtp:
        if s["starttls"]: smtp.starttls()
        if s["username"]: smtp.login(s["username"], s["password"])
        smtp.send_message(msg)


def send(cfg, items, subject=None):
    try: s = settings(cfg)
    except (ValueError, OSError, sqlite3.Error): return False
    msg = EmailMessage(); msg["From"] = s["from"]; msg["To"] = s["to"]
    msg["Subject"] = subject or f"V600 Watcher found {len(items)} new match{'es' if len(items) != 1 else ''}"
    lines = []
    for x in items:
        if x.total is None:
            cost = "Price/shipping not fully available — verify on listing"
        else:
            estimated = x.total * (1 + cfg.estimated_tax_rate)
            parts = f"${x.item_price:.2f} item + ${x.shipping_price:.2f} shipping"
            if x.buyer_premium: parts += f" + ${x.buyer_premium:.2f} buyer premium"
            if x.mandatory_fees: parts += f" + ${x.mandatory_fees:.2f} mandatory fees"
            cost = f"${estimated:.2f} estimated after tax ({parts}, before tax)"
        lines.append(f'<li><a href="{html.escape(x.url)}">{html.escape(x.title)}</a><br><b>{cost}</b>, {html.escape(x.condition)}, {html.escape(x.provider)} — {html.escape(x.confidence)}</li>')
    body = "<p>New Epson V600 listing(s) passed every configured filter:</p><ul>" + "".join(lines) + "</ul><p>Tax is an estimate. Confirm condition and final checkout total before buying.</p>"
    msg.set_content("New V600 matches:\n" + "\n".join(
        (f"${x.total * (1 + cfg.estimated_tax_rate):.2f} estimated after tax" if x.total is not None else "Price/shipping requires manual verification")
        + f" — {x.title} [{x.provider}; {x.confidence}] {x.url}" for x in items))
    msg.add_alternative(body, subtype="html")
    _deliver(s, msg)
    return True


def test_connection(cfg):
    s = settings(cfg)
    msg = EmailMessage(); msg["From"] = s["from"]; msg["To"] = s["to"]
    msg["Subject"] = "V600 Watcher test email"
    msg.set_content("Success: your V600 Watcher can send email alerts.")
    _deliver(s, msg)
    return s["source"]
