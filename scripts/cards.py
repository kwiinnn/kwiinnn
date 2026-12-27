"""Draws the README cards as SVG, and refreshes the two stats cards.

Text is drawn from the outlines in glyphs.json, because GitHub does not load
custom fonts inside README images. Uses only the Python standard library.

    GH_TOKEN=... python3 scripts/cards.py kwiinnn
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLYPHS = json.loads((ROOT / "scripts" / "glyphs.json").read_text())
MAROON, DEEP, LINE = "#5A0F16", "#34070C", "#8A3A40"
GOLD, CREAM, TAN = "#F5B82E", "#F8EBD0", "#E3C3A8"
W, H, TOP, PAD = 415, 326, 206, 24


def width(font, s, size):
    return sum(GLYPHS[font][c][0] for c in s) * size


def text(font, s, x, y, size, fill, anchor="start"):
    if anchor == "end":
        x -= width(font, s, size)
    elif anchor == "middle":
        x -= width(font, s, size) / 2
    out = []
    for c in s:
        advance, path = GLYPHS[font][c]
        if path:
            out.append(f'<path transform="translate({x:.2f} {y}) scale({size / 1000:.5f})" d="{path}"/>')
        x += advance * size
    return f'<g fill="{fill}">{"".join(out)}</g>'


def wrap(font, s, size, limit):
    lines = [""]
    for word in s.split():
        trial = f"{lines[-1]} {word}".strip()
        if width(font, trial, size) <= limit:
            lines[-1] = trial
        else:
            lines.append(word)
    return lines


def card(title, body, art):
    """The one card design: art on top, then a title and up to two lines."""
    lines = wrap("sans", body, 15.5, W - 2 * PAD)
    assert len(lines) <= 2, f"card text is too long: {body}"
    copy = "".join(text("sans", s, PAD, 277 + 22 * i, 15.5, CREAM) for i, s in enumerate(lines))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
<clipPath id="c"><rect width="{W}" height="{H}" rx="10"/></clipPath>
<g clip-path="url(#c)"><rect width="{W}" height="{H}" fill="{MAROON}"/><rect width="{W}" height="{TOP}" fill="{DEEP}"/>
{art}
<rect y="{TOP}" width="{W}" height="2" fill="{GOLD}"/></g>
{text("serif", title, PAD, 249, 25, GOLD)}
{copy}
</svg>
'''


def query(q):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": q}).encode(),
        {"Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        raise SystemExit(data["errors"])
    return data["data"]["user"]


def fetch_days(login):
    years = query(f'{{user(login:"{login}"){{contributionsCollection{{contributionYears}}}}}}')
    years = years["contributionsCollection"]["contributionYears"]
    parts = " ".join(
        f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z")'
        "{contributionCalendar{weeks{contributionDays{date contributionCount}}}}"
        for y in years
    )
    days = {}
    for block in query(f'{{user(login:"{login}"){{{parts}}}}}').values():
        for week in block["contributionCalendar"]["weeks"]:
            for d in week["contributionDays"]:
                days[dt.date.fromisoformat(d["date"])] = d["contributionCount"]
    return days


def streaks(days, today):
    """Return (current length, (longest length, first day, last day))."""
    best, run, start = (0, today, today), 0, None
    for day in sorted(d for d in days if d <= today):
        if days[day]:
            start = day if run == 0 else start
            run += 1
            if run > best[0]:
                best = (run, start, day)
        elif day != today:  # today can still be saved
            run = 0
    return run, best


def short(d):
    return f"{d:%b} {d.day}"


def activity_card(days, today):
    current, (longest, first, last) = streaks(days, today)
    weeks = [sum(days.get(today - dt.timedelta(7 * w + i), 0) for i in range(7)) for w in range(51, -1, -1)]
    peak, base, room = max(max(weeks), 1), 172, 104
    step = (W - 2 * PAD + 2) / 52
    art = [text("sans", "Contributions per week", PAD, 36, 13, TAN)]
    for i, n in enumerate(weeks):
        x, h = PAD + i * step, n / peak * room
        if n:
            h = max(h, 2)
            r = min(2, h)
            art.append(f'<path fill="{GOLD}" d="M{x:.2f} {base}v{-(h - r):.2f}q0 {-r:.2f} {r:.2f} {-r:.2f}h{step - 2 - 2 * r:.2f}q{r:.2f} 0 {r:.2f} {r:.2f}v{h - r:.2f}z"/>')
    top = weeks.index(peak) if peak in weeks else 0
    label_x = min(max(PAD + top * step + step / 2, PAD + 12), W - PAD - 12)
    art.append(text("sans", str(peak), label_x, base - room - 7, 13, CREAM, "middle"))
    art.append(f'<rect x="{PAD}" y="{base}" width="{W - 2 * PAD}" height="1" fill="{LINE}"/>')
    art.append(text("sans", f"{today - dt.timedelta(363):%b %Y}", PAD, 191, 12, TAN))
    art.append(text("sans", f"{today:%b %Y}", W - PAD, 191, 12, TAN, "end"))
    now = f"On a {current}-day streak." if current else "Between streaks."
    body = f"{now} My longest was {longest} days, {short(first)} to {short(last)}."
    return card(f"{sum(days.values()):,} contributions", body, "\n".join(art))


def fetch_languages(login):
    sizes, after = {}, "null"
    while True:
        page = query(
            f'{{user(login:"{login}"){{repositories(first:100,after:{after},ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC)'
            "{pageInfo{hasNextPage endCursor} nodes{languages(first:20,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}"
        )["repositories"]
        for repo in page["nodes"]:
            for e in repo["languages"]["edges"]:
                sizes[e["node"]["name"]] = sizes.get(e["node"]["name"], 0) + e["size"]
        if not page["pageInfo"]["hasNextPage"]:
            return sizes
        after = json.dumps(page["pageInfo"]["endCursor"])


def language_card(sizes):
    total = sum(sizes.values())
    rows = sorted(sizes.items(), key=lambda kv: -kv[1])[:5]
    left, right = 118, W - PAD - 46
    art = [text("sans", "Share of code", PAD, 36, 13, TAN)]
    for i, (name, size) in enumerate(rows):
        y, share = 64 + i * 28, size / total
        w = max(share / (rows[0][1] / total) * (right - left), 3)
        art.append(text("sans", name, PAD, y + 5, 14, CREAM))
        art.append(f'<path fill="{GOLD}" d="M{left} {y - 6}h{w - 3:.2f}q3 0 3 3v6q0 3 -3 3h{-(w - 3):.2f}z"/>')
        art.append(text("sans", f"{share:.0%}" if share >= 0.01 else "<1%", W - PAD, y + 5, 14, CREAM, "end"))
    return card(f"Mostly {rows[0][0]}", "Measured across all my public repositories.", "\n".join(art))


if __name__ == "__main__":
    login = sys.argv[1]
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()  # Davao time
    (ROOT / "assets" / "activity.svg").write_text(activity_card(fetch_days(login), today))
    (ROOT / "assets" / "languages.svg").write_text(language_card(fetch_languages(login)))
