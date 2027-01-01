Adds a page *Suggestions* to opportunities. A salesperson presses a button and gets
three texts from a language model that the business chooses and pays for itself
(through the providers of `language_model_provider`):

- a proposed next step;
- a short summary of the conversation so far;
- a draft reply to the customer.

The salesperson reads and edits them, can turn the next step into an activity and the
draft into a reply in the usual mail composer, and can rate each suggestion. Nothing is
sent to the model until a person presses the button, and nothing reaches a customer
until a person sends it from the composer.

Customer messages are treated as untrusted text: they are sent between markers that they
cannot fake, the model gets no tools, and its answer is stored and shown only as plain
text. It never changes a record, chooses an action or reaches a customer by itself.
