#!/usr/bin/env python3
"""Builds the profile SVGs in assets/ from live GitHub data.

  assets/neofetch-dark.svg / neofetch-light.svg   neofetch-style card with ASCII portrait
  assets/isocal-dark.svg   / isocal-light.svg     3D isometric contribution calendar + stats

Run by .github/workflows/profile.yml every day. Needs only the standard library and a
token in GITHUB_TOKEN (the Action's built-in token is enough for public data).
Edit the CARD section below to change what the neofetch card says.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

USER = "Adityarific"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CACHE = ASSETS / "stats.json"

# ───────────────────────────── CARD CONTENT ─────────────────────────────
# Each entry: ("key", "value"), ("#", "Section title") for a divider, or None for a blank row.
# {placeholders} are filled from live stats.
CARD = [
    ("#", "aditya@gupta"),
    ("OS", "Arch Linux, Windows 11"),
    ("Uptime", "{uptime}"),
    ("Host", "PSIT Kanpur · B.Tech CSE (AIML)"),
    ("Kernel", "RAG & Agentic AI Engineer"),
    ("IDE", "VS Code, Claude Code"),
    None,
    ("Languages.Programming", "Python, C++, JavaScript"),
    ("Languages.AI", "LangChain, LangGraph, MCP, PyTorch"),
    ("Languages.Data", "Neo4j, ChromaDB, Qdrant, Pandas"),
    ("Languages.Real", "English, Hindi"),
    None,
    ("Building.Now", "CodeAtlas (LangGraph + MCP + Neo4j)"),
    ("Achievements", "Google Arcade top tier, Pro-Tech finalist"),
    ("LeetCode", "230+ solved · Knight badge"),
    ("#", "Contact"),
    ("Email.Personal", "adityagupta250406@gmail.com"),
    ("LinkedIn", "aditya-gupta-cs"),
    ("LeetCode", "Aditya250406"),
    ("Portfolio", "adityarific.github.io"),
    ("#", "GitHub Stats"),
    ("@stats1", ""),
    ("@stats2", ""),
    ("@stats3", ""),
]
CARD_COLS = 62  # characters per right-hand line

PALETTES = {
    "dark": dict(bg="#0D1117", panel="#161B22", border="#30363D", text="#C9D1D9", key="#A3E635",
                 head="#FB923C", dots="#4B5563", art="#C9D1D9", dim="#8B949E", accent="#A3E635",
                 add="#3FB950", empty="#1F2630",
                 levels=["#2B3D12", "#3F6212", "#65A30D", "#84CC16", "#BEF264"]),
    "light": dict(bg="#FFFFFF", panel="#F6F8FA", border="#D0D7DE", text="#24292F", key="#4D7C0F",
                  head="#C2410C", dots="#AFB8C1", art="#24292F", dim="#57606A", accent="#4D7C0F",
                  add="#1A7F37", empty="#EBEDF0",
                  levels=["#D9F99D", "#BEF264", "#84CC16", "#65A30D", "#3F6212"]),
}
FONT = "ui-monospace,SFMono-Regular,Consolas,'Liberation Mono','DejaVu Sans Mono',Menlo,monospace"


# ───────────────────────────── DATA ─────────────────────────────
def gql(query: str, variables: dict, token: str) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        out = json.load(r)
    if out.get("errors"):
        raise RuntimeError(out["errors"])
    return out["data"]


Q_USER = """
query($login:String!, $cursor:String) {
  user(login:$login) {
    createdAt
    followers { totalCount }
    repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY]) { totalCount }
    repositories(ownerAffiliations:OWNER, first:100, after:$cursor) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { stargazerCount isFork languages(first:20){ nodes { name } } }
    }
  }
}"""

Q_YEAR = """
query($login:String!, $from:DateTime!, $to:DateTime!) {
  user(login:$login) {
    contributionsCollection(from:$from, to:$to) {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
  }
}"""


def fetch(token: str) -> dict:
    repos, cursor, user = [], None, None
    while True:
        user = gql(Q_USER, {"login": USER, "cursor": cursor}, token)["user"]
        repos += user["repositories"]["nodes"]
        page = user["repositories"]["pageInfo"]
        if not page["hasNextPage"]:
            break
        cursor = page["endCursor"]

    created = dt.datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    commits, days = 0, {}
    start = created
    while start < now:
        end = min(start + dt.timedelta(days=365), now)
        cc = gql(Q_YEAR, {"login": USER, "from": start.isoformat(), "to": end.isoformat()}, token)
        cc = cc["user"]["contributionsCollection"]
        commits += cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
        for w in cc["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
        start = end

    langs = {l["name"] for r in repos if not r["isFork"] for l in r["languages"]["nodes"]}
    return {
        "created": user["createdAt"],
        "followers": user["followers"]["totalCount"],
        "repos": user["repositories"]["totalCount"],
        "contributed": user["repositoriesContributedTo"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "commits": commits,
        "languages": len(langs),
        "days": dict(sorted(days.items())),
        "updated": now.isoformat(timespec="minutes"),
    }


def load_stats() -> dict | None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        try:
            stats = fetch(token)
            CACHE.write_text(json.dumps(stats, indent=1))
            return stats
        except Exception as e:  # keep the last good numbers if the API hiccups
            print("GitHub API failed, using cache:", e)
    return json.loads(CACHE.read_text()) if CACHE.exists() else None


# ───────────────────────────── DERIVED NUMBERS ─────────────────────────────
def derive(s: dict | None) -> dict:
    if not s:
        dash = "…"
        return dict(uptime="loading…", repos=dash, contributed=dash, stars=dash, commits=dash,
                    followers=dash, year=dash, cur=0, best=0, peak=0, avg=0, joined="", calendar=[],
                    languages=dash, followers_n=dash, contributed_n=dash)
    today = dt.date.today()
    created = dt.date.fromisoformat(s["created"][:10])
    y, m, d = today.year - created.year, today.month - created.month, today.day - created.day
    if d < 0:
        m -= 1
        d += 30
    if m < 0:
        y -= 1
        m += 12
    uptime = f"{y} year{'s' * (y != 1)}, {m} month{'s' * (m != 1)}, {d} day{'s' * (d != 1)} on GitHub"

    days = s["days"]
    dates = sorted(days)
    # streaks over the whole history (today counts only if it already has activity)
    best = run = 0
    for k in dates:
        run = run + 1 if days[k] > 0 else 0
        best = max(best, run)
    cur = 0
    for k in reversed(dates):
        if k == today.isoformat() and days[k] == 0:
            continue
        if days[k] > 0:
            cur += 1
        else:
            break
    last_year = [k for k in dates if k > (today - dt.timedelta(days=365)).isoformat()]
    counts = [days[k] for k in last_year]
    active = [c for c in counts if c]
    # calendar: last 53 weeks, aligned on Sunday
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)
    cal = []
    for w in range(53):
        col = []
        for dd in range(7):
            day = start + dt.timedelta(days=w * 7 + dd)
            col.append(None if day > today else days.get(day.isoformat(), 0))
        cal.append(col)
    yrs = (today - created).days // 365
    return dict(
        uptime=uptime, repos=s["repos"], contributed=s["contributed"], stars=s["stars"],
        commits=f"{s['commits']:,}", followers=s["followers"], year=f"{sum(counts):,}",
        cur=cur, best=best, peak=max(counts or [0]),
        avg=round(sum(active) / len(active), 2) if active else 0,
        joined=f"{yrs} year{'s' * (yrs != 1)} ago" if yrs else "this year",
        calendar=cal, languages=s["languages"],
    )


# ───────────────────────────── NEOFETCH CARD ─────────────────────────────
def kv_line(key: str, value: str, cols: int = CARD_COLS):
    """Returns tspans for '. key: ...... value' padded to `cols` characters."""
    value = str(value)
    dots = cols - len(key) - len(value) - 5
    if dots < 1:
        value = value[: cols - len(key) - 7] + "…"
        dots = 1
    return [(". ", "dots"), (key, "key"), (": ", "text"), ("." * dots + " ", "dots"), (value, "text")]


def head_line(title: str, cols: int = CARD_COLS):
    if title == CARD[0][1]:  # first line: user@host with a blinking cursor
        return [(title, "head"), ("▌", "key cursor"), (" " + "—" * (cols - len(title) - 6) + "-—-", "dots")]
    return [("- ", "text"), (title, "head"), (" " + "—" * (cols - len(title) - 7) + "-—-", "dots")]


def stats_lines(v: dict):
    def pair(k1, v1, k2, v2, w1=34):
        left = kv_line(k1, v1, w1)
        right_len = CARD_COLS - w1 - 3
        dots = right_len - len(k2) - len(str(v2)) - 3
        return left + [(" | ", "text"), (k2, "key"), (": ", "text"), ("." * max(1, dots) + " ", "dots"),
                       (str(v2), "text")]
    return [
        pair("Repos", f"{v['repos']} {{Contributed: {v['contributed']}}}" if v["contributed"] else v["repos"], "Stars", v["stars"], 36),
        pair("Commits", v["commits"], "Followers", v["followers"], 36),
        pair("Contributions (1y)", v["year"], "Best streak", f"{v['best']}d", 36),
    ]


def neofetch_svg(v: dict, theme: str) -> str:
    p = PALETTES[theme]
    art_file = ASSETS / "ascii.txt"   # optional ASCII art for the left column
    art = art_file.read_text().rstrip("\n").split("\n") if art_file.exists() else []
    fs, lh, cw = 14, 19, 8.43         # font size, line height, approx char width
    rows = []
    stats = iter(stats_lines(v))
    for item in CARD:
        if item is None:
            rows.append([(".", "dots")])
        elif item[0] == "#":
            rows.append(head_line(item[1]))
        elif item[0].startswith("@stats"):
            rows.append(next(stats))
        else:
            rows.append(kv_line(item[0], item[1].format(**v)))
    art_w = max((len(l) for l in art), default=0) * cw
    x_art, x_txt, y0 = 24, 24 + (art_w + 28 if art else 0), 34
    n = max(len(art), len(rows))
    W = int(x_txt + CARD_COLS * cw + 24)
    H = int(y0 + n * lh + 10)
    art_top = y0 + (len(rows) - len(art)) * lh / 2 if len(rows) > len(art) else y0
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="{FONT}" font-size="{fs}px">',
        "<style>"
        f".key{{fill:{p['key']}}}.head{{fill:{p['head']};font-weight:700}}.text{{fill:{p['text']}}}"
        f".dots{{fill:{p['dots']}}}.art{{fill:{p['art']}}}"
        "@keyframes blink{50%{opacity:0}}.cursor{animation:blink 1.1s steps(1) infinite}"
        "</style>",
        f'<rect width="{W}" height="{H}" rx="14" fill="{p["panel"]}" stroke="{p["border"]}"/>',
    ]
    if art:
        out.append(f'<text class="art" x="{x_art}" y="{art_top}" xml:space="preserve">')
        for i, line in enumerate(art):
            out.append(f'<tspan x="{x_art}" dy="{0 if i == 0 else lh}">{escape(line) or " "}</tspan>')
        out.append("</text>")
    for i, row in enumerate(rows):
        y = y0 + i * lh
        spans = "".join(f'<tspan class="{c}">{escape(t)}</tspan>' for t, c in row)
        out.append(f'<text x="{x_txt}" y="{y}" xml:space="preserve">{spans}</text>')
    out.append("</svg>")
    return "\n".join(out)


# ───────────────────────────── ISOMETRIC CALENDAR ─────────────────────────────
def shade(hex_color: str, f: float) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(c * f))) for c in (r, g, b))


def isocal_svg(v: dict, theme: str) -> str:
    p = PALETTES[theme]
    W, H = 900, 500
    cal = v["calendar"]
    flat = [c for col in cal for c in col if c]
    mx = max(flat or [1])
    qs = sorted(flat)

    def level(c):
        if not c:
            return None
        rank = qs.index(c) / max(1, len(qs) - 1)
        return min(4, int(rank * 5))

    a, b = 6.2, 3.3               # iso half-width / half-height of a cell
    ox, oy = 52 + 7 * a, 252
    cubes = []
    for w, col in enumerate(cal):
        for d, c in enumerate(col):
            if c is None:
                continue
            cubes.append((w + d, w, d, c))
    cubes.sort()
    parts = []
    for _, w, d, c in cubes:
        x = ox + (w - d) * a
        y = oy + (w + d) * b
        h = 2 + (c / mx) ** 0.8 * 48 if c else 1.5
        lv = level(c)
        top = p["empty"] if lv is None else p["levels"][lv]
        left, right = shade(top, 0.78), shade(top, 0.6)
        g = 0.4
        parts.append(
            f'<path fill="{top}" d="M{x:.1f} {y - h:.1f}l{a - g:.1f} {b - g / 2:.1f}l{-a + g:.1f} {b - g / 2:.1f}'
            f'l{-a + g:.1f} {-b + g / 2:.1f}z"/>'
            f'<path fill="{left}" d="M{x - a + g:.1f} {y - h + b - g / 2:.1f}l{a - g:.1f} {b - g / 2:.1f}v{h:.1f}'
            f'l{-a + g:.1f} {-b + g / 2:.1f}z"/>'
            f'<path fill="{right}" d="M{x + a - g:.1f} {y - h + b - g / 2:.1f}l{-a + g:.1f} {b - g / 2:.1f}v{h:.1f}'
            f'l{a - g:.1f} {-b + g / 2:.1f}z"/>'
        )
    # last 14 days strip
    recent = [c for col in cal for c in col if c is not None][-14:]
    strip = []
    for i, c in enumerate(recent):
        lv = level(c)
        strip.append(f'<rect x="{560 + i * 22}" y="44" width="16" height="16" rx="3" '
                     f'fill="{p["empty"] if lv is None else p["levels"][lv]}" stroke="{p["border"]}"/>')

    t = p["text"]
    dim = p["dim"]
    acc = p["accent"]

    def stat(x, y, glyph, label, color=dim, size=17, weight=400):
        return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">'
                f'<tspan fill="{acc}">{glyph}</tspan>  {escape(label)}</text>')

    body = "".join(parts)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"
 font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif">
<rect width="{W}" height="{H}" rx="14" fill="{p['panel']}" stroke="{p['border']}"/>
<text x="40" y="56" font-size="30" font-weight="700" fill="{acc}">Aditya Gupta</text>
{stat(42, 94, "◷", f"Joined GitHub {v['joined']}")}
{stat(42, 124, "⚇", f"Followed by {v['followers']} users")}
{''.join(strip)}
{stat(560, 94, "⇪", f"Contributed to {v['contributed']} repositories" if v['contributed'] else f"Building in {v['repos']} public repositories")}
{stat(42, 176, "▦", "Contributions calendar", acc, 20, 600)}
<g>{body}</g>
{stat(560, 196, "▥", "Commit streaks", acc, 20, 600)}
{stat(560, 228, "♨", f"Current streak {v['cur']} day{'s' * (v['cur'] != 1)}")}
{stat(560, 256, "✶", f"Best streak {v['best']} day{'s' * (v['best'] != 1)}")}
{stat(560, 306, "◦", "Contributions per day", acc, 20, 600)}
{stat(560, 338, "⇡", f"Highest in a day at {v['peak']}")}
{stat(560, 366, "≑", f"Average per active day at ~{v['avg']}")}
{stat(42, 476, "⟨⟩", f"{v['languages']} Languages · {v['year']} contributions in the last year", acc, 19, 600)}
</svg>'''


def main():
    v = derive(load_stats())
    for theme in PALETTES:
        (ASSETS / f"neofetch-{theme}.svg").write_text(neofetch_svg(v, theme))
        (ASSETS / f"isocal-{theme}.svg").write_text(isocal_svg(v, theme))
    print("built SVGs")


if __name__ == "__main__":
    main()
