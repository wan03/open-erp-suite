# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 21 (access) and 62 of specs/website_resource_booking.md, for
the models of section B."""

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import freeze_time, tagged

from .common import T0, QuestionCase


@freeze_time(T0)
@tagged("post_install", "-at_install")
class TestAccess(QuestionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.clerk = cls._user("clerk", "Rosa Clerk", ["base.group_user"])
        cls.portal = cls._user("pedro", "Pedro Portal", ["base.group_portal"])
        cls.otra_manager = cls._user(
            "otra",
            "Olga Otra",
            ["base.group_user", "resource_booking.group_manager"],
            company=cls.other_company,
        )

    def test_01_outsider_cannot_read(self):
        """R79 (test 21): a booking user who is neither attendee, follower nor
        booked cannot read the answers; an internal user without the booking
        groups cannot either."""
        booking = self._book_with_answers()
        answers = booking.answer_ids
        for user in (self.luis, self.clerk):
            with self.assertRaises(AccessError):
                answers.with_user(user).read(["value_text"])

    def test_02_booked_user_reads_own(self):
        """R79 (test 62): Ana reads answers of bookings on C-Ana, not of a
        booking only on C-Luis."""
        on_ana = self._book_with_answers()
        on_luis = self._book_with_answers(combination=self.c_luis)
        self.assertEqual(on_ana.combination_id, self.c_ana)
        self.assertEqual(on_luis.combination_id, self.c_luis)
        Answer = self.env["resource.booking.answer"].with_user(self.ana)
        visible = Answer.search([])
        self.assertEqual(visible, on_ana.answer_ids)
        with self.assertRaises(AccessError):
            on_luis.answer_ids.with_user(self.ana).read(["value_text"])
        self.assertEqual(
            Answer.search([("booking_id", "=", on_luis.id)]),
            Answer.browse(),
        )
        # Luis sees his own.
        self.assertEqual(
            self.env["resource.booking.answer"].with_user(self.luis).search([]),
            on_luis.answer_ids,
        )

    def test_03_attendee_and_follower(self):
        """R79: answers follow the bookings user rule: attendees and followers
        of the booking read them too."""
        on_luis = self._book_with_answers(combination=self.c_luis)
        Answer = self.env["resource.booking.answer"].with_user(self.ana)
        on_luis.message_subscribe(partner_ids=self.ana.partner_id.ids)
        self.assertEqual(Answer.search([]), on_luis.answer_ids)
        on_luis.message_unsubscribe(partner_ids=self.ana.partner_id.ids)
        self.assertFalse(Answer.search([]))
        on_luis.partner_ids = [Command.link(self.ana.partner_id.id)]
        self.assertEqual(Answer.search([]), on_luis.answer_ids)

    def test_04_manager_sees_all_of_company(self):
        """R79 (test 62): managers see all answers, but only of their
        companies."""
        on_ana = self._book_with_answers()
        on_luis = self._book_with_answers(combination=self.c_luis)
        Answer = self.env["resource.booking.answer"]
        self.assertEqual(
            Answer.with_user(self.marta).search([]),
            on_ana.answer_ids + on_luis.answer_ids,
        )
        self.assertFalse(Answer.with_user(self.otra_manager).search([]))
        with self.assertRaises(AccessError):
            on_ana.answer_ids.with_user(self.otra_manager).read(["value_text"])

    def test_05_portal_and_public(self):
        """R78 (test 62): portal and public users have no access to questions,
        options or answers."""
        self._book_with_answers()
        public = self.env.ref("base.public_user")
        for user in (self.portal, public):
            for model in (
                "resource.booking.answer",
                "resource.booking.question",
                "resource.booking.question.option",
            ):
                with self.assertRaises(AccessError):
                    self.env[model].with_user(user).search_read([], ["id"])

    def test_06_users_read_questions(self):
        """R78: booking users read questions and options; only managers change
        them."""
        Question = self.env["resource.booking.question"]
        self.assertEqual(
            Question.with_user(self.ana).search([("type_id", "=", self.demo.id)]),
            self.demo.question_ids,
        )
        self.assertEqual(
            self.q2.option_ids.with_user(self.ana).mapped("name"),
            ["1-10", "11-50", "51+"],
        )
        with self.assertRaises(AccessError):
            self.q1.with_user(self.ana).name = "Organisation"
        with self.assertRaises(AccessError):
            Question.with_user(self.ana).create(
                {"type_id": self.demo.id, "name": "Budget", "answer_type": "line"}
            )
        with self.assertRaises(AccessError):
            self.opt_51.with_user(self.ana).unlink()
        with self.assertRaises(AccessError):
            self.q1.with_user(self.clerk).read(["name"])
        self.q1.with_user(self.marta).name = "Organisation"
        self.opt_51.with_user(self.marta).name = "More than 50"
        self.assertEqual(self.q1.name, "Organisation")

    def test_07_users_write_answers(self):
        """R78, R21: booking users read, create, change and delete answers of
        the bookings they can see."""
        booking = self._book_with_answers()
        Answer = self.env["resource.booking.answer"].with_user(self.ana)
        answer = Answer.create(
            {"booking_id": booking.id, "question_id": self.q3.id, "value_text": "Hi"}
        )
        answer.value_text = "Hello"
        self.assertEqual(answer.value_text, "Hello")
        answer.unlink()
        self.assertEqual(len(booking.answer_ids), 2)
        on_luis = self._book_with_answers(combination=self.c_luis)
        with self.assertRaises(AccessError):
            Answer.create(
                {"booking_id": on_luis.id, "question_id": self.q3.id, "value_text": "x"}
            )
        with self.assertRaises(AccessError):
            on_luis.answer_ids[0].with_user(self.ana).value_text = "x"
