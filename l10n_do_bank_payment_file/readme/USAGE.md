**Set up**

1. In *Accounting > Configuration > Accounting > Payment Methods*, create (or open) a
   payment method with the technical method *Banesco (RD) payment file* on the bank
   journal whose bank account is your Banesco account, and make it selectable on
   partners, invoices and payment orders.
2. In its *Dominican Bank File* section, choose the transaction type (supplier payment
   or payroll) and the default channel for payments to other banks (ACH or instant
   payment). New orders start with a fixed execution date, because the file has one.
3. On each supplier bank account, set the bank (from the directory) and the *Dominican
   Account Type*, and trust the account for sending money. The supplier needs a tax ID
   (RNC or cédula).

**Pay**

1. Select vendor bills and use *Add to Payment/Debit Order*, or create a payment order
   with the Banesco method and add lines.
2. Set the execution date, check the *Interbank Channel* and confirm. Any problem is
   reported in one message; fix the data and confirm again.
3. Click *Generate Payment File* and download the `.txt` file.
4. In Banesco's online business banking, load the file with the option that creates a
   batch from a file, and approve the batch there before the execution date.
5. Back in the order, mark the file as uploaded: the payments are posted and the bills
   reconciled.

Banesco asks every company to send its first file to the bank for validation before the
first real payment, a few days ahead; the bank sends back the reasons if the file is
refused.
