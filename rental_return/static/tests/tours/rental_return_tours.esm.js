/* Browser journeys of specs/rental_deposit_late_fee.md for rental_return:
 * the return wizard (R14, T3, T15), the overdue list (R15, T2), the review,
 * waiver and invoicing of a charge (R23 to R25, T11, T12), an extension
 * agreed after the due date (R18, T13), the legal settings (R30 to R33,
 * T24) and the rental settings (R10, R16, R17). */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("rental_return_wizard_tour", {
    steps: () => [
        {
            content: "Open the return wizard from the rental order",
            trigger: ".o_form_view button[name='action_rental_return']",
            run: "click",
        },
        {
            content: "The wizard lists the rented generator",
            trigger:
                ".modal .o_data_row td[name='product_id']:contains('Generador de tour')",
        },
        {
            content: "Edit the line",
            trigger: ".modal .o_data_row td[name='qty_good']",
            run: "click",
        },
        {
            content: "One item in good condition",
            trigger: ".modal .o_data_row td[name='qty_good'] input",
            run: "edit 1",
        },
        {
            content: "One item damaged",
            trigger: ".modal .o_data_row td[name='qty_damaged'] input",
            run: "edit 1",
        },
        {
            content: "Damage amount",
            trigger: ".modal .o_data_row td[name='damage_amount'] input",
            run: "edit 500",
        },
        {
            content: "Damage reason",
            trigger: ".modal .o_data_row td[name='damage_reason'] input",
            run: "edit Golpe en la carcasa",
        },
        {
            content: "Confirm",
            trigger: ".modal button[name='action_confirm']",
            run: "click",
        },
        {
            content: "The order's chatter shows what was returned",
            trigger: ".o-mail-Message:contains('Return recorded')",
        },
    ],
});

registry.category("web_tour.tours").add("rental_return_overdue_tour", {
    steps: () => [
        {
            content: "The list opens on overdue rentals",
            trigger: ".o_searchview_facet:contains('Overdue')",
        },
        {
            content: "The overdue rental is listed",
            trigger: ".o_data_row:contains('Cliente de Tour Atrasado')",
        },
        {
            content: "Record its return from the list",
            trigger:
                ".o_data_row:contains('Cliente de Tour Atrasado') button[name='action_rental_return']",
            run: "click",
        },
        {
            content: "The return wizard opens",
            trigger: ".modal .o_data_row td[name='qty_pending']",
        },
        {
            content: "Close it without recording anything",
            trigger: ".modal .modal-footer button.btn-secondary",
            run: "click",
        },
        {
            content: "The wizard is closed",
            trigger: "body:not(:has(.modal))",
        },
    ],
});

registry.category("web_tour.tours").add("rental_return_charge_tour", {
    steps: () => [
        {
            content: "The charge is to review",
            trigger:
                ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='draft']",
        },
        {
            content: "Confirm it",
            trigger: ".o_form_view button[name='action_confirm']",
            run: "click",
        },
        {
            content: "It is confirmed",
            trigger:
                ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='confirmed']",
        },
        {
            content: "Waive part of it",
            trigger: ".o_form_view button[name='action_waive']",
            run: "click",
        },
        {
            content: "Choose a reduction",
            trigger: ".modal div[name='mode'] label:contains('Reduction')",
            run: "click",
        },
        {
            content: "New amount",
            trigger: ".modal div[name='new_amount'] input",
            run: "edit 800",
        },
        {
            content: "Category",
            trigger: ".modal div[name='category'] label:contains('Commercial gesture')",
            run: "click",
        },
        {
            content: "Reason",
            trigger: ".modal div[name='reason'] textarea",
            run: "edit Primer retraso del cliente",
        },
        {
            content: "Apply",
            trigger: ".modal button[name='action_apply']",
            run: "click",
        },
        {
            content: "The amount is reduced",
            trigger: ".o_form_view div[name='amount']:contains('800.00')",
        },
        {
            content: "Invoice the charge",
            trigger: ".o_form_view button[name='action_invoice']",
            run: "click",
        },
        {
            content: "The draft invoice opens, linked to the rental order",
            trigger: ".o_form_view button[name='action_view_rental_order']",
        },
    ],
});

registry.category("web_tour.tours").add("rental_return_extend_tour", {
    steps: () => [
        {
            content: "Extend the rental",
            trigger: ".o_form_view button[name='action_rental_extend']",
            run: "click",
        },
        {
            content: "Choose the new end date",
            trigger: ".modal div[name='end_date'] input",
            run: "edit 12/31/2099",
        },
        {
            content: "Create the quotation",
            trigger: ".modal button[name='action_create_quotation']",
            run: "click",
        },
        {
            content: "The quotation warns that past days are invoiced as rent",
            trigger: ".o_form_view div[name='rental_extension_past_banner']",
        },
    ],
});

registry.category("web_tour.tours").add("rental_return_legal_tour", {
    steps: () => [
        {
            content: "The legal settings show their sources",
            trigger: ".modal div[name='deposit_help']:contains('IAS 32')",
        },
        {
            content: "Choose the refundable guarantee",
            trigger:
                ".modal div[name='deposit'] label:contains('Refundable guarantee')",
            run: "click",
        },
        {
            content: "Choose no tax for compensation",
            trigger: ".modal div[name='compensation_tax_mode'] label:contains('None')",
            run: "click",
        },
        {
            content: "Save",
            trigger: ".modal button[name='action_save']",
            run: "click",
        },
        {
            content: "The dialog is closed",
            trigger: "body:not(:has(.modal))",
        },
    ],
});

registry.category("web_tour.tours").add("rental_return_settings_tour", {
    steps: () => [
        {
            content: "The return cut-off time is in the rental settings",
            trigger: "#rental_return_cutoff_setting input",
            run: "edit 17:30",
        },
        {
            content: "The reminders before the due date are next to the steps",
            trigger: "#rental_return_before_due_setting",
        },
        {
            content: "Save",
            trigger: "button.o_form_button_save",
            run: "click",
        },
        {
            content: "Saved",
            trigger:
                "body:not(:has(.o_dirty_warning)) #rental_return_cutoff_setting input:value(17:30)",
        },
    ],
});
