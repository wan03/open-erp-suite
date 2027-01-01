Create the gateway in _Settings > Technical > Emails > Gateway_ (developer mode), with
type _WhatsApp_. Meta's values go in these fields of OCA's form:

| Meta (WhatsApp app)                  | Field of the gateway  |
| ------------------------------------ | --------------------- |
| Access token (permanent system user) | Token                 |
| Phone number ID                      | WhatsApp from phone   |
| WhatsApp Business Account ID         | WhatsApp account      |
| **App secret**                       | **Webhook secret**    |
| A verify token you choose yourself   | WhatsApp security key |
| Graph API version (27.0 by default)  | WhatsApp version      |

Choose a _Webhook key_, set a _Webhook user_ who is a gateway user and may post on your
documents, then click _Integrate webhook_. In Meta's app, enter the gateway's webhook
URL and your verify token, and subscribe the webhook fields `messages`,
`user_preferences` and `message_template_status_update`.

At the top of the _WhatsApp_ page, _New messages without a document_ says what a message
that reaches no document creates. This module only offers _Only in the conversation_;
the CRM and helpdesk modules add leads and tickets. A number serves sales or support,
never both: use two numbers for both.

The _WhatsApp_ page of the gateway also holds the consent policy (every template needs
an opt-in, or only marketing ones), the opt-out and opt-in keywords, the text sent back
after an opt-out, and how many days replies are copied to the document that last wrote.

A warning shows on the gateway when its Graph API version is about to stop working.

WhatsApp agents are the users of the _Gateway / User_ group. Consents are listed in
_Settings > Technical > Emails > WhatsApp consents_ and from the contact's _WhatsApp
consent_ button; they can be imported from a CSV file.
