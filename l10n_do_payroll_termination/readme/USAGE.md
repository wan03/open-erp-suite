1. As payroll officer or manager, open **Nómina › Terminaciones** and create a record:
   the employee, the communication date and the termination date (the last day of the
   contract).
2. Read the table of what each reason pays and choose the reason. For art. 82 choose its
   ordinal; for a retirement, say whether the worker has a contributory pension. Nothing
   is chosen for you.
3. Fill in the date the Ministry of Labour was informed and the references of the
   supporting documents. For the death of the worker (art. 82, ordinal 2), enter the
   payees in the tab **Beneficiarios**, with their identity document and share; the
   shares add up to 100 %.
4. Press **Confirmar**. A termination with notice by the employer communicated during
   the worker's vacation (a leave type with TSS change code `VC`), sick leave or
   maternity leave is refused; missing references or payees are named. Warnings do not
   stop the confirmation.
5. On a confirmed record, **Certificado de trabajo** prints the work certificate.
6. Confirming the record makes the draft settlement. The button on the record opens it;
   the tab **Liquidación** of the payslip shows the service, the last year's ordinary
   salary, the average daily wage and the deadline. When a legal decision is not
   answered or a month's ordinary salary is missing, the confirmation stops and names
   it: a payroll manager answers the decision or enters the salary history, then
   confirm again. After a settlement is reversed, **Crear liquidación** makes it again.
7. Check the settlement, set its pay date and confirm it. Its entry credits the net pay
   to account 21010600 with the employee (or the payees) as partner.
8. Pay the net pay as any payable of the payroll: a bank payment or a payment batch (for
   example with `payroll_payment_batch` or `account_payment_batch_oca`, when installed)
   reconciled with the settlement's line on 21010600. This module depends on none of
   them: it reads the reconciliation, so any payment that settles the line marks the
   record "Pagada" with the payment date; undoing the reconciliation returns it to
   "Liquidada".
9. Paid after the deadline, the record shows the late days not paid yet: **Crear
   complemento por atraso** makes the off-cycle payslip that pays them.
10. **Liquidación de prestaciones laborales** prints the settlement document, and
    **Constancia de salario de Navidad** the Christmas salary statement.
