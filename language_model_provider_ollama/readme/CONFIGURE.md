1. Install Ollama on a server of the business and pull a model, for example
   `ollama pull llama3.2`.
2. Go to *Settings > Technical > Language models > Providers* and create a provider of
   kind *Ollama (own server)*. The address defaults to `http://localhost:11434`, the
   location to *On our own servers*, the waiting time to 120 seconds and the prices to
   0.
3. Type the model's name as Ollama lists it (`llama3.2` also finds `llama3.2:latest`).
4. Optionally set:
   - *Context size (tokens)*: how much text the model reads at once (8192 by default;
     Ollama's own default is smaller). 0 leaves Ollama's default.
   - *Keep the model loaded*: how long Ollama keeps the model in memory after a
     request, for example `5m`. Empty leaves Ollama's default.
5. Press *Test connection*: it asks the server for its version and its list of models,
   and says whether the model is installed. It sends no business data.

The key field is hidden for this kind: an Ollama provider never sends a key. If
Ollama runs on another machine, use an address on the business's own network, and
remember that the request travels unencrypted over `http://` unless you put a proxy
with TLS in front of it.
