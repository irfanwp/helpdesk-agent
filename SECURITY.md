# Security

## Reporting a problem

Please don't open a public issue for a security problem. Use GitHub's
[private vulnerability reporting](https://github.com/irfanwp/helpdesk-agent/security/advisories/new)
instead. I'll reply within a week.

## What to know before you deploy it

- Set `HELPDESK_STAFF_PASSWORD` before the server is reachable from other machines. Without it,
  the staff page and the ticket API, which show customer emails, have no login. With it, use
  HTTPS, since HTTP Basic sends the password with every request.
- API keys are read from environment variables and are never logged or returned.
- Emails and phone numbers are masked before a message reaches the model, and in the chat history
  sent with later messages. Names and street addresses typed into a message are not.
- Help articles and customer messages are sent to the model as data, and the system prompt tells it
  to ignore instructions inside them. That reduces prompt injection but can't rule it out, so the
  agent has no tools and can't change anything: the worst it can do is give a wrong answer.
