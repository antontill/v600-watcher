# Epson V600 Watcher

A small self-hosted service that checks marketplaces throughout the day, records what it sees, and emails once for each new Epson V600 listing with a known item price below the configured pre-tax ceiling. Discovery-only sources may require manual availability and shipping review; records with an unknown item price stay on the dashboard and do not email.

> Taxes are normally unavailable until checkout. Set `ESTIMATED_TAX_RATE` to your local combined rate; the default conservative estimate is 10%. The email labels this as an estimate, and checkout remains the final authority.

## Marketplace coverage

| Source | Method | Can trigger an automatic match? |
|---|---|---|
| eBay | Official Browse API | Yes: price, fixed-price format, destination shipping, and condition are checked |
| Etsy | Official Open API or web discovery | Yes; web discoveries may require manual price/shipping review |
| OfferUp, Poshmark, Bonanza | Independent connectors for embedded search/item data | Yes; structured prices are extracted before filtering |
| Mercari, Craigslist, Facebook Marketplace, Nextdoor | Independent connectors with public Product metadata and indexed fallback | Only when a numeric item price can be extracted |
| ShopGoodwill, PublicSurplus, AllSurplus, GovDeals, HiBid, EstateSales.net, Proxibid, LiveAuctioneers, PropertyRoom | Independent auction connectors | Current bids under the limit may alert; final price, premium, fees, and shipping require review |
| KEH, B&H Used, Adorama Used, MPB, UsedPhotoPro, GearFocus | Independent retail connectors | Only when a numeric price can be extracted |
| Reddit PhotoMarket | Public community listing discovery | Only explicit sale posts with a numeric price can alert; verify seller safety manually |

GoodwillFinds is not queried because Goodwill closed it in March 2025 and redirected shoppers to ShopGoodwill.

Facebook and Nextdoor may hide listing details from logged-out requests. Search-index discoveries from those sites are still emailed, with a manual-verification warning.

Each website is reported separately in provider diagnostics. A blocked or changed site therefore cannot fail successful searches from other marketplaces. Connectors prefer public structured listing data, then use a site-filtered search-index fallback. They never bypass login, CAPTCHA, or access controls.

`CRAIGSLIST_REGIONS` controls the comma-separated Craigslist subdomains searched directly. The default covers Los Angeles, Orange County, San Diego, Inland Empire, and Ventura; adjust it to include only regions you could realistically collect from.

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
- Search failures for one website do not stop or obscure the others.
- The normalized cost record keeps item price, shipping, buyer premium, and mandatory fees separate. Unknown costs remain unknown; they are never treated as zero.
- The dashboard binds only to localhost by default. Do not expose it publicly without adding authentication.
