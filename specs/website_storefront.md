---
module:
  l10n_do_ecf_website_sale, website_seo_structured_data, website_sale_seo,
  website_crm_lead_capture
status: ready
spec_session: 95ff0fb5-312a-4ded-a525-6e0010d029af
date: 2026-11-30
---

# A website that sells and captures leads, better than the stock builder (phase 1)

## Purpose

Small businesses, most of them in the Dominican Republic, use the suite's website to
show their products, take orders and collect enquiries. Stock Community 19.0 gives them
a good page builder, a shop and a contact form that creates CRM leads. It leaves gaps
that cost them sales and search traffic, and they cannot sell lawfully online in the DR
with it as it is:

- the checkout cannot ask whether the buyer needs a tax-credit invoice (e-CF 31) or a
  consumer invoice (e-CF 32);
- prices are shown without ITBIS by default;
- search engines get little business data;
- images are oversized, and the main image is lazy-loaded;
- leads from forms cannot be routed to follow-up campaigns, and they lose their campaign
  source when the visitor refuses optional cookies.

This spec has three parts:

1. **Part A** records what Community 19.0 does today: a measured baseline, the OCA
   survey, and the features Odoo's public documentation describes that Community does
   not ship.
2. **Part B** specifies **phase 1** in full: four small modules of our own, and the OCA
   modules we pin.
3. **Part C** outlines later phases. Those are not ready to implement; each one needs
   its own spec revision before work starts.

Users are:

- the business owner or website editor, who sets up the site;
- salespeople, who work the leads and orders;
- the shop's customers, who browse, fill in forms and check out.

## Terms

| Term                | Meaning                                                                                                                                                                                       |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| DO website          | A `website` whose company's fiscal country (`company_id.account_fiscal_country_id`) is the Dominican Republic.                                                                                |
| e-CF website        | A DO website whose company issues e-CF through our `l10n_do_ecf` (its "Issue e-CF" switch is on and its country is DO; `res.company._l10n_do_ecf_is_active()`).                               |
| Fiscal receipt kind | What the buyer asks for at checkout: **tax credit invoice** (e-CF type 31, _Factura de Crédito Fiscal Electrónica_) or **consumer invoice** (e-CF type 32, _Factura de Consumo Electrónica_). |
| Buyer ID            | A Dominican RNC (9 digits) or cédula (11 digits), stored as digits only. It is valid when Community `base_vat`'s check for country DO accepts it (`stdnum.do.rnc` or `stdnum.do.cedula`).     |
| Consumer threshold  | RD$250,000.00. At or above it, a type-32 e-CF needs the buyer's name and ID (`l10n_do_ecf` R9, R58).                                                                                          |
| Structured data     | A schema.org JSON-LD block in the page `<head>` (`<script type="application/ld+json">`).                                                                                                      |
| Published record    | A record of a `website.published.mixin` model that is published and can be shown on the requesting website (`can_access_from_current_website()` where the model has it).                      |

---

# Part A. Where Community 19.0 stands

Measured on 2026-11-30 in the agent container: the OCA CI image
`ghcr.io/oca/oca-ci/py3.10-odoo19.0` (Odoo 19.0 files dated 2026-11-23), headless Chrome
for Testing 139.0.7258.154, and Lighthouse 12.8.2. The demo database had these modules
installed with demo data:

> website, website_sale, website_blog, website_crm, website_mass_mailing,
> website_sale_wishlist, website_sale_comparison, website_links, website_livechat,
> website_sale_stock, payment_custom, payment_demo, l10n_do, website_sale_loyalty,
> website_customer, website_cf_turnstile, google_recaptcha

The theme was the default theme. Sources and hashes are in
`specs/_sources/website_storefront.md`.

## A.1 What a small business can and cannot do

"Yes" means stock Community does it. File references are to Community 19.0.

| Area                | Can do with stock Community 19.0                                                                                                                                                                                                                                               | Cannot do / gap                                                                                                                                                                                                                                                                                                                                                                                                           |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Meta per page       | Title, description, keywords, social image and URL slug on pages, products, categories, blog posts, events and jobs (`website/models/mixins.py`). An "Optimize SEO" dialog suggests keywords, checks description length, lists images without alt text and finds broken links. | `noindex` only on pages (`website_indexed`), not on products or posts. `/shop` has no meta description (Lighthouse `meta-description` fails). Every page carries `<meta name="generator" content="Odoo">`.                                                                                                                                                                                                                |
| Canonical, hreflang | `rel=canonical` on every page; hreflang alternates and `x-default` when more than one language is active.                                                                                                                                                                      | —                                                                                                                                                                                                                                                                                                                                                                                                                         |
| robots.txt          | Generated; extra lines are editable in a backend wizard.                                                                                                                                                                                                                       | —                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Sitemap             | `/sitemap.xml`, cached for 12 h, split at 45,000 URLs. Lists pages (with `lastmod`), shop, categories, products, blogs and posts.                                                                                                                                              | Products, categories and posts have **no `lastmod`** (measured: 1 of 87 URLs has one). It also lists `/website/info` and the blog RSS feeds (`/blog/*/feed`), which are not pages. Only default-language URLs.                                                                                                                                                                                                            |
| Redirects           | `website.rewrite` with 301, 302, 308 (rewrite) and 404.                                                                                                                                                                                                                        | —                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Structured data     | With `website_sale`, the product page gets `Product`/`ProductGroup` + `Offer` (price, currency, availability with stock), `BreadcrumbList`, and a minimal `Organization` (name, logo, url) on every page.                                                                      | No `LocalBusiness`, address, phone, opening hours, `sameAs`, tax ID or return policy. No `WebSite`. No blog `BlogPosting`. The Offer has no `url`, `itemCondition` or `priceValidUntil`. Without `website_sale_stock` it has no `availability`.                                                                                                                                                                           |
| Images              | Images inserted in the builder are converted to WebP and resized.                                                                                                                                                                                                              | **Every** `<img>` gets `loading="lazy"`, including the header logo, the product page's main image and the first products in the grid (`website/models/ir_qweb.py:118-120`). Lighthouse `lcp-lazy-loaded` fails on `/shop`. The shop grid loads `image_1024` for a 183 px thumbnail, with no `srcset` anywhere (Lighthouse estimates 1,258 KiB of avoidable image bytes on `/shop` desktop). Product photos stay JPEG/PNG. |
| HTTP caching        | Assets and images with `?unique=` get `max-age=31536000, immutable`.                                                                                                                                                                                                           | Images of **published** products are sent `Cache-Control: private` to anonymous visitors, because the record is read as superuser (`odoo/http.py:598`, `web/controllers/binary.py:183-213`). A CDN or shared cache cannot keep them. Every HTML response sets a `session_id` cookie, so HTML is not cacheable by a proxy.                                                                                                 |
| Compression         | —                                                                                                                                                                                                                                                                              | Odoo sends no gzip, brotli or HTTP/2; that is left to the reverse proxy. Without it, the home page weighs 6.1 MiB, the JS bundle 4.3 MiB and the CSS 1.1 MiB.                                                                                                                                                                                                                                                             |
| Assets              | Minified bundles; a deferred and a lazy JS bundle.                                                                                                                                                                                                                             | `web.assets_frontend_lazy` (4.3 MiB raw) loads on every page. With `website_livechat`, a 494 KiB livechat stylesheet loads on every page too. Lighthouse estimates 2.5 MiB of unused JS and 1.5 MiB of unused CSS on each page.                                                                                                                                                                                           |
| Fonts               | Google Fonts, either from Google or downloaded and served locally.                                                                                                                                                                                                             | The default is Google's servers (third-party request before consent; preconnect cost).                                                                                                                                                                                                                                                                                                                                    |
| Forms → CRM         | The form builder posts to `crm.lead` with team, salesperson, language, country (geo-IP), visitor and medium "website". UTM campaign and source come from cookies. reCAPTCHA v3 or Turnstile.                                                                                   | UTM cookies are **optional** cookies, so they are lost when the visitor chooses "only essentials". A form cannot tag its leads, so follow-up campaigns cannot tell which form a lead came from. No honeypot. No marketing-consent checkbox; the newsletter block subscribes without double opt-in. Nothing is de-duplicated.                                                                                              |
| Cookie consent      | A cookie bar with "essentials only" and "accept", the choice kept 999 days, third-party embeds blocked until consent, and Google Analytics in consent mode.                                                                                                                    | Plausible is not gated (it is cookieless, so that is acceptable).                                                                                                                                                                                                                                                                                                                                                         |
| Analytics           | Google Analytics key, Plausible, visitor and page tracking, short links with UTM.                                                                                                                                                                                              | No e-commerce events or data layer.                                                                                                                                                                                                                                                                                                                                                                                       |
| Multi-language      | URL prefixes, browser-language redirect, translatable SEO fields.                                                                                                                                                                                                              | The social image is not translatable; the sitemap has no alternates.                                                                                                                                                                                                                                                                                                                                                      |
| Accessibility       | `<main>`, `aria-label` on the nav, alt-text tools, some focus styles.                                                                                                                                                                                                          | No skip-to-content link. The automatic text-colour contrast threshold is 2.9, below WCAG's 4.5. Lighthouse flags `role="article"` on `<form>` in the shop grid (21 nodes), unlabelled category radios, heading order, and demo blog images without alt.                                                                                                                                                                   |
| Product page / shop | Variants, wishlist, comparison, reviews, Merchant Center feed (`/gmc.xml`), buy-now, terms checkbox (inactive by default).                                                                                                                                                     | —                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Checkout            | Guest or account checkout; address form with optional company name and VAT (the "Show b2b fields" view). `base_vat` validates a DO RNC or cédula. Pricelists by country.                                                                                                       | **No way to ask for a tax-credit vs consumer invoice.** Taxes display **excluded** by default, even for a DO company. The summary row says "Taxes", not ITBIS. Nothing applies the RD$250,000 consumer rule.                                                                                                                                                                                                              |
| Payments for the DR | Wire transfer / bank deposit (`payment_custom`) with QR code.                                                                                                                                                                                                                  | No Dominican card acquirer (Azul, CardNET). PayPal's provider has no DOP. Stripe onboarding refuses DO companies. Only Razorpay's code lists DOP.                                                                                                                                                                                                                                                                         |
| DR localisation     | `l10n_do`: chart of accounts, ITBIS taxes (tax group "ITBIS"), the 10% legal tip ("Propina"), withholdings, fiscal positions.                                                                                                                                                  | No RNC/cédula identification types, and no NCF/e-CF; that is what our `l10n_do_ecf` adds.                                                                                                                                                                                                                                                                                                                                 |
| Themes              | `theme_default` only. Remote theme catalogue and AI configurator through `website.api.odoo.com`.                                                                                                                                                                               | No accessible, fast theme of our own.                                                                                                                                                                                                                                                                                                                                                                                     |

