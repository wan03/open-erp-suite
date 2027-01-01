/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Issue #315 (specs/hr-payroll-survey.md §6 H13): the appraisal screens.
 * The people and appraisals are made up by tests/common.py; tests/test_tour.py
 * runs each tour and checks the records afterwards.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const KANBAN = ".o_kanban_view";
const FORM = ".o_form_view";

function seesCard(name) {
    return {
        content: `The card of ${name} is shown`,
        trigger: `${KANBAN} .o_kanban_record:contains(${name})`,
    };
}

function missesCard(name) {
    return {
        content: `No card of ${name}`,
        trigger: `${KANBAN}:not(:has(.o_kanban_record:contains(${name})))`,
    };
}

function openCard(name) {
    return {
        content: `Open the appraisal of ${name}`,
        trigger: `${KANBAN} .o_kanban_record:contains(${name})`,
        run: "click",
    };
}

function backToKanban() {
    return {
        content: "Back to the appraisals",
        trigger: ".o_breadcrumb .o_back_button a, .o_breadcrumb a:first",
        run: "click",
    };
}

const SHARE_MANAGER = `${FORM} button[name=action_publish_manager_feedback]`;
const SHARE_EMPLOYEE = `${FORM} button[name=action_publish_employee_feedback]`;

/* R2, R3: a manager sees their people's appraisals only, writes feedback,
 * shares it, publishes the employee's feedback, closes the appraisal and asks
 * another employee for an appraisal by email. */
registry.category("web_tour.tours").add("hr_appraisal_oca_manager_tour", {
    steps: () => [
        seesCard("Elena Empleada"),
        seesCard("Carlos Colega"),
        missesCard("Pedro Ajeno"),
        missesCard("Nadia Normal"),
        openCard("Elena Empleada"),
        {
            content: "The feedback is not shared yet",
            trigger: `${SHARE_MANAGER}:has(.fa-circle-o)`,
        },
        {
            content: "Write the manager's feedback",
            trigger: `${FORM} .o_field_html[name=manager_feedback] .odoo-editor-editable > :first-child`,
            run: "editor Comentario del gerente en el recorrido",
        },
        ...stepUtils.saveForm(),
        {
            content: "Share it with the employee",
            trigger: `${SHARE_MANAGER}:has(.fa-circle-o)`,
            run: "click",
        },
        {
            content: "It is shared",
            trigger: `${SHARE_MANAGER}:has(.fa-check-circle)`,
        },
        {
            content: "Publish the employee's feedback",
            trigger: `${SHARE_EMPLOYEE}:has(.fa-circle-o)`,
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
            content: "Mark the appraisal as done",
            trigger: `${FORM} button[name=action_done]`,
            run: "click",
        },
        {
            content: "It is done",
            trigger: `${FORM} button[name=action_back]`,
        },
        backToKanban(),
        openCard("Carlos Colega"),
        {
            content: "Ask for the appraisal by email",
            trigger: `${FORM} button[name=action_send_appraisal_request]`,
            run: "click",
        },
        {
            content: "The employee is the recipient",
            trigger:
                ".modal .o_field_widget[name=recipient_ids]:contains(Carlos Colega)",
        },
        {
            content: "Send",
            trigger: ".modal button[name=send_button]",
            run: "click",
        },
        {
            content: "The dialog is closed",
            trigger: "body:not(:has(.modal))",
        },
        backToKanban(),
        {
            content: "Start a new appraisal",
            trigger: ".o_control_panel .o-kanban-button-new",
            run: "click",
        },
        {
            content: "For a report",
            trigger: `${FORM} .o_field_widget[name=employee_id] input`,
            run: "edit Carlos",
        },
        {
            content: "Pick him",
            trigger: ".o-autocomplete--dropdown-item:contains(Carlos Colega)",
            run: "click",
        },
        {
            content: "The manager is proposed",
            trigger: `${FORM} .o_field_widget[name=manager_ids]:contains(Mario Gerente)`,
        },
        {
            content: "Set the date",
            trigger: `${FORM} .o_field_widget[name=date_close] input`,
            run: "edit 07/31/2027",
        },
        ...stepUtils.saveForm(),
    ],
});

/* R1, R3: the employee sees only their own appraisal; the manager's feedback
 * and private note are not on the screen until the manager shares them. */
