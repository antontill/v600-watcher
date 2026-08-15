# Epson V600 Watcher

A small self-hosted service that checks marketplaces throughout the day, records what it sees, and emails only **new, fixed-price Epson V600 scanners with confirmed shipping and an estimated after-tax total under $200**.

> Taxes are normally unavailable until checkout. Set `ESTIMATED_TAX_RATE` to your local combined rate; the default conservative estimate is 10%. The email labels this as an estimate, and checkout remains the final authority.

## Marketplace coverage

| Source | Method | Can trigger an automatic match? |
|---|---|---|
| eBay | Official Browse API | Yes: price, fixed-price format, destination shipping, and condition are checked |
| Etsy | Official Open API | No by default: destination shipping cost is absent from search results, so it appears for manual review |
| Mercari, OfferUp, Craigslist, Facebook Marketplace | Bing RSS discovery plus public Product metadata | No by default: results appear on the dashboard, but email is withheld unless delivered price and shipping can be verified |

This conservative behavior avoids false “under $200 delivered” alerts. Facebook’s site may hide listings from logged-out requests. For Facebook-specific browser monitoring, the existing open-source [`ai-marketplace-monitor`](https://github.com/BoPeng/ai-marketplace-monitor) project is a better optional companion; it needs an interactive login and has a larger security/maintenance footprint, so it is not silently bundled here.

Etsy is additionally controlled by `ETSY_ENABLED`. Keep it `false` while the application is awaiting approval, then set it to `true`. At the default three-hour interval the provider makes roughly eight search requests per day and no bursts, well below a 5 QPS / 5,000 QPD allowance.

## Setup

1. Copy the example settings:

   ```sh
   cd v600-watcher
   cp .env.example .env
   ```

2. Edit `.env`. Set your shipping ZIP, SMTP details, and recipient. Gmail users should use an app password, not their normal password.
3. Create free eBay production application keys at [developer.ebay.com](https://developer.ebay.com/) and set `EBAY_CLIENT_ID` and `EBAY_CLIENT_SECRET`. Etsy is optional.
4. Start it:

   ```sh
   docker compose up -d --build
   docker compose logs -f
   ```

5. Open <http://localhost:8080>. Press **Search now** to test without waiting for the interval.

Stop and remove the application with `docker compose down`. Listings and alert history stay in `./data`; remove that directory only if you intentionally want to forget all previously seen listings.

## Email providers

This installation mounts the existing Uptime Kuma data directory read-only and
reuses its first active SMTP notification. The SMTP password is never copied to
the watcher configuration. Explicit `SMTP_*` settings take precedence if set.

Typical SMTP settings:

- Gmail: `smtp.gmail.com`, port `587`, STARTTLS on, app password required.
- Outlook: `smtp-mail.outlook.com`, port `587`, STARTTLS on.
- Fastmail: `smtp.fastmail.com`, port `587`, STARTTLS on, app password required.

Run tests locally with `python -m unittest discover -s tests -v` or let the Docker build run them automatically.

## Important filtering details

- Auctions, parts-only, broken, untested, repair, and as-is listings are rejected.
- Exactly `$200.00` is rejected because the requirement is *under* $200.
- A listing is emailed once. SQLite data persists across restarts.
- Search failures for one provider do not stop the others.
- The dashboard binds only to localhost by default. Do not expose it publicly without adding authentication.
