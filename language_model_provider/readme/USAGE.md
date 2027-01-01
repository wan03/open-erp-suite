- On a contact, tab *Sales & Purchase*, block *Language models*: tick *Exclude from
  processing with language models* when the person asks not to be processed; the
  exclusion covers the contacts of the same company. *Record consent* and *Withdraw
  consent* keep the date and the user, with a note in the chatter.
- *Settings > Technical > Language models > Request log* (or the button in the
  settings) shows one row per request, without its content: list, pivot by user and
  month, and graph. Each user sees their own rows; members of *Language models:
  manager* (and administrators) see every row of their companies.
- For developers: build a `LanguageModelRequest` (`tools/request.py`), call
  `provider._generate(request, company)` and catch `LanguageModelError`; show
  `error.user_message(env)`. Provider kinds add a value to `kind` with
  `selection_add`, defaults in `_kind_defaults()`, `_send_<kind>(request)` and
  `_test_connection_<kind>()`, and may use `_http_send()` and `_http_json()`.
