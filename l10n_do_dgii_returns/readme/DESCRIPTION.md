This module computes the two monthly returns that Dominican companies file with DGII
(Dirección General de Impuestos Internos) through its Oficina Virtual:

- **IT-1**, the ITBIS return, with its **Anexo A** (operations by fiscal-number type,
  payment type and income type, withholdings suffered, ITBIS paid and the
  proportionality coefficient);
- **IR-17**, the return of other income-tax (ISR) withholdings, with its treaty annex
  **R9C**.

Every computed box comes from posted journal entries, with the same document, amount
and withholding rules as `l10n_do_dgii_formats` (606, 607, 609), so the returns agree
with the formats DGII checks them against. Each box shows the documents that make it
up; the return lists what does not add up before filing. Once filed, the accounting
manager posts the period's closing entry, which clears the ITBIS and withholding
balances into the amounts payable to DGII (or the credit carried forward) and sets the
tax lock date.

The module never contacts DGII: the user types the figures into the Oficina Virtual.
