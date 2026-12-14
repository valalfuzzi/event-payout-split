"""Event payout split: who gets what when a co-hosted event closes.

Reads a small JSON file with the tickets, the platform/payment fees, the shared
costs and each host's agreed share. Works out each host's payout, checks that
every cent is accounted for, prints the result and (optionally) draws a PNG
table you can send to your co-hosts.

    python3 payout.py examples/workshop.json --png out/workshop.png

All math uses integers in the currency's smallest unit (cents for USD, pesos
for COP), so nothing gets lost to floating point. Pillow is only needed for
the PNG.

Input format (see examples/workshop.json):

    {
      "event": "Watercolor workshop",
      "date": "2026-03-14",                       # optional
      "currency": {"code": "USD", "symbol": "$", "decimals": 2,
                   "thousands_sep": ",", "decimal_sep": "."},
      "hosts": [{"name": "Ana", "share": 50}, {"name": "Bea", "share": 50}],
      "collected_by": "Ana",                      # default: first host
      "tickets": [{"label": "Regular", "price": "35.00", "quantity": 12,
                   "collected_by": "Ana"}],       # collected_by optional
      "fees": [{"label": "Card processing", "percent": "2.9",
                "per_ticket": "0.30", "fixed": "0",
                "charged_to": "Ana",              # default: collected_by
                "applies_to": ["Regular"]}],      # default: tickets that person collected
      "costs": [{"label": "Venue", "amount": "150.00", "paid_by": "Bea"}]
    }

Shares are percentages and must add up to exactly 100. A host can have 0%.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path


class PayoutError(ValueError):
    """The input doesn't make sense, or the numbers don't add up."""


# ---------------------------------------------------------------- currency


@dataclass(frozen=True)
class Currency:
    code: str = "USD"
    symbol: str = "$"
    decimals: int = 2
    thousands_sep: str = ","
    decimal_sep: str = "."

    @classmethod
    def from_dict(cls, data: dict | None) -> "Currency":
        data = data or {}
        decimals = int(data.get("decimals", 2))
        if not 0 <= decimals <= 4:
            raise PayoutError("currency.decimals must be between 0 and 4")
        return cls(
            code=str(data.get("code", "USD")),
            symbol=str(data.get("symbol", "$")),
            decimals=decimals,
            thousands_sep=str(data.get("thousands_sep", ",")),
            decimal_sep=str(data.get("decimal_sep", ".")),
        )

    @property
    def unit(self) -> int:
        return 10 ** self.decimals

    def to_minor(self, value, what: str = "amount") -> int:
        """'25.50' -> 2550 (with 2 decimals). Rejects more decimals than the currency has."""
        try:
            d = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise PayoutError(f"{what}: '{value}' is not a number") from None
        minor = d * self.unit
        if minor != minor.to_integral_value():
            raise PayoutError(
                f"{what}: '{value}' has more than {self.decimals} decimal places"
            )
        return int(minor)

    def fmt(self, minor: int, sign: bool = False) -> str:
        """2550 -> '$25.50'; with sign: '+$25.50' / '-$25.50'."""
        whole, frac = divmod(abs(minor), self.unit)
        text = f"{whole:,}".replace(",", self.thousands_sep)
        if self.decimals:
            text += self.decimal_sep + str(frac).zfill(self.decimals)
        text = self.symbol + text
        if minor < 0:
            return "-" + text
        if sign and minor > 0:
            return "+" + text
        return text


def round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def to_decimal(value, what: str) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise PayoutError(f"{what}: '{value}' is not a number") from None


def split_by_shares(total: int, shares: list[Decimal]) -> list[int]:
    """Split an integer amount by percentages so the parts add up exactly.

    Largest remainder method: everyone gets the rounded-down part, then the
    leftover units go one by one to the biggest remainders (ties: list order).
    Works for negative totals (a loss) by splitting the absolute value.
    """
    if not shares:
        return []
    sign = -1 if total < 0 else 1
    amount = abs(total)
    exact = [Decimal(amount) * s / Decimal(100) for s in shares]
    parts = [int(e) for e in exact]  # floor, values are >= 0
    leftover = amount - sum(parts)
    order = sorted(range(len(shares)), key=lambda i: (-(exact[i] - parts[i]), i))
    for i in order[:leftover]:
        parts[i] += 1
    return [sign * p for p in parts]


# ---------------------------------------------------------------- model


@dataclass
class Row:
    label: str
    cells: dict[str, int] = field(default_factory=dict)


@dataclass
class Payout:
    event: str
    date: str
    currency: Currency
    hosts: list[str]
    shares: dict[str, Decimal]
    ticket_lines: list[tuple[str, int]]   # (label, amount)
    tickets_sold: int
    gross: int
    fee_lines: list[tuple[str, int]]
    fees: int
    cost_lines: list[tuple[str, int]]
    costs: int
    profit: int
    rows: list[Row]                       # what each host is owed, line by line
    payouts: dict[str, int]               # total each host should end up with
    held: dict[str, int]                  # money each host already has
    balances: dict[str, int]              # payout - held (+ receives, - sends)
    transfers: list[tuple[str, str, int]]  # (from, to, amount)


def calculate(data: dict) -> Payout:
    cur = Currency.from_dict(data.get("currency"))

    hosts_in = data.get("hosts") or []
    if not hosts_in:
        raise PayoutError("add at least one host")
    hosts = [str(h["name"]).strip() for h in hosts_in]
    if len(set(hosts)) != len(hosts):
        raise PayoutError("host names must be different")
    shares = {}
    for h in hosts_in:
        s = to_decimal(h.get("share", 0), f"share of {h['name']}")
        if s < 0:
            raise PayoutError(f"share of {h['name']} can't be negative")
        shares[str(h["name"]).strip()] = s
    if sum(shares.values()) != 100:
        raise PayoutError(
            f"shares add up to {sum(shares.values())}%, they must add up to 100%"
        )

    def check_host(name, where: str) -> str:
        if name not in hosts:
            raise PayoutError(f"{where}: '{name}' is not one of the hosts ({', '.join(hosts)})")
        return name

    default_holder = check_host(data.get("collected_by", hosts[0]), "collected_by")

    # Tickets
    ticket_lines = []
    tickets = []  # (label, qty, amount, collector)
    for t in data.get("tickets", []):
        label = str(t.get("label", "Tickets"))
        price = cur.to_minor(t.get("price", 0), f"price of '{label}'")
        qty = int(t.get("quantity", 0))
        if price < 0 or qty < 0:
            raise PayoutError(f"'{label}': price and quantity can't be negative")
        collector = check_host(t.get("collected_by", default_holder), f"ticket '{label}'")
        amount = price * qty
        tickets.append((label, qty, amount, collector))
        ticket_lines.append((f"{label}: {qty} x {cur.fmt(price)}", amount))
    gross = sum(t[2] for t in tickets)
    sold = sum(t[1] for t in tickets)

    held = {h: 0 for h in hosts}
    for _, _, amount, collector in tickets:
        held[collector] += amount

    # Fees: taken out before the money reaches whoever collected it
    fee_lines = []
    for f in data.get("fees", []):
        label = str(f.get("label", "Fee"))
        charged = check_host(f.get("charged_to", default_holder), f"fee '{label}'")
        names = f.get("applies_to")
        if names is None:
            base = [t for t in tickets if t[3] == charged]
        else:
            known = {t[0] for t in tickets}
            for n in names:
                if n not in known:
                    raise PayoutError(f"fee '{label}': no ticket line called '{n}'")
            base = [t for t in tickets if t[0] in names]
        base_amount = sum(t[2] for t in base)
        base_qty = sum(t[1] for t in base)
        percent = to_decimal(f.get("percent", 0), f"percent of '{label}'")
        per_ticket = cur.to_minor(f.get("per_ticket", 0), f"per_ticket of '{label}'")
        fixed = cur.to_minor(f.get("fixed", 0), f"fixed of '{label}'")
        if percent < 0 or per_ticket < 0 or fixed < 0:
            raise PayoutError(f"fee '{label}' can't be negative")
        amount = round_half_up(Decimal(base_amount) * percent / 100) + per_ticket * base_qty + fixed
        held[charged] -= amount
        fee_lines.append((label, amount))
    fees = sum(a for _, a in fee_lines)

    # Shared costs, paid back to whoever paid them
    cost_lines = []
    reimbursements = []
    for c in data.get("costs", []):
        label = str(c.get("label", "Cost"))
        amount = cur.to_minor(c.get("amount", 0), f"cost '{label}'")
        if amount < 0:
            raise PayoutError(f"cost '{label}' can't be negative")
        payer = check_host(c.get("paid_by", default_holder), f"cost '{label}'")
        cost_lines.append((f"{label} (paid by {payer})", amount))
        reimbursements.append((label, payer, amount))
    costs = sum(a for _, a in cost_lines)

    profit = gross - fees - costs

    rows = []
    split = split_by_shares(profit, [shares[h] for h in hosts])
    rows.append(Row("Share of the profit" if profit >= 0 else "Share of the loss",
                    dict(zip(hosts, split))))
    for label, payer, amount in reimbursements:
        rows.append(Row(f"Paid back: {label}", {payer: amount}))

    payouts = {h: sum(r.cells.get(h, 0) for r in rows) for h in hosts}

    # The check: every cent that came in is either a fee or someone's payout.
    if sum(payouts.values()) != gross - fees:
        raise PayoutError(
            f"numbers don't add up: payouts {sum(payouts.values())} vs "
            f"money in hand {gross - fees}"
        )
    if sum(held.values()) != gross - fees:
        raise PayoutError("numbers don't add up: money held doesn't match income minus fees")

    balances = {h: payouts[h] - held[h] for h in hosts}
    transfers = settle(hosts, balances)

    return Payout(
        event=str(data.get("event", "Event")),
        date=str(data.get("date", "")),
        currency=cur,
        hosts=hosts,
        shares=shares,
        ticket_lines=ticket_lines,
        tickets_sold=sold,
        gross=gross,
        fee_lines=fee_lines,
        fees=fees,
        cost_lines=cost_lines,
        costs=costs,
        profit=profit,
        rows=rows,
        payouts=payouts,
        held=held,
        balances=balances,
        transfers=transfers,
    )


def settle(hosts: list[str], balances: dict[str, int]) -> list[tuple[str, str, int]]:
    """Pair whoever has too much with whoever is owed, in host order."""
    senders = [[h, -balances[h]] for h in hosts if balances[h] < 0]
    receivers = [[h, balances[h]] for h in hosts if balances[h] > 0]
    out = []
    i = j = 0
    while i < len(senders) and j < len(receivers):
        amount = min(senders[i][1], receivers[j][1])
        out.append((senders[i][0], receivers[j][0], amount))
        senders[i][1] -= amount
        receivers[j][1] -= amount
        if senders[i][1] == 0:
            i += 1
        if receivers[j][1] == 0:
            j += 1
    return out


def pct(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return f"{text}%"


# ---------------------------------------------------------------- output


def money_rows(p: Payout) -> list[tuple[str, str]]:
    f = p.currency.fmt
    rows = [(label, f(amount)) for label, amount in p.ticket_lines]
    rows += [(label, f(-amount)) for label, amount in p.fee_lines]
    rows += [(label, f(-amount)) for label, amount in p.cost_lines]
    return rows


def split_rows(p: Payout) -> tuple[list[str], list[list[str]]]:
    f = p.currency.fmt
    header = ["Item"] + [f"{h} ({pct(p.shares[h])})" for h in p.hosts]
    body = []
    for r in p.rows:
        body.append([r.label] + [f(r.cells[h]) if h in r.cells else "" for h in p.hosts])
    body.append(["Payout"] + [f(p.payouts[h]) for h in p.hosts])
    body.append(["Already has (tickets - fees)"] + [f(p.held[h]) for h in p.hosts])
    body.append(["To receive (+) / to send (-)"] + [f(p.balances[h], sign=True) for h in p.hosts])
    return header, body


def check_line(p: Payout) -> str:
    f = p.currency.fmt
    return (f"Check: payouts {f(sum(p.payouts.values()))} = tickets {f(p.gross)}"
            f" - fees {f(p.fees)}  OK")


def transfer_lines(p: Payout) -> list[str]:
    if not p.transfers:
        return ["Nobody needs to send money."]
    return [f"{a} sends {b} {p.currency.fmt(amount)}" for a, b, amount in p.transfers]


def text_report(p: Payout) -> str:
    f = p.currency.fmt
    out = [f"Payout: {p.event}" + (f" ({p.date})" if p.date else ""), ""]
    width = max([len(l) for l, _ in money_rows(p)] + [10])
    for label, amount in money_rows(p):
        out.append(f"  {label:<{width}}  {amount:>14}")
    out.append(f"  {'Profit':<{width}}  {f(p.profit):>14}")
    out.append("")
    header, body = split_rows(p)
    widths = [max(len(row[i]) for row in [header] + body) for i in range(len(header))]
    for row in [header] + body:
        cells = [row[0].ljust(widths[0])] + [c.rjust(w) for c, w in zip(row[1:], widths[1:])]
        out.append("  " + "  ".join(cells))
    out.append("")
    out.append("Transfers:")
    out += [f"  {line}" for line in transfer_lines(p)]
    out.append("")
    out.append(check_line(p))
    return "\n".join(out)


# ---------------------------------------------------------------- PNG

FONT_CANDIDATES = {
    "regular": [
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ],
    "bold": [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ],
}

INK = "#1f1f1f"
MUTED = "#6b6b6b"
LINE = "#dcdcdc"
HEAD_BG = "#2b2b2b"
ZEBRA = "#f5f5f5"
TOTAL_BG = "#e4f2dc"


def _font(kind: str, size: int):
    from PIL import ImageFont

    for path in FONT_CANDIDATES[kind]:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    try:
        return ImageFont.load_default(size=size)  # Pillow 10.1+
    except TypeError:
        return ImageFont.load_default()


def draw_png(p: Payout, path) -> Path:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        raise PayoutError(
            "the PNG needs Pillow. Install it with: python3 -m pip install pillow"
        ) from None

    W, pad, row_h = 1400, 60, 46
    title_f, sub_f = _font("bold", 40), _font("regular", 22)
    head_f, cell_f, bold_f = _font("bold", 21), _font("regular", 21), _font("bold", 21)
    section_f = _font("bold", 26)

    header, body = split_rows(p)
    money = money_rows(p) + [("Profit", p.currency.fmt(p.profit))]
    transfers = transfer_lines(p)
    H = (pad + 50 + 40 + 40
         + 50 + row_h * (len(money) + 1) + 40
         + 50 + row_h * (len(body) + 1) + 40
         + 50 + 36 * len(transfers) + 30
         + 40 + 40 + pad)

    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    x0, x1 = pad, W - pad
    y = pad

    d.text((x0, y), f"Payout: {p.event}", font=title_f, fill=INK)
    y += 56
    sub = f"{p.tickets_sold} tickets"
    if p.date:
        sub = f"{p.date} · {sub}"
    d.text((x0, y), sub, font=sub_f, fill=MUTED)
    y += 64

    def table(y, header, rows, col_widths, bold_rows=()):
        xs = [x0]
        for w in col_widths:
            xs.append(xs[-1] + w)
        d.rectangle([x0, y, x1, y + row_h], fill=HEAD_BG)
        for i, text in enumerate(header):
            _cell(d, xs[i], xs[i + 1], y, row_h, text, head_f, "white", left=(i == 0))
        y += row_h
        for r, row in enumerate(rows):
            is_bold = r in bold_rows
            bg = TOTAL_BG if is_bold else (ZEBRA if r % 2 else "white")
            d.rectangle([x0, y, x1, y + row_h], fill=bg)
            for i, text in enumerate(row):
                color = INK
                if text.startswith("-") and i > 0:
                    color = "#a33a3a"
                _cell(d, xs[i], xs[i + 1], y, row_h, text,
                      bold_f if is_bold else cell_f, color, left=(i == 0))
            d.line([x0, y + row_h, x1, y + row_h], fill=LINE, width=1)
            y += row_h
        return y

    d.text((x0, y), "Where the money went", font=section_f, fill=INK)
    y += 50
    y = table(y, ["Item", "Amount"], [list(r) for r in money],
              [x1 - x0 - 300, 300], bold_rows=(len(money) - 1,))
    y += 40

    d.text((x0, y), "Who gets what", font=section_f, fill=INK)
    y += 50
    n = len(p.hosts)
    first = max(420, (x1 - x0) - 230 * n)
    rest = ((x1 - x0) - first) // n
    widths = [first] + [rest] * n
    widths[-1] += (x1 - x0) - sum(widths)
    y = table(y, header, body, widths, bold_rows=(len(body) - 3,))
    y += 40

    d.text((x0, y), "Transfers", font=section_f, fill=INK)
    y += 50
    for line in transfers:
        d.text((x0, y), line, font=cell_f, fill=INK)
        y += 36
    y += 30

    d.text((x0, y), check_line(p), font=sub_f, fill="#3d7a2e")
    y += 40
    d.text((x0, y), f"Amounts in {p.currency.code}.", font=sub_f, fill=MUTED)
    y += 30 + pad
    img = img.crop((0, 0, W, min(H, int(y))))

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def _cell(d, xa, xb, y, h, text, font, fill, left):
    mid = y + h / 2
    try:
        if left:
            d.text((xa + 16, mid), text, font=font, fill=fill, anchor="lm")
        else:
            d.text((xb - 16, mid), text, font=font, fill=fill, anchor="rm")
    except (ValueError, TypeError):  # old bitmap fallback font: no anchors
        tw = d.textlength(text, font=font)
        x = xa + 16 if left else xb - 16 - tw
        d.text((x, mid - 8), text, font=font, fill=fill)


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Split an event's income between its hosts.")
    ap.add_argument("input", help="JSON file with the event (see examples/workshop.json)")
    ap.add_argument("--png", help="also draw the table as a PNG at this path")
    args = ap.parse_args(argv)
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = calculate(data)
        print(text_report(result))
        if args.png:
            print(f"\nPNG saved: {draw_png(result, args.png)}")
    except (PayoutError, OSError, json.JSONDecodeError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
