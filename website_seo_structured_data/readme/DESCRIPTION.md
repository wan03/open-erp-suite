Tells search engines about the business behind a website. The home page gets two
schema.org blocks in JSON-LD, rendered by the server in the page `<head>`:

- a block for the business, typed with the business type chosen in the settings, with
  its name, home URL, logo, phone, email, postal address, tax ID and social links;
  local businesses also get their opening hours, price range and map coordinates, and
  a stated return policy is added as a merchant return policy;
- a `WebSite` block with the website's name and home URL.

Name, address, phone, email, tax ID and coordinates come from the website's company;
the logo and social links from the website. Each website uses its own settings and
company. Other pages get no block from this module.