## A.2 Measured page weight and Lighthouse scores (default theme)

Mobile uses Lighthouse's default throttling; desktop uses `--preset=desktop`. Each
figure is the median of 3 runs. "Direct" means Odoo's own HTTP server with no reverse
proxy, so no compression. "Gzip" means through a measuring proxy that gzips text
responses (level 6), to model a normal nginx front.

| Page (mobile, direct) | Perf | A11y | Best pr. | SEO  | FCP s | LCP s | TBT ms | CLS       | Bytes   | Requests |
| --------------------- | ---- | ---- | -------- | ---- | ----- | ----- | ------ | --------- | ------- | -------- |
| `/` home              | 0.08 | 1.00 | 1.00     | 1.00 | 7.2   | 9.1   | 1,650  | **0.747** | 6.25 MB | 19       |
| `/shop`               | 0.35 | 0.95 | 1.00     | 0.85 | 8.2   | 12.3  | 806    | 0.126     | 7.08 MB | 46       |
| `/shop/<product>`     | 0.34 | 0.95 | 1.00     | 0.92 | 7.1   | 9.3   | 1,170  | 0.003     | 6.45 MB | 24       |
| `/blog/<post>`        | 0.42 | 0.84 | 1.00     | 0.92 | 9.1   | 10.8  | 570    | 0.002     | 6.58 MB | 24       |
| `/contactus`          | 0.37 | 0.98 | 1.00     | 1.00 | 7.2   | 9.7   | 935    | 0.000     | 6.33 MB | 20       |

| Page (desktop, direct) | Perf | A11y | SEO  | LCP s | TBT ms | CLS   |
| ---------------------- | ---- | ---- | ---- | ----- | ------ | ----- |
| `/` home               | 0.81 | 1.00 | 1.00 | 1.6   | 207    | 0.007 |
| `/shop`                | 0.73 | 0.95 | 0.85 | 2.9   | 104    | 0.079 |
| `/shop/<product>`      | 0.79 | 0.95 | 0.92 | 1.9   | 177    | 0.002 |
| `/blog/<post>`         | 0.83 | 0.86 | 0.92 | 2.1   | 124    | 0.002 |
| `/contactus`           | 0.73 | 0.87 | 0.92 | 2.0   | 258    | 0.008 |

| Page (mobile, gzip) | Perf     | A11y | SEO  | FCP s | LCP s   | TBT ms | CLS       | Bytes   | Image bytes |
| ------------------- | -------- | ---- | ---- | ----- | ------- | ------ | --------- | ------- | ----------- |
| `/` home            | 0.67     | 1.00 | 1.00 | 2.4   | 3.0     | 1,170  | 0.000     | 1.42 MB | —           |
| `/shop`             | **0.35** | 0.95 | 0.85 | 2.8   | **6.4** | 970    | **0.297** | 2.10 MB | 630 KiB     |
| `/shop/<product>`   | 0.59     | 0.95 | 0.92 | 2.4   | 4.5     | 1,010  | 0.003     | 1.60 MB | —           |
| `/blog/<post>`      | 0.66     | 0.84 | 0.92 | 2.4   | 4.2     | 654    | 0.002     | 1.74 MB | —           |
| `/contactus`        | 0.64     | 0.98 | 1.00 | 2.3   | 3.6     | 1,020  | 0.000     | 1.50 MB | —           |

Findings that shape phase 1:

- Compression alone takes the home page from 6.2 MB to 1.4 MB and from 0.08 to 0.67.
  Deployments must put a compressing reverse proxy in front of Odoo; this is a
  documentation item (R62).
- `/shop` stays at 0.35 even with compression. Its largest paint is a **lazy-loaded**
  product image fetched at 1024 px for a 183 px box (Lighthouse `lcp-lazy-loaded`
  fails). Phase 1 (`website_sale_seo`, R56–R59) fixes the loading order and sizes.
- The footer shifts as late content arrives:
  - on `/shop` behind gzip, CLS is 0.297;
  - on the home page without compression, it is 0.747, with the "powered by" badge image
    and web fonts among the shifting nodes.

  The cause is in the default layout. It is a theme matter (P3.1).

- Render-blocking CSS and the 4.3 MiB lazy JS bundle weigh on every page. They come from
  Community's asset design and are not changed in phase 1 (P2.6).

## A.3 OCA for 19.0 (surveyed 2026-11-30)

Surveyed: OCA/website 19.0 at `d8318b7`, OCA/e-commerce 19.0 at `1c2ab1b`,
OCA/website-cms 19.0 (infrastructure only), and OCA/website-themes 19.0 (empty; no OCA
theme exists after 13.0). There is no OCA Dominican localisation repository
(`OCA/l10n-dominican-republic` answers 404).

Merged on 19.0 and relevant:

| Module (repo, licence)                                                                                                     | What it gives                                                                                                                                                      | Use in this suite                                                                                    |
| -------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| `website_sale_require_legal` (e-commerce, AGPL-3)                                                                          | Optional terms checkbox on the address form, plus a record of acceptance (IP, browser, language) in the order's chatter when the payment-step terms box is active. | **Phase 1 dependency** of `l10n_do_ecf_website_sale` (R27).                                          |
| `website_sale_b2x_alt_price` (e-commerce, LGPL-3, Production/Stable)                                                       | Shows the other price (with or without taxes) under the main price.                                                                                                | **Phase 1, optional pin**, documented for shops that want to show the price without ITBIS too (R13). |
| `website_sale_tax_selection` (e-commerce, AGPL-3, Beta)                                                                    | Tax display chosen per customer in the backend.                                                                                                                    | Not used: its default overrides the website setting for every new partner.                           |
| `website_sale_vat_required` (e-commerce, AGPL-3)                                                                           | VAT always required on billing addresses.                                                                                                                          | Not used: DR consumers must not be forced to give an ID.                                             |
| `website_sale_charge_payment_fee` (e-commerce, AGPL-3)                                                                     | Adds a fee per payment method.                                                                                                                                     | Not recommended for DR consumer sales: Ley 358-05 Art. 87 forbids changing prices by payment method. |
| `website_google_tag_manager` (website, AGPL-3)                                                                             | Tag Manager container.                                                                                                                                             | Not in phase 1: it loads before consent (P2.4).                                                      |
| `website_cookiefirst` (website, AGPL-3)                                                                                    | CookieFirst banner.                                                                                                                                                | Not used: it changes Community's tracking script even when unconfigured.                             |
| `website_form_require_legal` (website, LGPL-3)                                                                             | Client-side terms checkbox for builder forms.                                                                                                                      | Not used: no server-side record; phase 1 has its own consent (R74).                                  |
| `website_sale_checkout_skip_payment`, `website_sale_quick_checkout`, `website_sale_cart_expire`, `website_sale_hide_price` | Checkout variants.                                                                                                                                                 | Not needed for phase 1.                                                                              |

