[Español](README.es.md) · **English**

![Event payout split](assets/banner-en.png)

# event-payout-split

Works out who gets what when a co-hosted event or workshop closes, and draws a table you can send to your co-hosts.

## What this is

You give it the tickets you sold, the platform and card fees, the shared costs and each host's share. It tells you each person's payout and who sends money to whom, and it checks that every cent adds up. It works with any currency: dollars with cents, pesos with no decimals, whatever you use.

## The problem it solves

After a workshop with two or three hosts, someone opens a spreadsheet to figure out who paid for the venue, who took the cash at the door, what the ticket platform kept, and how much each person gets. A rounding slip leaves a cent missing, or someone gets paid back twice for the snacks. This does the math the same way every time, and it stops with an error if the numbers don't add up.

## What's inside

- `payout.py`: the calculator. One file, nothing to install for the math.
- `examples/workshop.json`: an invented workshop in USD (Ana, Bea and Cleo are made up). `examples/workshop-cop.json` is the same idea in Colombian pesos, with no decimals.
- `tests/`: checks for rounding, fees and odd cases like zero income.
- `.claude/commands/payout.md`: optional. In Claude Code, type `/payout` and it asks you the questions and runs everything.

## How to install it

1. Download this repo (green **Code** button, then **Download ZIP**) and unzip it. You need Python 3: Macs and most Linux computers already have it; on Windows, get it at [python.org](https://www.python.org/downloads/).
2. Optional, only for the PNG table: open a terminal (the app where you type commands) in the folder and run `python3 -m pip install pillow`.
3. Copy `examples/workshop.json`, change it to your event, and run:

```bash
python3 payout.py my-event.json --png out/my-event.png
```

**You'll know it worked when** the terminal shows the table and a line that starts with `Check:` and ends with `OK`, and the PNG is in the `out` folder.

## See it in action

![Payout table for the invented watercolor workshop](assets/example.png)

In the invented example, 22 tickets bring in $700. Fees take $54.98 and shared costs take $299.55. The profit is split 50/30/20, and each host also gets back what they paid out of pocket. Ana collected most of the money, so she sends Bea and Cleo their part.

```mermaid
flowchart LR
  A[Tickets] --> B[minus fees]
  B --> C[minus shared costs]
  C --> D[profit split by %]
  D --> E[plus what each host paid]
  E --> F[who sends whom]
```

It's safe because it runs on your computer, makes no network calls, and nothing you type leaves your machine. It's a calculator, not accounting or tax advice.

<details>
<summary>Technical background</summary>

- **Stack:** Python 3.9+, standard library only. Pillow for the PNG (optional).
- **How it works:** every amount becomes an integer in the currency's smallest unit (cents, or whole pesos when `decimals` is 0), parsed with `decimal`, never floats. Percent fees round half up. The profit is split with the largest remainder method, so the parts always add up to the total: a leftover cent goes to the biggest remainder, ties to the host listed first. A loss is split the same way.
- **Input:** the format is in the docstring at the top of `payout.py`. A fee can be a percent, an amount per ticket, a fixed amount, or any mix. By default a fee applies to the tickets collected by the host whose account it came out of; `applies_to` picks ticket lines by name.
- **The check:** payouts must equal tickets minus fees, and the money each host already holds must add up to the same number. If either fails, it exits with an error instead of printing a wrong table.
- **Limitations:** one currency per event. Shares are fixed percentages of the profit, so tiered deals ("Ana gets the first $200, then 50/50") aren't supported.
- **Tests:** `python3 -m unittest discover -s tests`. The PNG test skips if Pillow isn't installed.

</details>

## Questions and next steps

- Shared as-is: open an issue and I'll look when I can.
- MIT license.

## More tools like this

I publish free tools like this one in my newsletter, [Val en Nerd Heart](https://valatnerdheart.substack.com) (in Spanish).

## Who made it

Me, [Valeria Alfuzzi](https://www.valeriaalfuzzi.com), a Notion consultant and AI systems architect at [Nerd Heart](https://nerdheart.net). If you want something like this for your business, or have an idea to make it better, email me at [team@nerdheart.net](mailto:team@nerdheart.net) or visit [valeriaalfuzzi.com](https://www.valeriaalfuzzi.com).
