/* Issue #256: a system administrator without accounting rights changes an
 * unrelated option of the general settings and saves. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("contract_revenue_report_settings_tour", {
    url: "/odoo/settings",
    steps: () => [
        {
            content: "Change an option that has nothing to do with recurring revenue",
            trigger:
                '.o_field_widget[name="restrict_template_rendering"] input:not(:checked)',
            run: "click",
        },
        {
            content: "The change is not saved yet",
            trigger: ".o_dirty_warning",
        },
        {
            content: "Save the settings",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "The settings are saved",
            trigger:
                'body:not(:has(.o_dirty_warning)) .o_field_widget[name="restrict_template_rendering"] input:checked',
        },
    ],
});
