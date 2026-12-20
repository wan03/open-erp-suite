/* R15-R20: the fiscal receipt step. Shows the fields of the chosen kind, and
 * submits the form from the checkout's main button. The server checks
 * everything again. */
import {Interaction} from "@web/public/interaction";
import {registry} from "@web/core/registry";

export class FiscalReceiptForm extends Interaction {
    static selector = "#l10n_do_ecf_fiscal_receipt_form";

    dynamicSelectors = {
        ...this.dynamicSelectors,
        _mainButtons: () =>
            document.querySelectorAll('[name="website_sale_main_button"]'),
    };

    dynamicContent = {
        _mainButtons: {"t-on-click.prevent": this.locked(this.submit, true)},
        "input[name=receipt_kind]": {"t-on-change": this.onKindChange},
        "input[name=credit_vat]": {"t-on-input": this.onCreditVatInput},
    };

    start() {
        this.onKindChange();
    }

    get kind() {
        return this.el.querySelector("input[name=receipt_kind]:checked")?.value;
    }

    onKindChange() {
        const kind = this.kind;
        for (const section of this.el.querySelectorAll(".o_l10n_do_ecf_kind_fields")) {
            const shown = section.dataset.kind === kind;
            section.classList.toggle("d-none", !shown);
            for (const input of section.querySelectorAll("input")) {
                input.required = shown;
            }
        }
    }

    /** R19 case 1: the legal name is read-only only for the customer's own ID. */
    onCreditVatInput(ev) {
        const lockedVat = ev.currentTarget.dataset.lockedVat;
        if (!lockedVat) {
            return;
        }
        const nameInput = this.el.querySelector("input[name=credit_name]");
        const hint = this.el.querySelector(".o_l10n_do_ecf_locked_hint");
        const own = ev.currentTarget.value.replace(/\D/g, "") === lockedVat;
        nameInput.readOnly = own;
        hint?.classList.toggle("d-none", !own);
    }

    submit() {
        this.el.submit();
    }
}

registry
    .category("public.interactions")
    .add("l10n_do_ecf_website_sale.fiscal_receipt", FiscalReceiptForm);
