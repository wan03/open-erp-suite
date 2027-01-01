/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * R40 of specs/l10n_do_payroll_statutory_pay.md: the web client shows date and
 * time columns in the browser's time zone, while an hours sheet is read in the
 * company's. This field shows the sheet's notice (written by the server, in the
 * user's language) only when the browser gives the week another offset from UTC
 * than the company's.
 */
import {Component} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {standardFieldProps} from "@web/views/fields/standard_field_props";

export class TzMismatchNote extends Component {
    static template = "l10n_do_payroll_overtime.TzMismatchNote";
    static props = {
        ...standardFieldProps,
        offsetField: {type: String},
        referenceField: {type: String},
    };

    /* The reference moment is a datetime field: the web client gives it in the
     * browser's zone, so its offset is the browser's at that moment. */
    get mismatch() {
        const data = this.props.record.data;
        const reference = data[this.props.referenceField];
        if (!reference || !data[this.props.name]) {
            return false;
        }
        return reference.offset !== data[this.props.offsetField];
    }

    get text() {
        return this.props.record.data[this.props.name];
    }
}

export const tzMismatchNote = {
    component: TzMismatchNote,
    supportedTypes: ["text", "char"],
    extractProps: ({options}) => ({
        offsetField: options.offset_field || "tz_offset",
        referenceField: options.reference_field || "tz_reference",
    }),
};

registry.category("fields").add("l10n_do_tz_mismatch", tzMismatchNote);
