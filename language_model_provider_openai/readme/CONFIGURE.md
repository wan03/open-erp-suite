1. Go to *Settings > Technical > Language models > Providers* and create a provider of
   kind *Service compatible with the OpenAI API (with key)*. The address defaults to
   `https://api.openai.com/v1`, the location to *Service in another country* and the
   waiting time to 60 seconds. Change the address for another compatible service.
2. Type the model's name, the key, the currency and the prices per million input and
   output tokens from the service's own price list. Once saved, the key is never shown
   again; type a new one to replace it.
3. A provider in another country can only be used once the company has chosen, in
   *Settings > General Settings*, block *Language models*, whether data may be sent to
   services in another country.
4. Optionally adjust:
   - *Field for the maximum of tokens*: `max_completion_tokens` (default) or
     `max_tokens` for older compatible servers;
   - *Requested answer format*: *JSON schema* (default), *JSON object* or *None*, for
     services that do not accept structured answers;
   - *Ask the service not to store the requests (store: false)*: on by default.
5. Press *Test connection*: it asks the service for its list of models and says
   whether the model is offered. It sends no business data.

A key is only accepted with an `https://` address, unless the server is this same
machine (`localhost`). A self-hosted server on another machine of the network can be
used without a key over `http://`.
