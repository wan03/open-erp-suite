Features that use language models (for example suggestions on opportunities) call
providers of this kind like any other: choose an Ollama provider where the feature asks
for one. The request log shows the tokens Ollama reports; the cost is 0 unless you set
prices.

If the server does not answer within the waiting time, or answers with errors several
times in a row, the provider pauses for a few minutes (*Failures in a row before
pausing*, *Pause minutes*). Ollama's own error texts are never shown or stored: only
the HTTP status.
