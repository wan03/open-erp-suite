**For tests only. Do not install this addon on a database in use.**

It holds the tests of `contract_payment_token` that charge a saved payment method. They
need Community's demo payment provider (`payment_demo`), which `contract_payment_token`
does not depend on, so that databases using it do not get the demo provider.

The addon has no models, views or data. Other addons' tests (for example
`website_sale_contract`) can reuse its shared test data, `ContractChargeDemoCommon` in
`tests/common.py`.
