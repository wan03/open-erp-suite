/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Issue #327: an unpublished self-assessment stays private, on screen.
 * The people and appraisals are made up by tests/common.py;
 * tests/test_tour_self_assessment.py runs each tour and checks the records.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const KANBAN = ".o_kanban_view";
const FORM = ".o_form_view";
const DRAFT = "Borrador del recorrido";
const SELF = `${FORM} .o_field_html[name=employee_feedback]`;
// bare, for use inside :has(), which looks below the form
const PUBLISH_BUTTON = "button[name=action_publish_employee_feedback]";
const PUBLISH = `${FORM} ${PUBLISH_BUTTON}`;
const READERS = `${FORM} .o_appraisal_draft_readers`;

function openElena() {
    return [
        {
            content: "The appraisals are listed",
            trigger: `${KANBAN} .o_kanban_record`,
        },
        {
            content: "Open the appraisal of Elena Empleada",
            trigger: `${KANBAN} .o_kanban_record:contains(Elena Empleada)`,
            run: "click",
        },
    ];
}

/* The employee writes a draft; the screen says who can read it. */
registry.category("web_tour.tours").add("hr_appraisal_oca_draft_employee_tour", {
    steps: () => [
        ...openElena(),
        {
            content: "The screen says who can read the draft",
            trigger: `${READERS}:contains(Only you and the appraisal HR officers can read this draft)`,
        },
        {
            content: "Write the self-assessment",
            trigger: `${SELF} .odoo-editor-editable > :first-child`,
            run: `editor ${DRAFT}`,
        },
        ...stepUtils.saveForm(),
        {
            content: "It is still a draft, which the employee can publish",
            trigger: `${PUBLISH}:has(.fa-circle-o)`,
        },
        {
            content: "The note on who reads it is still there",
            trigger: READERS,
        },
    ],
});

/* The assigned manager, or a manager above, sees no draft and cannot
 * publish it. */
registry.category("web_tour.tours").add("hr_appraisal_oca_draft_manager_tour", {
    steps: () => [
        ...openElena(),
        {
            content: "The self-assessment waits for publication",
            trigger: `${FORM} .o_highlight:contains(Self Assessment will show here)`,
        },
        {
            content: "The draft is not on the screen",
            trigger: `${FORM}:not(:has(.o_field_html[name=employee_feedback])):not(:contains(${DRAFT}))`,
        },
        {
            content: "No button publishes it, and the employee's note is not shown",
            trigger: `${FORM}:not(:has(${PUBLISH_BUTTON})):not(:has(.o_appraisal_draft_readers))`,
        },
    ],
});

/* Another employee does not see the appraisal at all. */
registry.category("web_tour.tours").add("hr_appraisal_oca_draft_other_tour", {
    steps: () => [
        {
            content: "Their own appraisal is listed",
            trigger: `${KANBAN} .o_kanban_record:contains(Carlos Colega)`,
        },
        {
            content: "Not the one of Elena Empleada",
            trigger: `${KANBAN}:not(:has(.o_kanban_record:contains(Elena Empleada)))`,
        },
    ],
});

/* An appraisal HR officer reads the draft and publishes it, confirming in
 * the dialog that the employee did not. */
registry.category("web_tour.tours").add("hr_appraisal_oca_draft_officer_tour", {
    steps: () => [
        ...openElena(),
        {
            content: "The officer reads the draft",
            trigger: `${SELF}:contains(${DRAFT})`,
        },
        {
            content: "Publish it",
            trigger: `${PUBLISH}:has(.fa-circle-o)`,
            run: "click",
        },
        {
            content: "Confirm it in the dialog",
            trigger: ".modal button[name=ok_button]",
            run: "click",
        },
        {
            content: "The dialog is closed",
            trigger: "body:not(:has(.modal))",
        },
        {
            content: "It is published",
            trigger: `${FORM}:not(:has(span:contains(Not Visible to Manager)))`,
        },
    ],
});

/* The employee publishes their self-assessment. */
registry.category("web_tour.tours").add("hr_appraisal_oca_publish_employee_tour", {
    steps: () => [
        ...openElena(),
        {
            content: "The draft is the employee's",
            trigger: `${SELF}:contains(${DRAFT})`,
        },
        {
            content: "Publish it",
            trigger: `${PUBLISH}:has(.fa-circle-o)`,
            run: "click",
        },
        {
            content: "It is published, and no longer said to be a draft",
            trigger: `${PUBLISH}:has(.fa-check-circle)`,
        },
        {
            content: "The note on who reads the draft is gone",
            trigger: `${FORM}:not(:has(.o_appraisal_draft_readers))`,
        },
    ],
});

/* A manager reads the published self-assessment and cannot withdraw it. */
registry.category("web_tour.tours").add("hr_appraisal_oca_published_manager_tour", {
    steps: () => [
        ...openElena(),
        {
            content: "The self-assessment is shown",
            trigger: `${SELF}:contains(${DRAFT})`,
        },
        {
            content: "No button withdraws it",
            trigger: `${FORM}:not(:has(${PUBLISH_BUTTON}))`,
        },
    ],
});
