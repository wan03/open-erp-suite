/* Browser journeys of specs/rental_deposit_late_fee.md for rental_late_fee:
 * policies (R65), a policy on a category (R67), the return wizard with the
 * policy and the estimate (R14, R67, R76, T4, T10), the waiver in the
 * wizard (R77, T11), the overdue list and the rental form (R15, R76, T2),
 * the details of a charge (R74) and the settings (R66, R76). */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("rental_late_fee_policy_tour", {
    steps: () => [
        {
            content: "Create a policy",
            trigger: ".o_list_button_add",
            run: "click",
        },
        {
            content: "Name",
            trigger: ".o_form_view div[name='name'] input",
            run: "edit Andamios de tour por hora",
        },
        {
            content: "Per hour",
            trigger: ".o_form_view div[name='period'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Per hour",
            trigger: ".o_select_menu_menu .o_select_menu_item:contains('Per hour')",
            run: "click",
        },
        {
            content: "Rate",
            trigger: ".o_form_view div[name='rate'] input",
            run: "edit 100",
        },
        {
            content: "A cap per item",
            trigger: ".o_form_view div[name='cap_type'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Amount per item",
            trigger:
                ".o_select_menu_menu .o_select_menu_item:contains('Amount per item')",
            run: "click",
        },
        {
            content: "Cap value",
            trigger: ".o_form_view div[name='cap_value'] input",
            run: "edit 1000",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Saved",
            trigger: ".o_form_saved",
        },
        {
            content: "The breadcrumb shows the new policy",
            trigger: ".o_breadcrumb:contains('Andamios de tour por hora')",
        },
    ],
});

registry.category("web_tour.tours").add("rental_late_fee_category_tour", {
    steps: () => [
        {
            content: "The category form has a late-fee policy",
            trigger: ".o_form_view div[name='rental_late_fee_policy_id'] input",
            run: "edit Política de tour",
        },
        {
            content: "Choose it",
            trigger: ".o-autocomplete--dropdown-item:contains('Política de tour')",
            run: "click",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Saved",
            trigger: ".o_form_saved",
        },
    ],
});

registry.category("web_tour.tours").add("rental_late_fee_wizard_tour", {
    steps: () => [
        {
            content: "Open the return wizard from the rental order",
            trigger: ".o_form_view button[name='action_rental_return']",
            run: "click",
        },
        {
            content: "The wizard says which policy applies and where it comes from",
            trigger:
                ".modal .o_data_row td[name='late_fee_policy']:contains('Política de tour (from the product)')",
        },
        {
            content: "Edit the line",
            trigger: ".modal .o_data_row td[name='qty_good']",
            run: "click",
        },
        {
            content: "Two items back in good condition",
            trigger: ".modal .o_data_row td[name='qty_good'] input",
            run: "edit 2",
        },
        {
            content: "Leave the field",
            trigger: ".modal .o_data_row td[name='qty_pending']",
            run: "click",
        },
        {
            content: "The estimate shows before confirming",
            trigger:
                ".modal .o_data_row td[name='late_fee_estimate']:contains('200.00')",
        },
        {
            content: "Salespeople do not see the waiver",
            trigger: ".modal:not(:has(div[name='late_fee_waive']))",
        },
        {
            content: "Confirm",
            trigger: ".modal button[name='action_confirm']",
            run: "click",
        },
        {
            content: "The order's chatter lists the late-return charge",
            trigger: ".o-mail-Message:contains('Late return charge')",
        },
    ],
});

registry.category("web_tour.tours").add("rental_late_fee_waive_tour", {
    steps: () => [
        {
            content: "Open the return wizard from the rental order",
            trigger: ".o_form_view button[name='action_rental_return']",
            run: "click",
        },
        {
            content: "Edit the line",
            trigger: ".modal .o_data_row td[name='qty_good']",
            run: "click",
        },
        {
            content: "Two items back in good condition",
            trigger: ".modal .o_data_row td[name='qty_good'] input",
            run: "edit 2",
        },
        {
            content: "Do not charge lateness on this return",
            trigger: ".modal div[name='late_fee_waive'] input",
            run: "click",
        },
        {
            content: "Reason",
            trigger: ".modal div[name='late_fee_waive_reason'] textarea",
            run: "edit Retraso causado por nuestro transporte",
        },
        {
            content: "Confirm",
            trigger: ".modal button[name='action_confirm']",
            run: "click",
        },
        {
            content: "The wizard is closed",
            trigger: "body:not(:has(.modal))",
        },
        {
            content: "The waiver is in the order's chatter",
            trigger:
                ".o-mail-Message:contains('Retraso causado por nuestro transporte')",
        },
    ],
});

registry.category("web_tour.tours").add("rental_late_fee_overdue_tour", {
    steps: () => [
        {
            content: "The overdue list shows the estimated charge to date",
            trigger:
                ".o_data_row:contains('Cliente de Tour Lista') td[name='late_fee_estimate']:contains('200.00')",
        },
        {
            content: "Open the rental",
            trigger:
                ".o_data_row:contains('Cliente de Tour Lista') td[name='partner_id']",
            run: "click",
        },
        {
            content: "The rental form says where the policy comes from",
            trigger:
                ".o_form_view div[name='late_fee_policy_origin']:contains('from the product')",
        },
        {
            content: "and shows the estimate",
            trigger: ".o_form_view div[name='late_fee_estimate']:contains('200.00')",
        },
    ],
});

registry.category("web_tour.tours").add("rental_late_fee_charge_tour", {
    steps: () => [
        {
            content: "Open the late-return details",
            trigger: ".o_notebook a[name='late_fee']",
            run: "click",
        },
        {
            content: "The policy is shown",
            trigger:
                ".o_form_view div[name='late_policy_id']:contains('Política de tour')",
        },
        {
            content: "and the cap per item, applied",
            trigger: ".o_form_view div[name='late_cap_per_item']:contains('100.00')",
        },
        {
            content: "and the lateness",
            trigger: ".o_form_view div[name='late_duration']:contains(' h ')",
        },
    ],
});

registry.category("web_tour.tours").add("rental_late_fee_settings_tour", {
    steps: () => [
        {
            content: "The default late-fee policy is in the rental settings",
            trigger: "#rental_late_fee_policy_setting input",
            run: "edit Política de tour",
        },
        {
            content: "Choose it",
            trigger: ".o-autocomplete--dropdown-item:contains('Política de tour')",
            run: "click",
        },
        {
            content: "Show the estimate in reminders",
            trigger: "#rental_reminder_show_estimate_setting input[type='checkbox']",
            run: "click",
        },
        {
            content: "Save",
            trigger: "button.o_form_button_save",
            run: "click",
        },
        {
            content: "Saved",
            trigger:
                "body:not(:has(.o_dirty_warning)) #rental_late_fee_policy_setting input:value(Política de tour)",
        },
    ],
});
