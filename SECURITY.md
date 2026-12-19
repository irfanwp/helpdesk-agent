# Security

## Reporting a problem

Please don't open a public issue for a security problem. Use GitHub's
[private vulnerability reporting](https://github.com/irfanwp/helpdesk-agent/security/advisories/new)
instead. I'll reply within a week.

## What to know before you deploy it

- The staff page and the ticket API have no login. Keep the server on `127.0.0.1` (the default) or
  put it behind your own authentication.
- API keys are read from environment variables and are never logged or returned.
- Emails and phone numbers are masked before a message reaches the model. Names and street
  addresses typed into a message are not.
- Help articles and customer messages are sent to the model as data, and the system prompt tells it
  to ignore instructions inside them. That reduces prompt injection but can't rule it out, so the
  agent has no tools and can't change anything: the worst it can do is give a wrong answer.
