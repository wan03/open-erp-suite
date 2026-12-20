## Settings

In _Website > Configuration > Settings_, section _Tracking & SEO_:

- **Item condition**: the condition of the products sold on the website (new by
  default, used or refurbished). It is given to search engines in each product offer.
- **Images loaded first**: how many product images at the top of the shop grid load at
  once (4 by default, 0 to 12). The first one is also fetched with a high priority. Set
  0 to keep every grid image lazy.

To show a "valid until" date for a price, give the pricelist rule an end date.

## What search engines see

Open a product page and look for the `application/ld+json` script in the page source.
Its offer has `url`, `itemCondition`, `availability` and, where it applies,
`priceValidUntil`. Search engines' own testing tools (for example Google's Rich Results
Test) can read the page.

The sitemap (`/sitemap.xml`) is cached for 12 hours. A change to a product shows in its
`lastmod` after the cache expires.

## Images and caching

Product images on the shop grid are served from the `image_512` field with a `srcset`
of 256, 512 and 1024 px. The list layout and the product page keep their usual images.

Images of published products and categories, and the website logo and favicon, are sent
to visitors who are not logged in with `Cache-Control: public, max-age=31536000,
immutable`. Their URLs change whenever the record changes, so a cache never serves an old
image. Images of unpublished products, of other websites, and any image fetched by a
logged-in user stay private.

## Checking speed

Odoo does not compress its responses. Put a reverse proxy that compresses text responses
(gzip or brotli) in front of it; that alone takes the home page from about 6.2 MB to
1.4 MB.

To measure a page, run Lighthouse against a test database, for example the demo shop:

```shell
npx lighthouse http://localhost:8069/shop --only-categories=performance,accessibility,seo \
    --output=html --output-path=./shop-mobile.html
npx lighthouse http://localhost:8069/shop --preset=desktop \
    --only-categories=performance,accessibility,seo \
    --output=html --output-path=./shop-desktop.html
```

Run each page three times and keep the median. Compare with the baseline measured on
Community 19.0 with the default theme, before this module (Lighthouse 12.8.2, headless
Chrome 139):

| Page (mobile, direct) | Perf | A11y | Best pr. | SEO  | FCP s | LCP s | TBT ms | CLS   | Bytes   | Requests |
| --------------------- | ---- | ---- | -------- | ---- | ----- | ----- | ------ | ----- | ------- | -------- |
| `/` home              | 0.08 | 1.00 | 1.00     | 1.00 | 7.2   | 9.1   | 1,650  | 0.747 | 6.25 MB | 19       |
| `/shop`               | 0.35 | 0.95 | 1.00     | 0.85 | 8.2   | 12.3  | 806    | 0.126 | 7.08 MB | 46       |
| `/shop/<product>`     | 0.34 | 0.95 | 1.00     | 0.92 | 7.1   | 9.3   | 1,170  | 0.003 | 6.45 MB | 24       |
| `/blog/<post>`        | 0.42 | 0.84 | 1.00     | 0.92 | 9.1   | 10.8  | 570    | 0.002 | 6.58 MB | 24       |
| `/contactus`          | 0.37 | 0.98 | 1.00     | 1.00 | 7.2   | 9.7   | 935    | 0.000 | 6.33 MB | 20       |

| Page (desktop, direct) | Perf | A11y | SEO  | LCP s | TBT ms | CLS   |
| ---------------------- | ---- | ---- | ---- | ----- | ------ | ----- |
| `/` home               | 0.81 | 1.00 | 1.00 | 1.6   | 207    | 0.007 |
| `/shop`                | 0.73 | 0.95 | 0.85 | 2.9   | 104    | 0.079 |
| `/shop/<product>`      | 0.79 | 0.95 | 0.92 | 1.9   | 177    | 0.002 |
| `/blog/<post>`         | 0.83 | 0.86 | 0.92 | 2.1   | 124    | 0.002 |
| `/contactus`           | 0.73 | 0.87 | 0.92 | 2.0   | 258    | 0.008 |

| Page (mobile, gzip) | Perf | A11y | SEO  | FCP s | LCP s | TBT ms | CLS   | Bytes   | Image bytes |
| ------------------- | ---- | ---- | ---- | ----- | ----- | ------ | ----- | ------- | ----------- |
| `/` home            | 0.67 | 1.00 | 1.00 | 2.4   | 3.0   | 1,170  | 0.000 | 1.42 MB | —           |
| `/shop`             | 0.35 | 0.95 | 0.85 | 2.8   | 6.4   | 970    | 0.297 | 2.10 MB | 630 KiB     |
| `/shop/<product>`   | 0.59 | 0.95 | 0.92 | 2.4   | 4.5   | 1,010  | 0.003 | 1.60 MB | —           |
| `/blog/<post>`      | 0.66 | 0.84 | 0.92 | 2.4   | 4.2   | 654    | 0.002 | 1.74 MB | —           |
| `/contactus`        | 0.64 | 0.98 | 1.00 | 2.3   | 3.6   | 1,020  | 0.000 | 1.50 MB | —           |

"Direct" is Odoo's own HTTP server with no proxy; "gzip" is through a proxy compressing
text responses at level 6. The module changes no asset bundle, theme variable or font
setting; those weigh on every page and are left to later work.
