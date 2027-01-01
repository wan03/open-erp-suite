This module defines the action of a website form to create a helpdesk ticket.

Visitors who are not signed in can open a ticket from any page that holds a
form with the "Create a Ticket" action. The form only offers the support teams
marked "Show in website form" and the categories shown in the portal; a team or
category the form may not use is ignored on the server too, so internal teams
are never revealed or used. The form goes through Community's captcha hook
(`google_recaptcha`, `website_cf_turnstile`) when one of those modules is
configured, and each visitor may send a limited number of tickets per hour.
