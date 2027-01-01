Features that use language models (for example suggestions on opportunities) call
providers of this kind like any other: choose the provider where the feature asks for
one. The request log shows the tokens the service reports and their cost.

When the service refuses to answer, filters the answer, or asks to run a tool, the
answer is discarded and the user sees a short message in our own words. The service's
own error messages are never shown or stored: only the HTTP status and the service's
error code (for example `invalid_api_key`).
