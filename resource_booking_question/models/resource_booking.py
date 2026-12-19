# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from lxml import etree, html
from markupsafe import Markup

from odoo import Command, fields, models
from odoo.tools import is_html_empty

from .resource_booking_question import OPTION_TYPES

# Marks the answers block in a meeting description, so it can be rewritten (R22).
ANSWERS_CLASS = "o_resource_booking_answers"
ANSWERS_XPATH = (
    f"//*[contains(concat(' ', normalize-space(@class), ' '), ' {ANSWERS_CLASS} ')]"
)


def _without_answers_block(description):
    """The description without our answers block, as HTML (maybe empty)."""
    if is_html_empty(description):
        return Markup()
    root = html.fragment_fromstring(str(description), create_parent="div")
    blocks = root.xpath(ANSWERS_XPATH)
    if not blocks:
        return Markup(description)
    for node in blocks:
        parent = node.getparent()
        if parent is None:  # inside a block removed already
            continue
        if node.tail:
            previous = node.getprevious()
            if previous is not None:
                previous.tail = (previous.tail or "") + node.tail
            else:
                parent.text = (parent.text or "") + node.tail
        parent.remove(node)
    # Drop the <div> added by create_parent.
    result = etree.tostring(root, encoding="unicode", method="html")[5:-6]
    return Markup(result) if not is_html_empty(result) else Markup()


class ResourceBooking(models.Model):
    _inherit = "resource.booking"

    answer_ids = fields.One2many(
        comodel_name="resource.booking.answer",
        inverse_name="booking_id",
        string="Answers",
        copy=False,
    )

    def _set_answers(self, values):
        """Store answers cleaned by `resource.booking.question._validate_answers`
        (R19, R20).

        ``values`` maps a question id to the stripped text, or to the list of
        chosen option ids. The label is taken in the current language, as it was
        shown when answering. An answer already given to one of these questions
        is replaced; a question with an empty value gets no answer.
        """
        self.ensure_one()
        questions = (
            self.env["resource.booking.question"]
            .with_context(active_test=False)
            .browse([int(key) for key in values])
            .exists()
            .sorted(lambda q: (q.sequence, q.id))
        )
        self.answer_ids.filtered(lambda a: a.question_id in questions).unlink()
        Answer = self.env["resource.booking.answer"]
        vals_list = []
        for question in questions:
            value = values.get(question.id, values.get(str(question.id)))
            if not value:
                continue
            vals = dict(Answer._question_values(question), booking_id=self.id)
            vals["question_id"] = question.id
            if question.answer_type in OPTION_TYPES:
                if not isinstance(value, list | tuple):
                    value = [value]
                ids = {int(option_id) for option_id in value}
                options = question.with_context(active_test=False).option_ids.filtered(
                    lambda o, ids=ids: o.id in ids
                )
                vals["option_ids"] = [Command.set(options.ids)]
                vals["value_text"] = Answer._options_text(options)
            else:
                vals["value_text"] = value
            vals_list.append(vals)
        answers = Answer.create(vals_list)
        # Read the answers back in their order, not in creation order.
        self.invalidate_recordset(["answer_ids"])
        return answers

    def _answers_block(self):
        """R22: "label: value" for each answer, in sequence order, escaped."""
        self.ensure_one()
        answers = self.answer_ids.sorted(lambda a: (a.sequence, a.id))
        if not answers:
            return Markup()
        lines = [
            Markup("%s: %s")
            % (
                answer.question_label or "",
                Markup("<br/>").join((answer.value_text or "").splitlines()),
            )
            for answer in answers
        ]
        return Markup('<div class="%s"><p>%s</p></div>') % (
            ANSWERS_CLASS,
            Markup("<br/>").join(lines),
        )

    def _sync_answers_to_meeting(self):
        """R22: end the meeting description with the answers block."""
        for booking in self.filtered("meeting_id"):
            meeting = booking.meeting_id
            description = _without_answers_block(meeting.description)
            description += booking._answers_block()
            new_value = description if not is_html_empty(description) else False
            # Compare as stored (sanitised) to skip writes that change nothing.
            stored = meeting._fields["description"].convert_to_cache(new_value, meeting)
            if (stored or False) != (meeting.description or False):
                meeting.write({"description": new_value})

    def _sync_meeting(self):
        """Rewrite the answers block whenever the meeting is created or
        rewritten (R22)."""
        syncing = set(self.env.context.get("syncing_booking_ids") or [])
        result = super()._sync_meeting()
        self.filtered(lambda b: b.id not in syncing)._sync_answers_to_meeting()
        return result
