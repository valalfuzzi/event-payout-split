---
description: Ask about a closed event, then split the money between the hosts and draw the table.
---

# /payout

Help the user split the income of an event they co-hosted. Answer in the language they write in.

1. Ask, in one short message, only for what's missing:
   - Event name and date.
   - Hosts and each one's share in % (must add up to 100; 0% is fine).
   - Tickets: types, price and how many of each; who received the money (default: the first host).
   - Fees: platform and card fees (percent, per ticket, or a fixed amount) and whose account they came out of.
   - Shared costs: what, how much, who paid.
   - Currency: code, symbol, decimals (USD = 2, COP = 0).
2. Write the answers to `out/<event>.json` using the format in `examples/workshop.json`. Never invent an amount; if the user says "about 20", use 20 and say so.
3. Run `python3 payout.py out/<event>.json --png out/<event>.png`. If it prints an error, fix the JSON and run it again.
4. Open the PNG and look at it before showing it. Then give a two-line summary (income, fees, costs, profit), the transfers, and the PNG path.
5. If the user wants, draft a short message for each co-host with their amount. Don't send anything.