Open 19.0 pull requests that later phases should build on rather than re-implement:

- OCA/website#1213, `website_blog_schema_org`: `BlogPosting` JSON-LD. Its JSON is not
  escaped for `</script>`; we would fix that upstream.
- OCA/website#1212, `website_blog_sitemap_lastmod`.
- OCA/website#1207 and #1154, `website_whatsapp`: a floating chat button. #1207 has URL
  bugs.
- OCA/website#1237, `website_altcha`: a self-hosted proof-of-work captcha.
- OCA/website#1244, `website_legal_page`.
- OCA/e-commerce#1338, `website_sale_tax_toggle`.
- OCA/e-commerce#1202, `website_sale_product_inquiry`: approved, but it posts with
  `csrf=False` and has no captcha.

  18.0-only modules worth migrating: `website_exclude_sitemap` (sitemap exclusions),
  `website_analytics_matomo`, `website_cookiebot` and `website_llms`.

## A.4 Features Odoo's public documentation describes that Community 19.0 does not ship

This list is from the public 19.0 user documentation (pages listed in the sources file),
compared with the modules present in Community 19.0. It describes features only, so we
know the gap; it says nothing about how they are built.

- **Import an existing website.** The documentation states that this needs an Enterprise
  subscription. It is a scraper that rebuilds an external site as editable pages.
- **AI-written text.** Meta titles and descriptions in the SEO dialog, and product
  descriptions. No AI module is in Community 19.0.
- **Carrier connectors with live rates and labels:** FedEx, UPS, DHL, USPS, bpost,
  Sendcloud, EasyPost, Shiprocket, Starshipit and Envia. Community ships Mondial Relay
  and manual delivery methods only.
- **Marketing apps the website feeds:** marketing automation and social-media marketing.
  We cover marketing automation through OCA `automation_oca` and our
  `automation_oca_mass_mailing`; phase 1 connects forms to it (R70–R72).
- The documentation also notes that Tag Manager data layers are not managed in any
  edition, so that is a gap for everyone (P2.4).

---

# Part B. Phase 1

## B.0 Shape of phase 1

Phase 1 is four modules of our own, all LGPL-3, plus OCA pins. Each module can be built
by its own implementation session. The R-number ranges are:

| Module                                                                             | Depends on                                                      | Requirements |
| ---------------------------------------------------------------------------------- | --------------------------------------------------------------- | ------------ |
| `l10n_do_ecf_website_sale`: DR checkout                                            | `website_sale`, `l10n_do_ecf`, OCA `website_sale_require_legal` | R10–R34      |
| `website_seo_structured_data`: business data for search engines                    | `website`                                                       | R40–R49      |
| `website_sale_seo`: shop structured data, sitemap dates, image loading and caching | `website_sale`, `website_seo_structured_data`                   | R50–R64      |
| `website_crm_lead_capture`: tagged, attributed, consented leads                    | `website_crm`, `mass_mailing`                                   | R70–R84      |

The modules can ship in any order. `website_sale_seo` needs
`website_seo_structured_data`. None of them changes Community's behaviour for websites
they do not apply to, apart from what each R-number says.

- **R1.** The distribution pins OCA `website_sale_require_legal` from OCA/e-commerce
  19.0 (commit `1c2ab1b604e24d2b79d8f71e1e906e5ae4d93793` or later) as a dependency of
  `l10n_do_ecf_website_sale`. It is AGPL-3, used as a module dependency only (no code
  copied), as `standards/licences.md` allows. `website_sale_b2x_alt_price` from the same
  repository is listed as optional in that module's USAGE.md.
- **R2.** Each phase-1 module ships Spanish translations (`i18n/es.po`) for all its
  user-visible strings, with English as the source language. User-visible strings in
  this spec are given in English; the Spanish in brackets is the intended translation.
  Wording is ours (our design).

## B.1 `l10n_do_ecf_website_sale`: a checkout that works for Dominican tax rules

Sources: Ley 358-05 Arts. 45, 46, 62 and 87; the `l10n_do_ecf` spec, R7, R9, R58 and
R78; Community's `l10n_ar_website_sale` (the pattern for a country default on tax
display) and `l10n_tw_edi_ecpay_website_sale` (the pattern for an extra checkout step).

### Prices and ITBIS

- **R10.** On a DO website, "Display prices" (`show_line_subtotals_tax_selection`)
  defaults to **tax included**. The default is computed from the company's fiscal
  country, as `l10n_ar_website_sale` does for Argentina. It applies when the module is
  installed and when a website is created or its company changes. The user may still
  switch to tax excluded. Reason: Ley 358-05 Arts. 45 and 46 require the offered price
  to include sales taxes, or else to warn clearly that they are not included.
- **R11.** If a DO website is set to tax excluded, a notice "Prices do not include
  ITBIS." [_Precios no incluyen ITBIS._] is shown in three places: once under the price
  on the product page, once above the product grid on `/shop`, and next to the subtotal
  in the cart. With tax included, no notice is shown.
- **R12.** On a DO website, the cart, the checkout summary, the confirmation page and
  the portal order page replace Community's single "Taxes" row with **one row per tax
  group** present on the order. Each row shows the tax group's name (for example "ITBIS"
  or "Propina") and that group's amount, using the same tax totals Community computes
  for the order. An order with no tax shows one row "ITBIS" with 0.00. The total row is
  unchanged.
- **R13.** USAGE.md documents `website_sale_b2x_alt_price` (R1) as the way to also show
  the price without ITBIS. The module itself does not depend on it.
- **R14.** In Website settings, a DO website whose default pricelist currency is not DOP
  shows a warning: "Dominican law requires prices in pesos (RD$). This website's prices
  are in USD." The currency name follows the actual currency. Nothing is blocked.
  Reason: Ley 358-05 Art. 87; see Q3 on foreign-currency shops.

### Asking for the fiscal receipt

- **R15.** Each e-CF website gets an extra checkout step, "Fiscal receipt" [_Comprobante
  fiscal_]. It is a `website.checkout.step` with sequence 400 (after the address step at
  250, before extra info at 500 and payment at 999), at route `/shop/fiscal_receipt`
  (our design). The step is shown only when the order's billing address country is DO.
  For other billing countries it is skipped, the order's receipt kind stays empty, and
  `l10n_do_ecf` R7 decides the type (foreign buyer → 46 or 32). On websites that are not
  e-CF websites, the step is not part of the checkout and the route answers 404.
- **R16.** The step offers two choices:
  - "Consumer invoice (e-CF 32)" [_Factura de consumo (e-CF 32)_];
  - "Tax credit invoice (e-CF 31), for businesses and taxpayers who deduct ITBIS"
    [_Factura de crédito fiscal (e-CF 31), para empresas y contribuyentes que deducen
    ITBIS_].

  The tax credit choice is pre-selected when the billing address's commercial partner
  has a valid buyer ID and its `l10n_do_ecf` fiscal category is "taxpayer". Otherwise
  the consumer choice is pre-selected. A kind already chosen on this order is
  pre-selected instead.

- **R17.** With **tax credit** chosen, the step asks for:
  - "RNC or cédula" [_RNC o cédula_] (required);
  - "Legal name" [_Razón social_] (required, 1 to 150 characters, which is the e-CF
    `RazonSocialComprador` limit).

  The ID field accepts digits, spaces and dashes; the module keeps the digits only.
  Unless R19 case 1 applies, both fields are prefilled from the billing address: the
  commercial partner's `vat`, and the billing company name if set, otherwise the
  commercial partner's name. An ID that is not a valid buyer ID shows "Enter a valid RNC
  (9 digits) or cédula (11 digits)." [_Introduzca un RNC (9 dígitos) o cédula (11
  dígitos) válido._], and the customer stays on the step.

- **R18.** With **consumer** chosen:
  - Below the consumer threshold, the step asks for nothing more.
  - At or above it, the step asks for "Cédula or RNC" and "Full name or legal name",
    both required, with the note "Purchases of RD$250,000.00 or more need the buyer's
    name and ID." [_Las compras de RD$250,000.00 o más requieren el nombre y la
    identificación del comprador._]. Validation is as in R17.

  The comparison uses the order's `amount_total` converted to DOP at the company's rate
  for the order date when the order currency is not DOP.

