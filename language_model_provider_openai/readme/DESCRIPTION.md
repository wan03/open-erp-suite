Adds the provider kind *Service compatible with the OpenAI API (with key)* to the
language model providers: a paid hosted service, or a self-hosted server, that accepts
the request format of OpenAI's Chat Completions API, reached with the business's own
key.

The kind sends exactly two messages (instructions and data), never tools, functions,
user identifiers or metadata, and by default asks the service not to store the
requests. The key travels only in the `Authorization` header, only over `https://`
(or to the same machine), and never appears in a log, an error message or a
notification. Redirects are never followed.
