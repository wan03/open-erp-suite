/* Spec specs/crm_lead_suggestion.md, R54: a manager opens the request log, filters
 * the errors and the reused answers, and reads the pivot by user and month. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("language_model_provider_log_tour", {
    url: "/odoo/action-language_model_provider.language_model_request_action",
    steps: () => [
        {
            content: "The log lists the rows",
            trigger: ".o_list_view .o_data_row",
        },
        {
            content: "Open the search options",
            trigger: ".o_searchview_dropdown_toggler",
            run: "click",
        },
        {
            content: "Filter the errors",
            trigger: ".o_filter_menu .o-dropdown-item:contains('Errores')",
            run: "click",
        },
        {
            content: "Only the error row is listed",
            trigger:
                ".o_list_renderer:not(:has(.o_data_row:nth-child(2))) .o_data_row:contains('Error')",
        },
        {
            content: "Also filter the reused answers",
            trigger:
                ".o_filter_menu .o-dropdown-item:contains('Respuestas reutilizadas')",
            run: "click",
        },
        {
            content: "Two rows now",
            trigger:
                ".o_list_renderer:has(.o_data_row:nth-child(2)):not(:has(.o_data_row:nth-child(3)))",
        },
        {
            content: "The filter Este mes is offered",
            trigger: ".o_filter_menu .o-dropdown-item:contains('Este mes')",
        },
        {
            content: "The filter Mes anterior is offered",
            trigger: ".o_filter_menu .o-dropdown-item:contains('Mes anterior')",
        },
        {
            content: "The filter Rechazadas is offered",
            trigger: ".o_filter_menu .o-dropdown-item:contains('Rechazadas')",
        },
        {
            content: "The filter Mis solicitudes is offered",
            trigger: ".o_filter_menu .o-dropdown-item:contains('Mis solicitudes')",
        },
        {
            content: "Switch to the pivot",
            trigger: ".o_switch_view.o_pivot",
            run: "click",
        },
        {
            content: "Rows are grouped by user",
            trigger:
                ".o_pivot tbody .o_pivot_header_cell_closed:contains('Ana Prueba')",
        },
        {
            content: "Columns are grouped by month",
            // The requests are logged today
            trigger: `.o_pivot thead th:contains('${new Date().getFullYear()}')`,
        },
    ],
});