- **R19.** When tax credit is confirmed, the module makes sure the order's invoice
  address has a commercial partner carrying the buyer ID and legal name. Let C be the
  commercial partner of `partner_invoice_id`.
  1. If C's `vat` (digits only) equals the entered ID, C is used unchanged. The
     legal-name field shows C's name read-only, with the hint "To change it, contact
     us." [_Para cambiarla, contáctenos._].
  2. Otherwise the module creates a new company partner F with:
     - `is_company` true, name = the legal name, `vat` = the ID, fiscal category
       "taxpayer";
     - street, street2, city, state, zip, country, email and phone copied from the
       current billing address;
     - the website's company.

     It sets the order's `partner_invoice_id` to F. If the order's `partner_id` has no
     parent and no posted invoices, its parent is set to F, so the buyer sees F's
     invoices in the portal.

  3. The module **never** searches existing partners by RNC to attach the order to them.
     That would let a visitor bill another customer's record (our design, security). Two
     guests who give the same RNC therefore create two partners; salespeople merge them
     with Community's merge tool.

- **R20.** When consumer is confirmed at or above the threshold, the module writes the
  ID to the commercial partner C of the invoice address, but only if C has no valid
  buyer ID. In the same write it sets C's `l10n_do_ecf` fiscal category to "final
  consumer", so that `l10n_do_ecf` R78 does not reclassify the buyer as a taxpayer. If C
  already has a valid buyer ID, the step shows it read-only and uses it. The name
  entered replaces C's name only when C has no posted invoices; otherwise C's name is
  shown read-only.
- **R21.** The order stores:
  - the receipt kind (`31` or `32`);
  - the buyer ID and legal name as confirmed, a snapshot used for display and audit;
  - the invoice address the step produced.
- **R22.** The order must be re-validated before payment. When the customer opens the
  payment step, and again when a payment transaction is created
  (`/shop/payment/transaction/<order_id>`), the module checks the order. If any of these
  is true, the customer is sent back to the fiscal receipt step with the message "Please
  confirm your fiscal receipt details again." [_Confirme otra vez los datos del
  comprobante fiscal._], and no transaction is created:
  1. the order is on an e-CF website with a DO billing country and no receipt kind;
  2. `partner_invoice_id` differs from the one the step produced;
  3. the kind is 32, the total is now at or above the threshold, and no buyer ID was
     confirmed.
- **R23.** Customer invoices created from an order with a receipt kind, in a company
  with e-CF active, get the matching document type: `31` → E31, `32` → E32
  (`l10n_latam_document_type_id`). This replaces `l10n_do_ecf`'s default from R7 for
  those invoices only. It applies to every customer invoice created from the order,
  including down payments. Credit notes keep type 34 (`l10n_do_ecf` R8). A user may
  still change the type on the draft invoice, as `l10n_do_ecf` R7 allows. An order with
  no kind is unchanged (`l10n_do_ecf` R7 default).
- **R24.** In the backend, the sale order form shows, on its "Other info" tab:
  - "Fiscal receipt" (empty, "Tax credit invoice (31)" or "Consumer invoice (32)");
  - the confirmed buyer ID and legal name, read-only.

  Salespeople may change "Fiscal receipt" while the order has no posted invoice.

- **R25.** The order confirmation page, the order confirmation email and the portal
  order page show one line about the receipt:
  - "Fiscal receipt: tax credit invoice (e-CF 31) for RNC 130000001, Ferretería Ejemplo
    SRL";
  - or "Fiscal receipt: consumer invoice (e-CF 32)", with ", for cédula …, …" when a
    buyer ID was confirmed.

  The ID is shown as entered digits. The line says "RNC" for 9 digits and "cédula"
  for 11.

- **R26.** Orders created in the backend, by POS, or on websites that are not e-CF
  websites are not affected by R15–R25.

### Terms and the payment step

- **R27.** On install, and when a DO website is created, the module activates
  Community's payment-step terms checkbox (`website_sale.accept_terms_and_conditions`)
  for each DO website. Payment buttons then stay disabled until it is ticked. OCA
  `website_sale_require_legal` records the acceptance in the order's chatter. The user
  may turn the checkbox off in the editor; the module does not turn it back on except on
  install. Reason: card acquirers in the DR require a terms checkbox at checkout (Azul's
  e-commerce guide, "Requerimientos para el sitio web").
- **R28.** The checkout summary shows the delivery cost and the total with ITBIS before
  the customer pays, as Community already does. A test guards this (Ley 358-05 Art. 62
  a).

### Data and access

- **R29.** The new order fields are writable by salespeople
  (`sales_team.group_sale_salesman`) and readable by portal users for their own orders.
  The public user may write them only through the step's controller, which works on the
  current website order (Community's `request.cart`). Order ids posted by the browser
  are never trusted.
- **R30.** Partners created by R19 are created with `sudo()` and follow Community's
  rules for website-created partners (`website_id` and `company_id` set as for a
  checkout partner).
- **R31.** The step is reachable only with a non-empty cart that has passed the address
  step. Otherwise it redirects to `/shop/cart` or `/shop/checkout`, as Community's other
  steps do.
- **R32.** The step and its messages are in the visitor's language. Spanish strings come
  from `i18n/es.po` (R2); website languages `es_DO`, `es_419` and `es_ES` all use them.
- **R33.** README/USAGE explains three things:
  - setting the website to tax included;
  - configuring a wire-transfer provider (`payment_custom`) with Dominican bank
    accounts;
  - turning on `website_sale_b2x_alt_price` if wanted.
- **R34.** The module adds no payment provider (see P2.1).

## B.2 `website_seo_structured_data`: business data for search engines

Sources: schema.org; Google Search Central's structured-data guides for Organization,
LocalBusiness and merchant return policy (descriptions of the expected properties).

- **R40.** Website settings gain a section "Business details for search engines" [_Datos
  del negocio para buscadores_], per website, with:
  - **Business type**, one of: Organization (default), OnlineStore, LocalBusiness,
    Store, Restaurant, ProfessionalService, HomeAndConstructionBusiness, AutoRepair,
    BeautySalon, MedicalClinic, Dentist, LegalService, RealEstateAgent, TravelAgency,
    LodgingBusiness. These are schema.org type names (our design for the list).
  - **Opening hours**: lines of day of week (Monday to Sunday), opens (HH:MM) and closes
    (HH:MM). There may be several lines per day. Opens must be earlier than closes;
    otherwise the line is refused with "Closing time must be after opening time."
  - **Price range**: free text, at most 30 characters, for example "RD$$". Shown only
    for the local types.
  - **Returns**, one of:
    - not stated (default);
    - "Returns accepted within N days" (N = 1 to 365);
    - "No returns";
    - "Returns accepted at any time".

    The first option also needs **Return shipping**: "Free" or "Paid by the customer".

  Name, address, phone, email, logo, tax ID and social links are not new fields; they
  come from the website and its company (R41).

- **R41.** The home page (`/` and the website's homepage URL, in every language) carries
  one structured-data block whose `@type` is the business type, with:
  - `name`: company name;
  - `url`: absolute home URL in the page's language (the canonical URL of the home
    page);
  - `logo` and `image`: absolute URL of the website logo, only if a logo is set;
  - `telephone`: company phone, only if set;
  - `email`: company email, only if set;
  - `address`: a `PostalAddress` from the company, with `streetAddress` (street and
    street2 joined by ", "), `addressLocality` (city), `addressRegion` (state name),
    `postalCode` (zip) and `addressCountry` (ISO 3166-1 alpha-2 code). Only fields that
    are set appear; there is no `address` at all if the company has no street and no
    city;
  - `taxID`: the company's `vat`, digits only for DO companies;
  - `sameAs`: the website's non-empty social links (X, Facebook, GitHub, LinkedIn,
    YouTube, Instagram, TikTok, Discord), in that order.

  For a LocalBusiness type, these are added:
  - `openingHoursSpecification`: one entry per distinct (opens, closes) pair, listing
    its days as full schema.org day URLs (`https://schema.org/Monday`…), times as
    `HH:MM`;
  - `priceRange`, if set;
  - `geo` (`GeoCoordinates`, latitude and longitude as JSON numbers rounded to 6
    decimals), when the company partner's `partner_latitude` and `partner_longitude` are
    both non-zero.

  When returns are stated, `hasMerchantReturnPolicy` is added, a `MerchantReturnPolicy`
  with:
  - `applicableCountry`: the company's country code;
  - `returnPolicyCategory`: `https://schema.org/MerchantReturnFiniteReturnWindow`,
    `…MerchantReturnNotPermitted` or `…MerchantReturnUnlimitedWindow`;
  - `merchantReturnDays`, for a finite window;
  - `returnFees`: `https://schema.org/FreeReturn` or
    `…ReturnFeesCustomerResponsibility`, when given.

