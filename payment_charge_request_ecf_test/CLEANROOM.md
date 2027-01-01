# Clean-room record: payment_charge_request_ecf_test

- Spec: specs/payment_charge_request.md @ a72b195d42c05c244b4cd723e84a843079a0e317 (step
  6 of section 0.5: acceptance tests 80-82, on R57.1, R57.2 and R62 with `l10n_do_ecf`'s
  R9 and section D3); specs/l10n_do_ecf.md (R9, R131-R134) and DGII's e-CF XSDs under
  specs/l10n_do_ecf/xsd, read as the published standard the tests check against.
- Spec sources: specs/\_sources/payment_charge_request.md @
  a72b195d42c05c244b4cd723e84a843079a0e317 (not read by the implementation session)
- Spec session: c3dce7f1-a243-40f6-b35a-700c74820cc7, 2026-12-31
- Implementation session(s): 79c0d594-cd7e-4480-b6f7-342e118ba497, 2026-12-31;
  7674d01d-72a2-46f5-9044-500aee59ad0f, 2026-12-31 (tests 80 and 81 with a salesperson
  working in English, issue #308)
- Reused code: none copied. The tests use the test helpers of `l10n_do_ecf` (this
  repository, LGPL-3): its test certificate maker, its fake DGII server and its
  signature check, and the test data of `payment_charge_request_sale`.
- Licence: LGPL-3; dependencies `payment_charge_request_sale` and `l10n_do_ecf` (LGPL-3,
  this repository).
- Encountered forbidden material: none
