/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
import {_t} from "@web/core/l10n/translation";
import {registry} from "@web/core/registry";

// S1-R4: /ventas in WhatsApp conversations
registry.category("discuss.channel_commands").add("ventas", {
    condition: ({store, thread}) =>
        Boolean(store.whatsapp_sales_command) && thread?.gateway?.type === "whatsapp",
    channel_types: ["gateway"],
    help: _t("Link this conversation to a lead (/ventas, or /ventas and a lead id)"),
    methodName: "execute_command_ventas",
});