- **R42.** The home page also carries a `WebSite` block with `name` (the website's name)
  and `url` (as in R41). It has no search action (our design).
- **R43.** Other pages get no block from this module.
- **R44.** Properties without a value are left out. The module never writes empty
  strings, `null` or empty lists.
- **R45.** Each block is serialised with Community's `json_scriptsafe` (as
  `website_sale` does). A company name such as
  `Tienda "Ñ" & Co </script><script>x()</script>` therefore appears in the page with
  `<`, `>` and `&` escaped as `\u003c`, `\u003e` and `\u0026` (what Community's
  `json_scriptsafe` writes), and the page has exactly as many `<script` tags as without
  the block plus one per block.
- **R46.** Every website uses its own settings and its own company's data.
- **R47.** Blocks are rendered in the `<head>` and are present in the HTML sent by the
  server, not added by JavaScript.
- **R48.** Settings, opening hours and returns are editable by website designers
  (`website.group_website_designer`) and readable by everyone. The public user reads
  them through the rendering only.
- **R49.** README lists the types and explains that Google's Rich Results Test can be
  used to check the output.

## B.3 `website_sale_seo`: shop data, sitemap dates, image loading and caching

Sources: measured baseline (A.2); Community `website_sale` and `web` code; Google's
merchant-listing guide; the HTML `loading`, `fetchpriority`, `srcset` and `sizes` image
attributes (WHATWG HTML).

### Structured data on the shop

- **R50.** The module removes `website_sale`'s minimal `Organization` block that is
  rendered on every page (`website_sale.website_sale_layout`). The home-page block of
  R41 replaces it.
- **R51.** In the `Product` JSON-LD of a product page, and in each `hasVariant` entry of
  a `ProductGroup`, the `Offer` gains:
  - `url`: absolute URL of that product or variant page;
  - `itemCondition`: from a new website setting "Item condition" (New, default; Used;
    Refurbished), as `https://schema.org/NewCondition`, `UsedCondition` or
    `RefurbishedCondition`;
  - `availability`, when no other module set it: `https://schema.org/InStock` when the
    product can be added to the cart (`_is_add_to_cart_allowed()`), otherwise
    `https://schema.org/OutOfStock`. A value set by `website_sale_stock` is kept;
  - `priceValidUntil`: when the price comes from a pricelist rule with an end date, that
    date as `YYYY-MM-DD`. Otherwise the property is left out.
- **R52.** When the offered price is 0, the `offers` property is left out. If the
  product then has neither `offers` nor `aggregateRating`, no `Product`/`ProductGroup`
  block is rendered; the `BreadcrumbList` stays. Reason: a zero-price offer is invalid
  for merchant listings.
- **R53.** The offered price follows the website's tax display, as in Community. On a DO
  website set to tax included it includes ITBIS. This is not a change; a test guards it.

### Sitemap

- **R54.** Product URLs in `/sitemap.xml` carry `<lastmod>`: the date (UTC,
  `YYYY-MM-DD`) of the most recent of the product template's `write_date` and the
  `write_date` of its published variants. Category URLs carry the category's
  `write_date` date.
- **R55.** The sitemap leaves out `/website/info` and the blog feeds
  (`/blog/<blog>/feed`) (our design: they are not HTML pages). Other entries are
  unchanged. The sitemap cache (12 h) is not changed; see P2.2 for configurable
  exclusions.

### Image loading

- **R56.** On `/shop` and category pages in grid layout:
  - the first N product images in page order have `loading="eager"`; N is the website
    setting "Images loaded first", default 4, range 0 to 12;
  - the first image also has `fetchpriority="high"`;
  - all other product images keep `loading="lazy"`.
- **R57.** On the product page, the first image of the main carousel has
  `loading="eager"` and `fetchpriority="high"`. The other carousel images and the
  thumbnails stay lazy.
- **R58.** The website logo in the header has `loading="eager"`. The logo in the footer
  stays lazy.
- **R59.** In the shop grid, each product image:
  - has `src` pointing to the `image_512` field (instead of `image_1024`);
  - has a `srcset` of `image_256` 256w, `image_512` 512w and `image_1024` 1024w, using
    the same `unique` value as `src`;
  - has `sizes="(min-width: 992px) calc(100vw * X / P), 50vw"`, where P is the website's
    products per row (`shop_ppr`) and X is the product's grid width (`website_size_x`, 1
    to 4, capped at P).

  List layout and the product page keep their current image URLs (our design: the
  product page shows the image at up to 1024 px).

### Caching

- **R60.** `/web/image` responses are sent with
  `Cache-Control: public, max-age=31536000, immutable` when all of these hold:
  1. the URL has a `unique` value;
  2. the visitor is the website's public user;
  3. the field is an image field (`image_1920`, `image_1024`, `image_512`, `image_256`
     or `image_128`) of a published record of `product.template`, `product.product` (its
     template published), `product.image` (its template or variant published) or
     `product.public.category` (on the current website), or the `logo` or `favicon` of
     the current `website`.

  All other responses keep Community's headers. Note that Community already sends
  `public` for `/web/image` URLs carrying an `access_token`.

- **R61.** R60 never makes a response public for an unpublished record, for a logged-in
  user, or for a record of another website. Those responses stay `private`.

### Measurement

- **R62.** README has a section "Checking speed". It gives the command to run Lighthouse
  against a test database, and the baseline table of Part A.2, so that a shop can
  compare. This is documentation only.
- **R63.** The module changes no Community asset bundle, theme variable or font setting.
- **R64.** None of R56–R61 applies in edit mode: when the website editor is open, images
  keep Community's attributes.

## B.4 `website_crm_lead_capture`: leads that can be routed, attributed and followed up

Sources: Community `website`, `website_crm`, `utm` and `mass_mailing`; OCA
`automation_oca` (its automations select records with a domain); our
`automation_oca_mass_mailing` spec.

### Tags and source per form

- **R70.** In the website editor, a form whose action is "Create an opportunity"
  (`crm.lead`) gets three options:
  - "Lead tags" [_Etiquetas del cliente potencial_]: CRM tags, several allowed;
  - "Lead source" [_Origen_]: one UTM source;
  - "Lead campaign" [_Campaña_]: one UTM campaign.

  The chosen values are saved in the form as hidden fields. They are protected by
  Community's form signature: `website._get_website_form_signature_fields('crm.lead')`
  returns `tag_ids`, `source_id` and `campaign_id`. A submission whose signed values
  were altered is refused by Community's existing check, and no lead is created.

- **R71.** A lead created from such a form gets the form's tags. It gets the form's
  source and campaign only when R72 gives none, so the visitor's real traffic source
  wins. The medium stays Community's "website" unless R72 gives one.
- **R72.** UTM values have this precedence:
  1. Community's UTM cookies, when the visitor accepted optional cookies;
  2. otherwise, `utm_source`, `utm_medium` and `utm_campaign` from the URL of the page
     where the form was submitted. The form's script copies them into the submission at
     submit time and stores nothing in the browser (no cookie, no local storage), so
     consent is not needed.

  The server matches each value to an existing UTM record by name (case-insensitive,
  trimmed). It never creates UTM records from visitor input. Values with no match are
  appended to the lead description as one line, "Landing page UTM: source=…, medium=…,
  campaign=…", with values cut to 64 characters.

- **R73.** The lead stores the path of the page where the form was submitted, without
  its query string, in a new field "Form page" [_Página del formulario_], for example
  `/contactus` or `/es/cotizacion`. It comes from a hidden field filled by the form's
  script, and falls back to the `Referer` path when that field is missing.

### Marketing consent

- **R74.** The form option "Ask for marketing consent" [_Pedir consentimiento de
  marketing_] has a mailing list setting. It adds a checkbox that is **not** required
  and **never** pre-ticked, with the editable label "Send me news and offers by email. I
  can unsubscribe at any time." [_Quiero recibir noticias y ofertas por correo. Puedo
  darme de baja cuando quiera._].
- **R75.** When the box is ticked and the email is valid (Community's `email_normalize`
  returns a value):
  - the module finds the `mailing.contact` with that normalised email (the oldest if
    several), or creates one with the lead's contact name and email;
  - it subscribes that contact to the list (`opt_out` false), re-subscribing it if it
    had opted out of that list;
  - the lead records:
    - "Marketing consent" = yes;
    - "Consent date" (UTC);
    - "Consent list";
    - "Consent text": the label exactly as shown to the visitor, in the visitor's
      language. It comes from the submission, and the server accepts it only if it
      equals one of the label's saved translations; otherwise it stores the saved label
      in the website's default language.
  - a note in the lead's chatter states the same facts.

  If the email is on Community's blacklist (`mail.blacklist`), the module subscribes the
  contact but does not remove the blacklist entry, and the chatter note says so.

- **R76.** When the box is not ticked, nothing changes in mailing contacts or lists, and
  the lead's "Marketing consent" is no.
