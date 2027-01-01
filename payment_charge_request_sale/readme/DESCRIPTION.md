Lets a salesperson ask for payment of a quotation or a sales order, with the charges of
`payment_charge_request`.

**Cobrar** on a quotation or an order proposes what is due: the prepayment a quotation
needs before it can be confirmed, or the order's balance. Amounts already paid and
amounts asked for in other open charges are taken off. The customer is the order's
invoice address, and the concept names the document ("Cotización S00010" or "Pedido
S00010").

The payment is linked to the order. Community then confirms the quotation once the
prepayment is paid, counts the payment in the order's amount paid and, with automatic
invoicing on, invoices it. With automatic invoicing off, the company's charge invoice
policy decides: post the invoice Community would make (a down payment, or the final
invoice that deducts earlier down payments), prepare it as a draft, or leave the
payment on account.

A payment received without an order can later be assigned to one of the customer's
quotations or orders. It then counts in that order's amount paid and stays on account
until the order is invoiced.

The order form shows its charges and their net. A **Cobros** menu is added under Sales
› Orders.
