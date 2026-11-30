/* Spec specs/website_storefront.md, acceptance tests 25 and 26 (R40): a website
 * designer fills in the business details for search engines in the website
 * settings, then adds opening hours; a line that closes before it opens is
 * refused. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("website_seo_structured_data_settings_tour", {
    url: "/odoo/action-website.action_website_configuration",
    steps: () => [
        {
            content: "Open the business types",
            trigger: "div[name='website_seo_business_type'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Choose Store",
            trigger: ".o_select_menu_menu .o_select_menu_item:text(Store)",
            run: "click",
        },
        {
            content: "Type the price range",
            trigger: "div[name='website_seo_price_range'] input",
            run: "edit RD$$",
        },
        {
            content: "Returns accepted within a number of days",
            trigger: "div[name='website_seo_return_policy'] input[data-value='finite']",
            run: "click",
        },
        {
            content: "Thirty days",
            trigger: "div[name='website_seo_return_days'] input",
            run: "edit 30",
        },
        {
            content: "The customer pays return shipping",
            trigger: "div[name='website_seo_return_fees'] input[data-value='customer']",
            run: "click",
        },
        {
            content: "Save the settings (the page reloads)",
            trigger: ".o_form_button_save",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The saved settings are shown",
            trigger: "div[name='website_seo_price_range'] input:value(RD$$)",
        },
        {
            content: "Open the opening hours",
            trigger: "button[name='action_website_seo_opening_hours']",
            run: "click",
        },
        {
            content: "Add a line",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "Opens at 18:00",
            trigger: ".o_data_row.o_selected_row div[name='opens'] input",
            run: "edit 18:00",
        },
        {
            content: "Closes at 09:00",
            trigger: ".o_data_row.o_selected_row div[name='closes'] input",
            run: "edit 09:00",
        },
        {
            content: "Save the line",
            trigger: ".o_list_button_save",
            run: "click",
        },
        {
            content: "The line is refused",
            trigger: ".modal:contains(Closing time must be after opening time.)",
        },
        {
            content: "Close the message",
            trigger: ".modal .modal-footer .btn-primary",
            run: "click",
        },
        {
            content: "Opens at 08:00",
            trigger: ".o_data_row.o_selected_row div[name='opens'] input",
            run: "edit 08:00",
        },
        {
            content: "Closes at 18:00",
            trigger: ".o_data_row.o_selected_row div[name='closes'] input",
            run: "edit 18:00",
        },
        {
            content: "Save the line again",
            trigger: ".o_list_button_save",
            run: "click",
        },
        {
            content: "The line is saved",
            trigger:
                ".o_list_view:not(:has(.o_selected_row)) .o_data_row td[name='closes']:contains(18:00)",
        },
    ],
});