- **R77.** These fields are read-only in the lead form and visible to salespeople:
  "Marketing consent", "Consent date", "Consent list", "Consent text" and "Form page".

### Spam

- **R78.** Every form built with the website form builder (`/website/form/<model>`, any
  model) gets a honeypot field. It is a text input named `website_url_extra`, hidden off
  screen with CSS, with `tabindex="-1"`, `autocomplete="off"` and `aria-hidden="true"`
  on its wrapper. The name is ours.
- **R79.** A submission with a non-empty honeypot creates no record and sends no email.
  It gets an answer that the form's script treats as success, so the visitor (or bot)
  sees the form's normal success behaviour. Community's script checks for a non-empty
  `id` in the JSON answer (`s_website_form/form.js:410`); the `id` given refers to no
  record (our design). The server logs one INFO line with the model and form page,
  without the field values.
- **R80.** Honeypot checks run before captcha checks and do not replace them (reCAPTCHA
  and Turnstile keep working).

### Follow-up campaigns

- **R81.** The module adds no automation engine. A lead from a tagged form is ready for
  an OCA `automation_oca` automation on `crm.lead` whose domain selects the tag, for
  example `[("tag_ids.name", "=", "Web: quote")]`. That automation sends the follow-up
  emails through our `automation_oca_mass_mailing`. USAGE.md gives this recipe step by
  step.
- **R82.** Leads keep their consent fields, tags, source, campaign and form page when
  converted to an opportunity or merged. On merge, the merged lead keeps "Marketing
  consent" yes if any merged lead had it, with the earliest consent date and that lead's
  list and text.

### Access and limits

- **R83.** Option values are editable by website designers. Lead fields follow CRM
  access. Public visitors create leads only through Community's form route.
- **R84.** The module does not change the newsletter block (`website_mass_mailing`) or
  livechat. Double opt-in is P2.3.

## Data

All names are suggestions for the implementation; behaviour is what the R-numbers say.

**`l10n_do_ecf_website_sale`**

- `sale.order`:
  - receipt kind: selection `31` / `32`, empty by default;
  - confirmed buyer ID: char, digits;
  - confirmed legal name: char, max 150;
  - invoice address produced by the step: many2one `res.partner`, technical, for R22.
- `website.checkout.step`: one record, the fiscal receipt step (R15).
- `website`: no new stored field. R10 extends the compute of
  `show_line_subtotals_tax_selection`.
- Templates: the step page; per-tax-group rows (R12); the receipt line on the
  confirmation, email and portal pages (R25); the "not included" notices (R11).

**`website_seo_structured_data`**

- `website`:
  - business type: selection;
  - price range: char 30;
  - return policy: selection none / finite / not permitted / unlimited;
  - return days: integer;
  - return fees: selection free / customer.
- New model "business opening hours line": website, day of week (0–6), opens (float
  hours), closes (float hours), sequence.

**`website_sale_seo`**

- `website`:
  - item condition: selection new / used / refurbished, default new;
  - images loaded first: integer, default 4.

**`website_crm_lead_capture`**

- `crm.lead`:
  - marketing consent: boolean;
  - consent date: datetime;
  - consent list: many2one `mailing.list`;
  - consent text: char 500;
  - form page: char 512.
- `crm.lead` is added to the form-signature fields (R70), and `tag_ids`, `source_id`,
  `campaign_id` to its form whitelist.
- No change to `mailing.contact` or `mailing.subscription` models; Community's records
  are used.

## Acceptance tests

Data used throughout. All of it is fictional. The IDs are checksum-valid numbers
generated for these tests; the RNC 130000001 and the cédula 40299999991 pass
`base_vat`'s check for DO.

- **Company DO:** "Ejemplo Comercial SRL"; country Dominican Republic; chart `l10n_do`;
  currency DOP; `vat` 130000001; phone +1 809 555 0100; email ventas@ejemplo.test;
  street "Calle Ficticia 10"; city "Santo Domingo"; state "Distrito Nacional"; e-CF
  active (test environment, as in the `l10n_do_ecf` tests); a sale journal using
  documents.
- **Website W1:** belongs to Company DO; name "Tienda Ejemplo"; languages en_US and
  es_DO; logo set.
- **Products:**
  - P1 "Silla Ejemplo", list price 1,000.00 DOP, 18% ITBIS sale tax (`l10n_do`
    `tax_18_sale`), published, internal reference `SE-1`;
  - P2 "Mesa Grande", 300,000.00 DOP, 18% ITBIS, published;
  - P3 "Consulta", service, 0.00 DOP, published.
- **Company US:** "Example Inc", United States, website W2.

### `l10n_do_ecf_website_sale`

1. **(R10)** Install the module with W1 existing. W1's tax display is "tax included".
   W2's is unchanged ("tax excluded"). Create website W3 for Company DO: it is tax
   included. Set W1 to tax excluded and save: it stays tax excluded.
2. **(R10, R53)** As a public visitor on W1, open P1's page: the shown price is
   RD$1,180.00. The Product JSON-LD `offers.price` is 1180.0 and `priceCurrency` "DOP".
3. **(R11)** Set W1 to tax excluded. P1's page shows "Prices do not include ITBIS." once
   under the price, `/shop` shows it once above the grid, and the cart shows it next to
   the subtotal. Set W1 back to tax included: none of the three is present.
4. **(R12, R28)** Cart on W1 with 2 × P1 and a delivery method "Mensajería" at a fixed
   RD$200.00 with no tax. On the payment step, the summary has a row "ITBIS" with
   360.00, a delivery row with 200.00, and Total 2,560.00, and no row named "Taxes". Add
   a product taxed only by `tax_tip_sale` (10% Propina) with price 100.00 (tax excluded
   in its price): there is also a row "Propina" with 10.00, and the total is 2,670.00.
5. **(R14)** Change W1's pricelist currency to USD: Website settings show the warning
   naming USD. With DOP, there is no warning.
6. **(R15, R16, R31)** Guest on W1 puts P1 in the cart and fills the address step with
   Ana Prueba, ana@cliente.test, Santo Domingo, country DO.
   - The next step is `/shop/fiscal_receipt` with "Consumer invoice (e-CF 32)" selected.
   - Opening `/shop/fiscal_receipt` with an empty cart redirects to `/shop/cart`.
   - With a cart but no address yet, it redirects to `/shop/checkout`.
7. **(R15)** The same flow with billing country United States: the step is skipped (the
   address step leads to payment), and the confirmed order has no receipt kind.
8. **(R15, R26)** Turn e-CF off for Company DO: `/shop/fiscal_receipt` answers 404, and
   the checkout has no such step.
9. **(R17)** On the step, choose tax credit and enter:
   - ID "1-30-00000-1" and legal name "Ferretería Ejemplo SRL": accepted; the order
     stores `130000001`.
   - ID "130000002": refused with "Enter a valid RNC (9 digits) or cédula (11 digits).",
     and the customer stays on the step.
   - ID "4029999999-1": accepted as `40299999991`.
   - Legal name empty: refused.
   - Legal name of 151 characters: refused.
10. **(R19 case 2, R21, R23)** Guest Ana (new partner, no parent) chooses tax credit
    with 130000001 / "Ferretería Ejemplo SRL" and pays with the demo provider.
    - A new company partner "Ferretería Ejemplo SRL" exists with `vat` 130000001, fiscal
      category taxpayer, and Ana's address.
    - The order's invoice address is that company, and Ana's partner has it as parent.
    - Confirming the order and creating its invoice gives a draft invoice with document
      type E31 whose commercial partner has `vat` 130000001.
11. **(R19 case 1)** A portal user whose company "Cliente Fijo SRL" has `vat` 130000001
    and category taxpayer checks out on W1.
    - Tax credit is pre-selected, the ID is prefilled with 130000001, and the legal name
      is shown read-only as "Cliente Fijo SRL".
    - Confirming creates no partner, and the invoice address's commercial partner is
      "Cliente Fijo SRL".
12. **(R19.3)** A second guest enters 130000001 / "Otra Empresa SRL": a new partner
    "Otra Empresa SRL" is created. "Ferretería Ejemplo SRL" and "Cliente Fijo SRL" are
    unchanged, and the order is not linked to either.
13. **(R18, R20, R23)** Guest Luis Prueba (no ID) puts 1 × P2 (RD$354,000.00 with ITBIS)
    in the cart and keeps the consumer choice.
    - The step requires "Cédula or RNC" and a name, showing the RD$250,000.00 note.
    - Entering 40299999991 / "Luis Prueba" saves it.
    - Luis's partner has `vat` 40299999991 and fiscal category **final consumer**.
    - The invoice from the order has type E32.
14. **(R18)** Guest with 1 × P1 (RD$1,180.00), consumer: no ID fields are shown, and
    continuing to payment works.
