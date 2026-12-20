This module makes a Community shop easier for search engines to read and faster to
load.

- **Offers for merchant listings.** In the product page's structured data, each offer
  gets the product's URL, its condition (new, used or refurbished, a website setting),
  its availability, and, when the price comes from a pricelist rule with an end date,
  the date until which the price is valid. A product offered at 0.00 gets no offer, and
  no product block at all if it has no rating either.
- **No duplicated business block.** The small "Organization" block that the shop adds
  to every page is removed. The business block of the home page (module
  `website_seo_structured_data`) takes its place.
- **Sitemap dates.** Products and categories in `/sitemap.xml` carry the date they were
  last changed. `/website/info` and blog feeds, which are not pages, are left out.
- **Images.** The first product images of the shop grid, the main image of the product
  page and the header logo load at once instead of lazily. Shop grid images are sent at
  512 px with a `srcset`, so that browsers pick the size they need.
- **Shared caching.** Images of published products, categories and the website logo are
  sent to anonymous visitors with a `public` cache header, so that a CDN or a shared
  cache can keep them.

Nothing changes while the website editor is open.
