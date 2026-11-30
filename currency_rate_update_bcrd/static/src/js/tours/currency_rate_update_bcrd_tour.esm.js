/* Spec specs/currency_rate_update_bcrd.md, acceptance test 16 (R40, R41, R42):
 * an accounting manager sets up the BCRD provider and loads two days of rates. */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const openProviders = [
    {
        content: "Open the configuration menu",
        trigger: 'button[data-menu-xmlid="account.menu_finance_configuration"]',
        run: "click",
    },
    {
        content: "Open the rate providers",
        trigger:
            'a[data-menu-xmlid="currency_rate_update.menu_res_currency_rate_provider"]',
        run: "click",
    },
    {
        content: "The provider list is open",
        trigger: '.o_breadcrumb:contains("Currency Rates Providers")',
    },
];

function pickService(label) {
    return [
        {
            content: "Open the service choices",
            trigger:
                'div[name="service"] input, div[name="service"] .o_select_menu_toggler',
            run: "click",
        },
        {
            content: `Choose ${label}`,
            trigger: `.o_select_menu_item:contains("${label}")`,
            run: "click",
        },
    ];
}

function addCurrency(code) {
    return [
        {
            content: `Type ${code}`,
            trigger: 'div[name="currency_ids"] input',
            run: `edit ${code}`,
        },
        {
            content: `Pick ${code}`,
            trigger: `.o-autocomplete--dropdown-item a:text(${code})`,
            run: "click",
        },
        {
            content: `${code} is added`,
            trigger: `div[name="currency_ids"] .o_tag:contains("${code}")`,
        },
    ];
}

function setDate(field, value) {
    return [
        {
            content: `Open the ${field} input`,
            trigger: `.modal div[name="${field}"] button, .modal div[name="${field}"] input`,
            run: "click",
        },
        {
            content: `${field}: ${value}`,
            trigger: `.modal div[name="${field}"] input`,
            run: `edit ${value}`,
        },
        {
            content: `Confirm ${field}`,
            trigger: `.modal div[name="${field}"] input`,
            run: "press Enter",
        },
    ];
}

registry.category("web_tour.tours").add("currency_rate_update_bcrd_tour", {
    url: "/odoo",
    steps: () => [
        ...stepUtils.goToAppSteps("account.menu_finance", "Open invoicing"),
        ...openProviders,
        {
            content: "Create a provider",
            trigger: ".o_list_button_add",
            run: "click",
        },
        ...pickService("Banco Central de la República Dominicana"),
        ...addCurrency("USD"),
        ...addCurrency("EUR"),
        {
            content: "The date rule shows its default",
            trigger:
                'div[name="bcrd_date_rule"] input:value("Day it is used"), div[name="bcrd_date_rule"]:contains("Day it is used")',
        },
        {
            content: "The USD side shows its default",
            trigger:
                'div[name="bcrd_usd_side"] input:value("Buy"), div[name="bcrd_usd_side"]:contains("Buy")',
        },
        {
            content: "The source note names BCRD",
            trigger:
                'div[name="bcrd_source"] a[href="https://www.bancentral.gov.do/a/d/2538-mercado-cambiario"]',
        },
        ...stepUtils.saveForm(),
        {
            content: "Back to the providers",
            trigger: ".o_breadcrumb .o_back_button a, .o_breadcrumb li a",
            run: "click",
        },
        {
            content: "Open the other provider",
            trigger: '.o_data_row td[name="service"]:contains("None")',
            run: "click",
        },
        ...pickService("European Central Bank"),
        {
            content: "The BCRD settings and note are not shown for ECB",
            trigger:
                '.o_form_view div[name="service"]:contains("European Central Bank"), .o_form_view div[name="service"] input:value("European Central Bank")',
        },
        {
            content: "No BCRD field in the ECB form",
            trigger:
                '.o_form_view:not(:has(div[name="bcrd_date_rule"])):not(:has(div[name="bcrd_usd_side"])):not(:has(div[name="bcrd_source"]))',
        },
        ...stepUtils.saveForm(),
        {
            content: "Back to the providers",
            trigger: ".o_breadcrumb .o_back_button a, .o_breadcrumb li a",
            run: "click",
        },
        {
            content: "Open the BCRD provider",
            trigger: '.o_data_row td[name="service"]:contains("Banco Central")',
            run: "click",
        },
        {
            content: "Start the update wizard",
            trigger: '.o_form_view button:contains("Update Rates Now")',
            run: "click",
        },
        ...setDate("date_from", "11/05/2026"),
        ...setDate("date_to", "11/06/2026"),
        {
            content: "Update",
            trigger: '.modal button[name="action_update"]',
            run: "click",
        },
        {
            content: "The wizard is closed",
            trigger: "body:not(:has(.modal))",
        },
        {
            content: "Open the configuration menu",
            trigger: 'button[data-menu-xmlid="account.menu_finance_configuration"]',
            run: "click",
        },
        {
            content: "Open the currencies",
            trigger: 'a[data-menu-xmlid="account.menu_action_currency_form"]',
            run: "click",
        },
        {
            content: "The currency list is open",
            trigger: '.o_breadcrumb:contains("Currencies")',
        },
        {
            content: "Search USD",
            trigger: ".o_searchview_input",
            run: "edit USD",
        },
        {
            content: "Apply the search",
            trigger: ".o_searchview_input",
            run: "press Enter",
        },
        {
            content: "Open USD",
            trigger: '.o_data_row td[name="name"]:contains("USD")',
            run: "click",
        },
        {
            content: "The rates list shows the rate stored for 2026-11-06",
            trigger:
                'div[name="rate_ids"] .o_data_row td[name="name"]:contains("Nov 6")',
        },
    ],
});