registry.category("web_tour.tours").add("hr_appraisal_oca_employee_hidden_tour", {
    steps: () => [
        seesCard("Elena Empleada"),
        missesCard("Carlos Colega"),
        missesCard("Mario Gerente"),
        missesCard("Pedro Ajeno"),
        openCard("Elena Empleada"),
        {
            content: "The manager's part waits for publication",
            trigger: `${FORM} .o_highlight:contains(Manager Assessment will show here)`,
        },
        {
            content: "The manager's feedback is not on the screen",
            trigger: `${FORM}:not(:has(.o_field_html[name=manager_feedback])):not(:contains(Texto privado))`,
        },
        {
            content: "Neither is the private note, nor its tab",
            trigger: `${FORM}:not(:contains(Nota privada)):not(:has(.o_notebook_headers a:contains(Private Note)))`,
        },
        {
            content: "The employee cannot share it nor close the appraisal",
            trigger: `${FORM}:not(:has(${SHARE_MANAGER})):not(:has(button[name=action_done]))`,
        },
        {
            content: "The employee writes their own feedback",
            trigger: `${FORM} .o_field_html[name=employee_feedback] .odoo-editor-editable > :first-child`,
            run: "editor Mi autoevaluación del recorrido",
        },
        ...stepUtils.saveForm(),
    ],
});

/* R3: once shared, the employee reads the manager's feedback; the private
 * note stays hidden. */
registry.category("web_tour.tours").add("hr_appraisal_oca_employee_shared_tour", {
    steps: () => [
        openCard("Elena Empleada"),
        {
            content: "The manager's feedback is shown",
            trigger: `${FORM} .o_field_html[name=manager_feedback]:contains(Texto privado del gerente)`,
        },
        {
            content: "The private note is still hidden",
            trigger: `${FORM}:not(:contains(Nota privada))`,
        },
    ],
});

/* The HR officer's configuration screens: templates and tags. */
registry.category("web_tour.tours").add("hr_appraisal_oca_config_tour", {
    steps: () => [
        {
            content: "Open the configuration menu",
            trigger: ".o_main_navbar button:contains(Configuration)",
            run: "click",
        },
        {
            content: "Open the templates",
            trigger: ".dropdown-item:contains(Appraisal Templates)",
            run: "click",
        },
        {
            content: "Create a template",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "Describe it",
            trigger: `${FORM} .o_field_widget[name=description] textarea`,
            run: "edit Evaluación semestral del recorrido",
        },
        {
            content: "Write the manager's part",
            trigger: `${FORM} .o_field_html[name=appraisal_manager_feedback_template] .odoo-editor-editable`,
            run: "click",
        },
        {
            content: "Type in it",
            trigger: `${FORM} .o_field_html[name=appraisal_manager_feedback_template] .odoo-editor-editable > :first-child`,
            run: "editor ¿Qué logró en el semestre?",
        },
        ...stepUtils.saveForm(),
        {
            content: "Open the configuration menu",
            trigger: ".o_main_navbar button:contains(Configuration)",
            run: "click",
        },
        {
            content: "Open the tags",
            trigger: ".dropdown-item:contains(Appraisal Tags)",
            run: "click",
        },
        {
            content: "Add a tag",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "Name it",
            trigger: ".o_list_view .o_selected_row .o_field_widget[name=name] input",
            run: "edit Plan de mejora del recorrido",
        },
        {
            content: "Save it",
            trigger: ".o_list_button_save",
            run: "click",
        },
        {
            content: "The tag is listed",
            trigger:
                ".o_list_view .o_data_row:contains(Plan de mejora del recorrido):not(.o_selected_row)",
        },
    ],
});

/* The settings: the default template for new appraisals. */
registry.category("web_tour.tours").add("hr_appraisal_oca_settings_tour", {
    steps: () => [
        {
            content: "Choose the default template",
            trigger: ".o_field_widget[name=appraisal_default_template_id] input",
            run: "edit Evaluación anual",
        },
        {
            content: "Pick it",
            trigger:
                ".o-autocomplete--dropdown-item:contains(Evaluación anual inventada)",
            run: "click",
        },
        {
            content: "Save the settings",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Saved",
            trigger: ".o-settings-form-view:not(:has(.o_dirty_warning))",
        },
    ],
});
