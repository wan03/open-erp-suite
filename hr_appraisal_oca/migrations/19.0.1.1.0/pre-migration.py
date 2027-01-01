# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #327: what the employee writes moves to a column only the system
reads, and appraisals not yet confirmed start as drafts.

19.0.1.0.0 kept the text in `employee_feedback` and started it published,
until confirming withdrew it; confirming no longer does, so an appraisal left
published before confirmation would stay open to the managers."""


def migrate(cr, version):
    if not version:
        return
    cr.execute(
        """
        SELECT column_name FROM information_schema.columns
         WHERE table_name = 'hr_appraisal'
           AND column_name IN ('employee_feedback', 'employee_feedback_stored')
        """
    )
    columns = {row[0] for row in cr.fetchall()}
    if "employee_feedback" in columns and "employee_feedback_stored" not in columns:
        cr.execute(
            "ALTER TABLE hr_appraisal "
            "RENAME COLUMN employee_feedback TO employee_feedback_stored"
        )
    cr.execute(
        """
        UPDATE hr_appraisal
           SET employee_feedback_published = FALSE
         WHERE state = '1_new' AND employee_feedback_published
        """
    )