15. **(R18)** W1 with pricelist in USD at the rate 1 USD = 60 DOP: an order totalling
    USD 4,200.00 (DOP 252,000.00) requires the ID. USD 4,100.00 (DOP 246,000.00) does
    not.
16. **(R22)** After test 10's step, the customer goes back to the address step and picks
    another billing address.
    - Opening `/shop/payment` redirects to `/shop/fiscal_receipt` with "Please confirm
      your fiscal receipt details again."
    - Calling `/shop/payment/transaction/<order_id>` directly creates no transaction and
      returns the redirect.
17. **(R22)** Consumer order of 1 × P1 confirmed on the step. The customer then raises
    the quantity to 250 (RD$295,000.00) from the cart and goes to payment: they are sent
    back to the step, which now asks for the ID.
18. **(R23)** From test 10's order, create a down-payment invoice of 10%: its type is
    E31. Reverse the final invoice: the credit note's type is 34.
19. **(R24)** In the backend, the order from test 10 shows "Fiscal receipt: Tax credit
    invoice (31)", 130000001 and "Ferretería Ejemplo SRL". A salesperson changes it to
    32 before invoicing: the next invoice is E32. After an invoice is posted, the field
    is read-only.
20. **(R25)** The confirmation page and the confirmation email of test 10 contain
    "Fiscal receipt: tax credit invoice (e-CF 31) for RNC 130000001, Ferretería Ejemplo
    SRL". For test 13 they contain "Fiscal receipt: consumer invoice (e-CF 32), for
    cédula 40299999991, Luis Prueba". The es_DO versions use the Spanish strings.
21. **(R26)** A quotation for P1 created in the backend for a partner with `vat`
    130000001 has no receipt kind. Its invoice gets E31 from `l10n_do_ecf` R7,
    unchanged.
22. **(R27)** After install, W1's payment page has the terms checkbox and the pay button
    is disabled until it is ticked. Paying with it ticked adds the OCA acceptance note
    to the order chatter. W2 has no checkbox from this module.
23. **(R29)** As a public visitor, posting to the step's controller with another order's
    id in the payload changes only the visitor's own cart; the other order is unchanged.
24. **Tour.** An `HttpCase` browser tour runs test 10 end to end through the UI on W1 in
    es_DO, with labels checked in Spanish ("Comprobante fiscal", "Factura de crédito
    fiscal (e-CF 31)…").

### `website_seo_structured_data`

25. **(R40)** Add the opening-hours line Monday 18:00–09:00: refused with "Closing time
    must be after opening time." A price range of 31 characters is refused.
26. **(R41, R44)** W1 settings:
    - business type Store;
    - opening hours Monday to Friday 08:00–18:00 and Saturday 09:00–13:00;
    - price range "RD$$";
    - returns within 30 days, paid by the customer;
    - company partner latitude 18.4861 and longitude -69.9312;
    - social links Facebook `https://facebook.com/ejemplo` and Instagram
      `https://instagram.com/ejemplo`, the others empty.

    The home page `<head>` has exactly one block with `"@type": "Store"` whose parsed
    JSON contains:
    - `name` "Ejemplo Comercial SRL";
    - `url` the absolute home URL;
    - `logo` and `image` the absolute logo URL;
    - `telephone` "+1 809 555 0100" and `email` "ventas@ejemplo.test";
    - `address` with `streetAddress` "Calle Ficticia 10", `addressLocality` "Santo
      Domingo", `addressRegion` "Distrito Nacional", `addressCountry` "DO" and no
      `postalCode`;
    - `taxID` "130000001";
    - `sameAs` [facebook, instagram];
    - `openingHoursSpecification` of two entries, Mon–Fri `08:00`–`18:00` and Sat
      `09:00`–`13:00`;
    - `priceRange` "RD$$";
    - `geo` latitude 18.4861 and longitude -69.9312;
    - `hasMerchantReturnPolicy` with `applicableCountry` "DO", category
      `https://schema.org/MerchantReturnFiniteReturnWindow`, `merchantReturnDays` 30 and
      `returnFees` `https://schema.org/ReturnFeesCustomerResponsibility`.

27. **(R41)** With business type Organization, the block has no
    `openingHoursSpecification`, `priceRange` or `geo`, even if they are set.
28. **(R42)** The home page has one `WebSite` block with `name` "Tienda Ejemplo" and
    `url` equal to the home page's canonical URL. On the es_DO home page (URL prefixed
    with es_DO's `url_code`), `url` is that page's canonical URL, which includes the
    prefix.
29. **(R43)** `/contactus` has no block from this module.
30. **(R45)** Company name `Tienda "Ñ" & Co </script><script>x()</script>`: the HTML of
    the home page contains `\u003c/script\u003e` and not the raw `x()</script>`, the
    block parses as JSON with the exact name, and the number of `<script` tags in the
    page is the same as with a plain name.
31. **(R46)** W2 (Company US, type Organization, no hours) shows Example Inc's data
    only.

### `website_sale_seo`

32. **(R50)** With both modules installed, `/shop` contains no `"@type": "Organization"`
    block, and the home page contains R41's block only once.
33. **(R51)** P1's page:
    - `offers.url` ends with P1's URL;
    - `itemCondition` is `https://schema.org/NewCondition`;
    - `availability` is `https://schema.org/InStock` without `website_sale_stock`;
    - there is no `priceValidUntil`.

    Add a pricelist rule on W1's pricelist for P1, price 900.00, ending 2027-01-31:
    `priceValidUntil` is "2027-01-31". Set the website's item condition to Used: the
    value is `https://schema.org/UsedCondition`.

34. **(R51)** With `website_sale_stock` installed and P1 a storable product with 0 on
    hand and "out of stock" sale blocked, `availability` keeps `website_sale_stock`'s
    value.
35. **(R52)** P3 (price 0): its page has a `BreadcrumbList` (when it has a category) and
    no Product block. Give P3 a rating: the Product block appears without `offers`.
36. **(R54)** After writing P1's name on 2026-11-30, `/sitemap.xml` (cache cleared) has
    P1's `<loc>` with `<lastmod>2026-11-30</lastmod>`, and every product entry has a
    `lastmod`.
37. **(R55)** `/sitemap.xml` contains no `/website/info` and no URL ending in `/feed`.
38. **(R56)** `/shop` with 8 published products (grid):
    - the first 4 product `<img>` tags have `loading="eager"`, and the 5th to 8th have
      `loading="lazy"`;
    - only the first has `fetchpriority="high"`.

    With the setting at 0, all are lazy and none has `fetchpriority`.

39. **(R57, R58)** P1's page: the first main-carousel image has `loading="eager"` and
    `fetchpriority="high"`, and other images are lazy. The header logo is eager and the
    footer logo lazy.
40. **(R59)** `/shop` with `shop_ppr` 4: P1's grid image has `src` containing
    `/image_512/`, a `srcset` with three entries 256w, 512w and 1024w, and
    `sizes="(min-width: 992px) calc(100vw * 1 / 4), 50vw"`. A product with grid width 2
    has `calc(100vw * 2 / 4)`.
41. **(R60)** As a public visitor, GET P1's `image_512` URL as rendered in `/shop` (with
    `unique`): `Cache-Control` contains `public`, `max-age=31536000` and `immutable`.
    The same for W1's logo URL.
42. **(R61)** Unpublish P1. The same URL as a public visitor returns the placeholder
    without `public`. Published P1 fetched by a logged-in portal user returns `private`.
    P1's image without `unique` gets Community's headers.
43. **(R64)** In edit mode (`?enable_editor=1` as admin), `/shop` images have no
    `fetchpriority` and their `src` is unchanged from Community.

### `website_crm_lead_capture`

44. **(R70, R71)** A "Request a quote" form on `/cotizacion` creates opportunities, with
    tags "Web: quote" and source "Formulario web". A public visitor without cookies
    submits name "Marta Prueba", email marta@cliente.test.
    - The lead has tag "Web: quote", source "Formulario web" and medium "Website".
    - "Form page" is `/cotizacion`.
45. **(R70)** The same submission with the `tag_ids` value changed to another tag's id
    and the original signature: refused with Community's signature error, and no lead is
    created.
46. **(R72)** The visitor refused optional cookies and opened
    `/cotizacion?utm_source=Facebook&utm_medium=Paid&utm_campaign=Navidad2026`.
    - With UTM sources "Facebook" and medium "Paid" existing and no campaign
      "Navidad2026", the lead has source Facebook and medium Paid.
    - Its campaign is the form's campaign if set, else empty.
    - The description ends with "Landing page UTM: source=Facebook, medium=Paid,
      campaign=Navidad2026".
    - No UTM record was created.
47. **(R72)** The visitor accepted cookies and has UTM cookies for source "Google": the
    lead's source is Google, whatever the URL says.
