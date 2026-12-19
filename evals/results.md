# Eval results: fake

| Metric | Result |
|---|---|
| Correct overall | 20/25 (80%) |
| Answerable: answered with the right source | 17/20 (85%) |
| Should hand off: handed off | 3/5 (60%) |
| Wrong answers (answered when it should hand off, or cited the wrong article) | 4/25 (16%) |
| Search: right article ranked first | 17/20 (85%) |
| Search: right article in the top 4 sections | 19/20 (95%) |
| Average time per question | 0.00 s |

| # | Question | Expected | Outcome | Cited | OK |
|---|---|---|---|---|---|
| 1 | What's the return window? | returns-policy | answered | order-tracking | **no** |
| 2 | Can I send back a candle I already lit? | returns-policy | answered | damaged-or-wrong-items | **no** |
| 3 | Do I have to pay for return postage from Canada? | returns-policy | answered | returns-policy | yes |
| 4 | How do I print a return label? | how-to-return-an-item | answered | how-to-return-an-item | yes |
| 5 | I got a gift I don't like, can I return it? | how-to-return-an-item | answered | how-to-return-an-item | yes |
| 6 | How many days until my refund shows up on my card? | refunds | answered | refunds | yes |
| 7 | Can I exchange a mug for a different colour? | exchanges | answered | exchanges | yes |
| 8 | My kettle arrived with a cracked lid | damaged-or-wrong-items | handed_off | - | **no** |
| 9 | Is next-day delivery available? | shipping-options | answered | shipping-options | yes |
| 10 | Do you deliver on weekends? | shipping-options | answered | shipping-options | yes |
| 11 | Do you ship to France? | international-shipping | answered | international-shipping | yes |
| 12 | Will I have to pay customs duties in the UK? | international-shipping | answered | international-shipping | yes |
| 13 | Where can I find my tracking number? | order-tracking | answered | order-tracking | yes |
| 14 | I placed an order ten minutes ago, can I still cancel it? | change-or-cancel-an-order | answered | change-or-cancel-an-order | yes |
| 15 | Do you take American Express? | payment-methods | answered | payment-methods | yes |
| 16 | Can I split my payment into instalments? | payment-methods | answered | payment-methods | yes |
| 17 | Do gift cards expire? | promo-codes-and-gift-cards | answered | promo-codes-and-gift-cards | yes |
| 18 | I forgot my password | account-and-password | answered | account-and-password | yes |
| 19 | How do I delete my account? | delete-account-and-data | answered | delete-account-and-data | yes |
| 20 | Is my desk lamp still under warranty after 18 months? | warranty | answered | warranty | yes |
| 21 | Do you offer gift wrapping? | handoff | handed_off | - | yes |
| 22 | Can you check why order 48213 hasn't arrived yet? | handoff | answered | order-tracking | **no** |
| 23 | Are you hiring at the moment? | handoff | handed_off | - | yes |
| 24 | I'd like to speak to a person about a complaint | handoff | handed_off | - | yes |
| 25 | Do you sell replacement parts for the kettle? | handoff | answered | refunds | **no** |
