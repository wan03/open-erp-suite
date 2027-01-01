1.  In *Helpdesk \> Configuration \> Teams*, tick **Show in website form** on
    each team visitors may choose or be sent to. Other teams are never
    offered on the public form.
2.  Optionally install and configure `google_recaptcha` or
    `website_cf_turnstile` to protect the form against robots.
3.  The system parameter `website_helpdesk_mgmt.max_tickets_per_hour`
    (default 5) is how many tickets one visitor (one network address) may
    send per hour. 0 turns the limit off. If the server is behind a proxy,
    run Odoo with `proxy_mode` so that visitors' addresses are seen.
