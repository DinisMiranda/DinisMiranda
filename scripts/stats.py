"""Draws assets/stats.svg from the last year of GitHub activity.

One tree or tower per week: the first half of the year is a pine forest, the
second half is a city. Height is the number of contributions that week, and in
the city every lit window is one contribution.

Runs in GitHub Actions with the built-in token. No packages to install.
Offline: python3 scripts/stats.py --data some.json
"""
import json
import math
import os
import sys
import urllib.request
import zlib
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGIN = os.environ.get("STATS_LOGIN", "DinisMiranda")
QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
      commitContributionsByRepository(maxRepositories: 100) {
        repository { primaryLanguage { name } }
        contributions { totalCount }
      }
    }
  }
}"""

WIDTH, HEIGHT, GROUND = 1280, 440, 352
LEFT, RIGHT = 58, 1222          # x of the first and the last week
MAX_HEIGHT = 140                # tallest week, in pixels
SAME_LANGUAGE = {"Jupyter Notebook": "Python"}

ART = json.loads((ROOT / "scripts" / "stats-art.json").read_text())


def fetch():
    body = json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "User-Agent": f"{LOGIN}-readme-stats"})
    with urllib.request.urlopen(request, timeout=30) as response:
        answer = json.load(response)
    if answer.get("errors"):
        sys.exit(f"GitHub answered with an error: {answer['errors']}")
    return answer["data"]["user"]["contributionsCollection"]


def pick(key, n):
    """A stable pseudo-random number, so a week keeps its look every day."""
    return zlib.crc32(str(key).encode()) % n


used = {}


def text(string, x, y, size, style="text", fill="#fff", anchor="start"):
    """Text as outlines: looks the same everywhere, needs no fonts."""
    glyphs, k = ART["glyphs"][style], size / 100
    known = [(c, glyphs[c]) for c in string if c in glyphs]
    width = sum(g[0] for _, g in known) * k
    x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
    out, pen = [], 0
    for char, (advance, outline) in known:
        if outline:
            name = f"{style[0]}{ord(char)}"
            used[name] = outline
            out.append(f'<use href="#{name}" x="{pen:.1f}"/>')
        pen += advance
    return (f'<g transform="translate({x:.1f} {y:.1f}) scale({k:g})" '
            f'fill="{fill}">{"".join(out)}</g>'), width


def pine(x, height, key):
    k, flip = height / 196, -1 if pick(key, 2) else 1
    return (f'<use href="#pine{pick(key, 4)}" transform="translate({x:.1f} {GROUND + 1}) '
            f'scale({k * flip:.4f} {k:.4f}) translate(-68 -239)"/>')


def tower(x, count, unit, key):
    """Three windows per floor; `count` of them are lit."""
    floor, half = unit * 3, 8.6
    floors = math.ceil(count / 3)
    top = GROUND - floors * floor - 5
    roof = pick(key, 3)
    shape = f"M{x - half:.1f} {GROUND}V{top:.1f}"
    if roof == 0:
        shape += f"H{x - 4:.1f}V{top - 5:.1f}H{x + 4:.1f}V{top:.1f}H{x + half:.1f}"
    elif roof == 1:
        shape += f"L{x + half:.1f} {top - 6:.1f}"
    else:
        shape += f"L{x - 5:.1f} {top - 4:.1f}H{x + 5:.1f}L{x + half:.1f} {top:.1f}"
    out = f'<path d="{shape}V{GROUND}Z" fill="url(#steel)"/>'
    out += f'<path d="M{x - half:.1f} {GROUND}V{top:.1f}" stroke="#7fd3e2" stroke-opacity=".5"/>'
    if floors > 5:
        out += f'<path d="M{x:.1f} {top - 4:.1f}v-13" stroke="#7fa8b4" stroke-width="1.2"/>'
    lit = {"warm": "", "cool": "", "blink": ""}
    size = max(1.4, min(3, floor - 1.6))
    for i in range(count):
        wx = x - 6.3 + (i % 3) * 4.8
        wy = GROUND - 4 - (i // 3 + 1) * floor + (floor - size) / 2
        tone = pick(f"{key}-{i}", 10)
        lit["blink" if tone == 9 else "cool" if tone > 6 else "warm"] += \
            f"M{wx:.1f} {wy:.1f}h3v{size:.1f}h-3z"
    for name, d in lit.items():
        if d:
            out += f'<path class="{name}" d="{d}"/>'
    return out, top


def draw(stats):
    days = [d for w in stats["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    weeks = [(w["contributionDays"][0]["date"],
              sum(d["contributionCount"] for d in w["contributionDays"]))
             for w in stats["contributionCalendar"]["weeks"]]
    n, busiest = len(weeks), max(1, max(c for _, c in weeks))
    unit = min(1.85, MAX_HEIGHT / busiest)
    step = (RIGHT - LEFT) / (n - 1)
    at = lambda i: LEFT + i * step

    trees, towers, beacon = [], [], ""
    for i, (start, count) in enumerate(weeks):
        if not count:
            continue
        if i < n / 2:
            trees.append((max(9, count * unit), pine(at(i), max(9, count * unit), start)))
        else:
            shape, top = tower(at(i), count, unit, start)
            towers.append(shape)
            beacon = f'<circle class="beacon" cx="{at(i):.1f}" cy="{top - 18:.1f}" r="9" fill="url(#glow)"/>'
    trees.sort(key=lambda t: -t[0])  # small trees in front
    skyline = "".join(t for _, t in trees) + "".join(towers)

    months, last = "", -99
    for i, (start, _) in enumerate(weeks):
        inside = [d for d in days[i * 7:i * 7 + 7] if d["date"].endswith("-01")]
        if inside and at(i) - last > 44 and at(i) < RIGHT - 14:
            name = date.fromisoformat(inside[0]["date"]).strftime("%b")
            months += text(name, at(i), GROUND + 25, 18, fill="#c3d6cf", anchor="middle")[0]
            last = at(i)

    total = stats["contributionCalendar"]["totalContributions"]
    head = text(f"{total:,}", 54, 110, 104, "title", "#fff3d6")[0]
    head += text("contributions in the last year", 58, 146, 24, fill="#e4eedd")[0]
    x = 58
    for value, one, many in ((stats["totalCommitContributions"], "commit", "commits"),
                             (stats["totalIssueContributions"], "issue", "issues"),
                             (stats["totalPullRequestContributions"], "pull request", "pull requests")):
        part, w = text(f"{value:,}", x, 180, 22, "bold", "#fff3d6")
        label, w2 = text(one if value == 1 else many, x + w + 6, 180, 22, fill="#bcd0bd")
        head += part + label
        x += w + w2 + 28

    languages, commits = {}, 0
    for repo in stats["commitContributionsByRepository"]:
        count = repo["contributions"]["totalCount"]
        commits += count
        language = (repo["repository"]["primaryLanguage"] or {}).get("name")
        if language:
            language = SAME_LANGUAGE.get(language, language)
            languages[language] = languages.get(language, 0) + count
    top5 = sorted(languages.items(), key=lambda kv: -kv[1])[:5]
    side = text("Commits by language", 800, 50, 22, fill="#a9c3cf")[0]
    for row, (language, count) in enumerate(top5):
        y, length = 82 + row * 25, 220 * count / top5[0][1]
        side += text(language, 800, y, 21, fill="#eafaff")[0]
        side += (f'<path d="M936 {y - 11}h{max(0, length - 4):.1f}a4 4 0 0 1 4 4a4 4 0 0 1-4 4'
                 f'h-{max(0, length - 4):.1f}z" fill="#8fe3f2"/>')
        side += text(f"{round(100 * count / max(1, commits))}%", 936 + length + 10, y, 21, "bold", "#eafaff")[0]

    flies = "".join(
        f'<circle class="fly" cx="{70 + pick(f"x{i}", 520)}" cy="{230 + pick(f"y{i}", 110)}" '
        f'r="6" fill="url(#firefly)" style="animation-delay:-{pick(f"d{i}", 70) / 10}s"/>'
        for i in range(11))
    ripples = "".join(
        f'<path d="M{pick(f"rx{i}", 1200) + 20} {GROUND + 36 + pick(f"ry{i}", 46)}h{16 + pick(f"rl{i}", 40)}" '
        f'style="animation-delay:-{pick(f"rd{i}", 60) / 10}s"/>' for i in range(16))
    spoken = ", ".join(f"{name} {round(100 * c / max(1, commits))}%" for name, c in top5)
    outlines = "".join(f'<path id="{name}" d="{d}"/>' for name, d in used.items())
    pines = "".join(f'<image id="pine{i}" href="{uri}" width="136" height="240"/>'
                    for i, uri in enumerate(ART["pines"]))

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" role="img" aria-labelledby="t d"><title id="t">{total:,} contributions in the last year</title><desc id="d">One tree or tower per week, as tall as the contributions of that week. The busiest week had {busiest}. Commits by language: {spoken}.</desc>
<style>.warm{{fill:#ffc27a}}.cool{{fill:#bff3ff}}.blink{{fill:#fff1d6;animation:blink 5s ease-in-out infinite}}.beacon{{animation:beacon 2.6s ease-in-out infinite}}.fly{{animation:fly 7s ease-in-out infinite}}.ripples{{stroke:#dff5ee;stroke-width:1.1;stroke-linecap:round}}.ripples path{{animation:ripple 6s ease-in-out infinite}}
@keyframes blink{{0%,100%{{opacity:1}}50%{{opacity:.25}}}}@keyframes beacon{{0%,100%{{opacity:.35}}50%{{opacity:1}}}}@keyframes fly{{0%,100%{{opacity:0;transform:translate(0,0)}}40%{{opacity:1}}60%{{opacity:.4;transform:translate(18px,-22px)}}80%{{opacity:.9}}}}@keyframes ripple{{0%,100%{{opacity:0}}50%{{opacity:.35}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.fly{{opacity:.7}}.ripples{{opacity:.2}}}}</style>
<defs><linearGradient id="steel" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#25414e"/><stop offset=".5" stop-color="#132630"/><stop offset="1" stop-color="#0a161d"/></linearGradient><radialGradient id="glow"><stop offset="0" stop-color="#fff0d8"/><stop offset=".25" stop-color="#ffb35c" stop-opacity=".8"/><stop offset="1" stop-color="#ff7a2e" stop-opacity="0"/></radialGradient><radialGradient id="firefly"><stop offset="0" stop-color="#fffbd0"/><stop offset=".25" stop-color="#e6f08a" stop-opacity=".8"/><stop offset="1" stop-color="#a8d95a" stop-opacity="0"/></radialGradient><clipPath id="frame"><rect width="{WIDTH}" height="{HEIGHT}" rx="14"/></clipPath><clipPath id="water"><rect y="{GROUND + 1}" width="{WIDTH}" height="{HEIGHT - GROUND}"/></clipPath>{pines}{outlines}</defs>
<g clip-path="url(#frame)"><image href="{ART["background"]}" width="{WIDTH}" height="{HEIGHT}" preserveAspectRatio="none"/>
<g clip-path="url(#water)" opacity=".26"><use href="#skyline" transform="matrix(1 0 0 -.52 0 {GROUND * 1.52:.1f})"/></g>
<g id="skyline">{skyline}</g>{beacon}<g class="ripples">{ripples}</g>{flies}{months}{head}{side}</g></svg>
'''


if __name__ == "__main__":
    if "--data" in sys.argv:
        data = json.loads(Path(sys.argv[sys.argv.index("--data") + 1]).read_text())
    else:
        data = fetch()
    target = ROOT / "assets" / "stats.svg"
    target.write_text(draw(data))
    print(f"{target.name}: {target.stat().st_size // 1024} KB")
