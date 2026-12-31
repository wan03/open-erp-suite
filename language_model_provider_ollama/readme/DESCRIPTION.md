Adds the provider kind *Ollama (own server)* to the language model providers: a model
that runs on a server of the business, reached through Ollama's HTTP API. Nothing
leaves the business's own machines, and there is no key to manage.

The kind sends exactly two messages (instructions and data), never tools, images or
earlier answers, and asks for a single answer (no streaming). When a feature asks for
a structured answer, the server is told the JSON schema the answer must follow.