48. **(R74, R75)** Form with marketing consent on list "Clientes web". Marta ticks the
    box.
    - A `mailing.contact` marta@cliente.test is subscribed to "Clientes web".
    - The lead has "Marketing consent" yes, the consent date of the submission, list
      "Clientes web", and the text "Send me news and offers by email. I can unsubscribe
      at any time."
    - The chatter has the consent note.
49. **(R75)** Marta had opted out of "Clientes web" earlier and ticks again: the
    subscription is active again. With marta@cliente.test on the blacklist, the
    subscription is active, the blacklist entry remains, and the note says so.
50. **(R75)** In es_DO, the consent text stored is the Spanish label. A forged label "I
    agree to anything" is not stored; the saved label in the website's default language
    is stored instead.
51. **(R76)** Marta leaves the box unticked: there is no new mailing contact or
    subscription, and "Marketing consent" is no.
52. **(R78, R79)** The form's HTML has an input `website_url_extra` with `tabindex="-1"`
    and `autocomplete="off"`. Posting the form with `website_url_extra=x` creates no
    `crm.lead` and no `mail.mail`, returns a success-shaped answer, and logs one INFO
    line. The same applies to a contact form targeting `mail.mail`.
53. **(R80)** With Turnstile enabled and a bad token, a submission with an empty
    honeypot is still refused by the captcha.
54. **(R82)** Merge a lead with consent (2026-11-01, list A) and one with consent
    (2026-11-15, list B): the merged lead has consent yes, date 2026-11-01 and list A.
55. **Tour.** An `HttpCase` browser tour on `/cotizacion?utm_source=Facebook` fills the
    form, ticks consent and submits. The tour then checks the lead's tag, source, form
    page and consent through RPC.

### Integration check (maintainer, not CI)

- **I1. (R81)** With OCA `automation_oca` and our `automation_oca_mass_mailing`
  installed:
  1. Create an automation on `crm.lead` with the domain
     `[("tag_ids.name", "=", "Web: quote")]` and one email step.
  2. Submit the quote form, then run the automation jobs.
  3. The lead is enrolled once and the email is queued. A lead from an untagged contact
     form is not enrolled.

## Integrations

- **schema.org** vocabulary: https://schema.org (types and properties named in R41, R42
  and R51).
- **Google Search Central** structured-data guides (Organization, LocalBusiness,
  merchant listing), for which properties search engines read.
- **Sitemaps protocol** 0.9 (`lastmod` in W3C date format):
  https://www.sitemaps.org/protocol.html.
- **HTML image attributes** `loading`, `fetchpriority`, `srcset` and `sizes`, as in the
  WHATWG HTML standard.
- **DGII / `l10n_do_ecf`**: e-CF types 31 and 32 and the buyer rules come from the
  `l10n_do_ecf` spec (R7, R9, R58, R78). This spec adds no DGII call.
- **Ley 358-05** (consumer protection), Arts. 45, 46, 62 and 87: prices with taxes,
  prices in pesos, information before an online sale, and no price change by payment
  method.
- **Azul** (card acquirer) public e-commerce guide: the website requirements for
  merchants (R27). Its payment integration is P2.1, not phase 1.

## Out of scope (phase 1)

- Any payment provider (P2.1).
- Changes to Community's asset bundles, the livechat stylesheet, or fonts (P2.6, P3).
- Blog structured data and sitemap exclusion settings (P2.2), Tag Manager and data
  layers (P2.4), double opt-in (P2.3), WhatsApp (P2.5).
- Converting existing product photos to WebP or AVIF (P2.6).
- A theme (P3).
- Looking up a legal name from an RNC (P2.7).
- Lead de-duplication (P2.8).
- Delivery carriers with live rates.
- AI-written text.
- Importing a website.

---

# Part C. Later phases (outline, not ready)

Each item needs its own spec revision, with sources, before it is implemented.

## Phase 2

- **P2.1 Dominican card payments.** A payment provider for a Dominican acquirer, as
  `payment_<acquirer>` in Community's provider framework. Azul publishes an e-commerce
  guide (web services over VPN or mutual-TLS certificates; Payment Page). Its Payment
  Page specification is a separate document that was not found publicly. CardNET
  publishes a developer portal for its hosted payment button. Both need a merchant
  account and test credentials. See Q1.
- **P2.2 More SEO from OCA.**
  - Help migrate `website_exclude_sitemap` (OCA/website 18.0) to 19.0 for configurable
    sitemap exclusions; R55 is the minimal fixed list until then.
  - Pin OCA/website#1213 (`website_blog_schema_org`, after an escaping fix we propose
    upstream) and #1212 (blog `lastmod`).
  - `noindex` switches on products and blog posts.
  - `hreflang` alternates in the sitemap.
  - A `/shop` meta description.
  - Removing the `generator` meta tag.
- **P2.3 Double opt-in** for the newsletter block and for R74 consent: a confirmation
  email with a signed link, with the subscription active only after the click.
- **P2.4 Consent-gated tag manager and e-commerce events.** Load a Tag Manager container
  only after consent, and push `view_item`, `add_to_cart`, `begin_checkout` and
  `purchase` to a data layer. Review OCA `website_google_tag_manager` (19.0) and extend
  it upstream.
- **P2.5 WhatsApp click-to-chat** once the WhatsApp module of #41 exists. Build on OCA
  `website_whatsapp` (OCA/website#1207 or #1154, AGPL-3), with its URL-encoding bugs
  fixed upstream. Leads from chats go to CRM with source "WhatsApp".
- **P2.6 Performance beyond images.**
  - Serve product photos as WebP with JPEG fallback.
  - Load the livechat stylesheet only when the chat opens.
  - Serve Google Fonts locally by default.
  - A Lighthouse budget in CI on the demo shop.
- **P2.7 RNC lookup** to prefill the legal name at checkout from DGII's public taxpayer
  registry download. Needs a source review of DGII's terms of use.
- **P2.8 Lead de-duplication:** add a website form submission from a known email to the
  open lead instead of creating a new one (a setting).
- **P2.9 Store readiness check** for DO websites. It lists what acquirers ask for and
  flags what is missing: contact phone and email, address, returns policy, delivery
  policy, privacy policy and card-security page (Azul's list).

## Phase 3

- **P3.1 An accessible, fast theme of our own** (`theme_<name>`, name per
  `standards/naming.md`). Targets on the demo shop behind gzip, mobile Lighthouse:
  - performance ≥ 0.80, accessibility 1.00, LCP ≤ 2.5 s and CLS ≤ 0.1 on `/`, `/shop`
    and a product page;
  - a skip-to-content link;
  - text contrast ≥ 4.5:1;
  - locally served fonts;
  - no "powered by" badge.
- **P3.2 Accessibility fixes upstream** for the issues Lighthouse found in Community
  templates (`role="article"` on forms, unlabelled category radios, heading order), as
  Odoo pull requests.

## Open questions

Each has a default so implementation can start. They are also in `.fleet/questions.md`.

- **Q1. Which Dominican card acquirer first (P2.1)?** Default: Azul, because its
  e-commerce guide is public. It needs a merchant test account from the maintainer
  before P2.1 can be specified.
- **Q2. Step or address form?** Phase 1 asks for the fiscal receipt in its own checkout
  step (R15), following Community's Taiwan precedent. The alternative is a block inside
  the billing address form, which is one screen fewer but changes a shared portal form.
  Default: own step.
- **Q3. Foreign-currency shops.** Ley 358-05 Art. 87 says prices must be in pesos. Some
  tourism sellers price in USD. Phase 1 only warns (R14). Should the shop also show the
  RD$ equivalent under a USD price? Default: warning only in phase 1; RD$ equivalent in
  phase 2 if wanted.
- **Q4. New partner for a tax-credit buyer (R19).** Creating a company partner per new
  RNC, never matching existing ones, can create duplicates. Matching by RNC would let
  any visitor attach orders to an existing customer. Default: create, never match;
  salespeople merge.
- **Q5. Module names.** `l10n_do_ecf_website_sale`, `website_seo_structured_data`,
  `website_sale_seo` and `website_crm_lead_capture`. None clashes with Community 19.0 or
  OCA 19.0/18.0. `l10n_do_website_sale` was avoided because it is the name Odoo would
  use for a Community bridge, by analogy with `l10n_ar_website_sale`. Default: these
  names.
- **Q6. AGPL dependency.** `l10n_do_ecf_website_sale` depends on OCA
  `website_sale_require_legal` (AGPL-3) for the acceptance record. Default: depend on
  it. The alternative is to drop R27's record and only activate Community's checkbox.
- **Q7. Honeypot on every form (R78).** It applies to all builder forms, not only lead
  forms. Default: all forms.
