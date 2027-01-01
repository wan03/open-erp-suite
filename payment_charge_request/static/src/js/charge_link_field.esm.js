/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * R20: the link with Community's copy button; copying it marks the charge
 * as shared with the channel "Link".
 */
import {
    CopyClipboardCharField,
    copyClipboardCharField,
} from "@web/views/fields/copy_clipboard/copy_clipboard_field";
import {CopyButton} from "@web/core/copy_button/copy_button";
import {registry} from "@web/core/registry";

export class ChargeLinkCopyButton extends CopyButton {
    static props = {...CopyButton.props, onCopied: {type: Function, optional: true}};

    async onClick() {
        await super.onClick(...arguments);
        if (this.props.onCopied) {
            await this.props.onCopied();
        }
    }
}

export class ChargeLinkField extends CopyClipboardCharField {
    static template = "payment_charge_request.ChargeLinkField";
    static components = {
        ...CopyClipboardCharField.components,
        CopyButton: ChargeLinkCopyButton,
    };

    async onCopied() {
        const record = this.props.record;
        if (record.resId) {
            await this.env.services.orm.call(record.resModel, "action_link_copied", [
                [record.resId],
            ]);
        }
    }
}

export const chargeLinkField = {
    ...copyClipboardCharField,
    component: ChargeLinkField,
};

registry.category("fields").add("charge_link", chargeLinkField);
