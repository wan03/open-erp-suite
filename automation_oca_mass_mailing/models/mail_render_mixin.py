# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import lxml.html
from markupsafe import Markup

from odoo import api, models
from odoo.tools.mail import URL_SKIP_PROTOCOL_REGEX, is_html_empty

from odoo.addons.link_tracker.tools.html import find_links_with_urls_and_labels

from .mail_mail import SHORTEN_SKIP_KEY


class MailRenderMixin(models.AbstractModel):
    _inherit = "mail.render.mixin"

    @api.model
    def _shorten_links(self, html, link_tracker_vals, blacklist=None, base_url=None):
        """Leave the local links named in the context alone (R44).

        automation_oca shortens every link of an automation email when it is
        sent, with no skip list, which would turn Community's unsubscribe
        placeholder into a tracked short link."""
        skip = self.env.context.get(SHORTEN_SKIP_KEY)
        if skip:
            blacklist = list(blacklist or []) + [
                item for item in skip if item not in (blacklist or [])
            ]
        return super()._shorten_links(
            html, link_tracker_vals, blacklist=blacklist, base_url=base_url
        )

    @api.model
    def _shorten_links_together(self, htmls, link_tracker_vals, blacklist=None):
        """Shorten the links of several HTML bodies with one tracker lookup,
        giving each body what Community's ``_shorten_links`` gives it (R34,
        R54: a group of emails rendered together).

        Adapted from Odoo Community's ``link_tracker`` module
        (``mail.render.mixin._shorten_links``, Copyright Odoo S.A., LGPL-3),
        which looks the trackers up once per body.

        :return: the bodies, in the same order
        """
        results = list(htmls)
        base_url = self.env["ir.config_parameter"].sudo().get_param("web.base.url")
        parsed, tracker_values = [], []
        for index, html in enumerate(htmls):
            if not html or is_html_empty(html):
                continue
            root_node = lxml.html.fromstring(html)
            link_nodes, urls_and_labels = find_links_with_urls_and_labels(
                root_node,
                base_url,
                skip_regex=rf"^{URL_SKIP_PROTOCOL_REGEX}",
                skip_prefix=base_url + "/r/",
                skip_list=blacklist,
            )
            if not link_nodes:
                continue
            parsed.append((index, root_node, link_nodes))
            tracker_values += [
                dict(link_tracker_vals, **url_and_label)
                for url_and_label in urls_and_labels
            ]
        if not tracker_values:
            return results
        trackers = iter(self.env["link.tracker"].search_or_create(tracker_values))
        for index, root_node, link_nodes in parsed:
            for node in link_nodes:
                node.set("href", next(trackers).short_url)
            new_html = lxml.html.tostring(root_node, encoding="unicode", method="xml")
            if isinstance(htmls[index], Markup):
                new_html = Markup(new_html)
            results[index] = new_html
        return results
