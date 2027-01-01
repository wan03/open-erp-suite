/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
import {_t} from "@web/core/l10n/translation";
import {registry} from "@web/core/registry";

// R26: /soporte in WhatsApp conversations
registry.category("discuss.channel_commands").add("soporte", {
    condition: ({store, thread}) =>
        Boolean(store.whatsapp_support_command) && thread?.gateway?.type === "whatsapp",
    channel_types: ["gateway"],
    help: _t(
        "Link this conversation to a ticket (/soporte, or /soporte and a ticket number)"
    ),
    methodName: "execute_command_soporte",
});
