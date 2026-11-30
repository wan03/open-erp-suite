/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

    R5: click-to-call keeps the saved record the number was clicked on.
*/
import {PhoneField} from "@web/views/fields/phone/phone_field";
import {patch} from "@web/core/utils/patch";

patch(PhoneField.prototype, {
    onPhoneClick(ev) {
        if (!this.agent || !this.agent.agent) {
            // Softphone not connected: the tel: link works as before.
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        const record = this.props.record;
        this.agent.call({
            number: record.data[this.props.name],
            record:
                record.resId && record.resModel
                    ? {model: record.resModel, id: record.resId}
                    : false,
        });
    },
});
