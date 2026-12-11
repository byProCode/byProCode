"""Regenerate the profile's typing header, project and blog badges, night-sky year chart, 7-day panel and activity list.

Stdlib only. Run daily by .github/workflows/update.yml; locally: GITHUB_TOKEN=... python scripts/update.py
Writes English (README.md) and Chinese (README.zh-CN.md) variants, each in a dark and a light theme
and in two widths: 720 for desktop and 360 for phones.
"""
import datetime as dt
import hashlib
import html
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USER = os.environ.get("PROFILE_USER", "byProCode")
FEATURED = "edmoodle-bot"
BLOG = "byprocode.github.io"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
READMES = {"en": ROOT / "README.md", "zh": ROOT / "README.zh-CN.md"}
TZ = dt.timezone(dt.timedelta(hours=8))  # owner's local time (UTC+8)

THEMES = {
    "dark": dict(bg="#0d1117", border="#30363d", text="#fafafa", muted="#a3a3a3", weak="#525252",
                 add="#3fb950", rem="#f85149"),
    "light": dict(bg="#ffffff", border="#d0d7de", text="#171717", muted="#737373", weak="#d4d4d4",
                  add="#1a7f37", rem="#cf222e"),
}
MONO = "'JetBrains Mono', 'SF Mono', Menlo, Consolas, 'Liberation Mono', 'PingFang SC', 'Noto Sans CJK SC', monospace"

TEXT = {
    "en": dict(
        header=["Procode", "CS Student @ Monash", ["I'll do it by hand", "I'll do it with a script"],
                "...it took longer. Worth it."],
        badge="Ed · Moodle · OnTrack → Telegram", blog="Blog",
        title="LAST 7 DAYS", cells=["Commits", "PRs", "Projects", "Added", "Removed"],
        days="MTWTFSS", top="Most active: {}", idle="Quiet week", updated="Updated {} UTC+8",
        commits="{} commit{} this week", touched="updated {}", pr="opened a PR · {}",
        today="today", yesterday="yesterday", ago="{} days ago",
        quiet="- Quiet week. Probably doing assignments.",
        sky_title="A YEAR OF NIGHTS", sky_legend="Every dot is a day. Days with commits light up.",
        sky_stats="{total} contributions · {lit} nights lit · best streak {streak}",
        brightest="brightest · {mon} {d} · {n}",
        months=["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"],
    ),
    "zh": dict(
        header=["Procode", "Monash 计算机专业学生", ["这个我手动做", "这个我写个脚本"], "……花的时间更长，但值了"],
        badge="Ed · Moodle · OnTrack → Telegram", blog="博客",
        title="最近 7 天", cells=["提交", "PR", "项目", "新增行", "删除行"],
        days="一二三四五六日", top="最忙：{}", idle="这周在休息", updated="更新于 {}（UTC+8）",
        commits="本周 {} 个提交{}", touched="{}有更新", pr="提了 PR · {}",
        today="今天", yesterday="昨天", ago="{} 天前",
        quiet="- 最近很安静，可能在写作业",
        sky_title="一年的夜空", sky_legend="每个点是一天，有提交的那天会亮起来",
        sky_stats="{total} 次贡献 · 点亮 {lit} 晚 · 最长连续 {streak} 天",
        brightest="最亮的一晚 · {m}月{d}日 · {n} 次",
        months=[f"{i}月" for i in range(1, 13)],
    ),
}


def fetch(req, tries=3):
    """Open a request and parse its JSON, retrying a few times on network errors and 5xx/429,
    so one bad minute at the API doesn't cost the whole day's update."""
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if attempt == tries or (e.code < 500 and e.code != 429):
                raise
            print(f"{req.full_url}: HTTP {e.code}, retrying")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == tries:
                raise
            print(f"{req.full_url}: {e}, retrying")
        time.sleep(5 * attempt)


def get(path):
    req = urllib.request.Request("https://api.github.com/" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "profile-readme-updater"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    return fetch(req)


def esc(s):
    return html.escape(str(s), quote=True)


def char_w(c, size):
    return size if ord(c) > 0x2E80 else size * 0.6  # monospace Latin is 0.6em, CJK is 1em


def typing_svg(script, t, size=28, w=720, h=64):
    """Lines are typed one at a time, held, erased, then the next one starts. SMIL, so it plays in <img>.

    An entry of `script` is a line, or a list of lines for a change of mind: the first is typed,
    backspaced only as far as the words it shares with the next, and the next carries on from there.
    """
    type_dt, hold, rethink, erase_dt, gap = 0.08, 1.8, 0.7, 0.03, 0.35
    clock, plans, cursor = 0.3, [], []
    for entry in script:
        group = [entry] if isinstance(entry, str) else list(entry)
        cums = []
        for line in group:
            cum, acc = [], 0.0
            for c in line:
                acc += char_w(c, size)
                cum.append(acc)
            cums.append(cum)
        x0 = (w - max(c[-1] for c in cums)) / 2  # one left edge for the whole group, so the kept words stay put
        keep = 0  # characters already on screen, inherited from the line before
        for k, (line, cum) in enumerate(zip(group, cums)):
            nxt = group[k + 1] if k + 1 < len(group) else ""
            share = 0
            while share < min(len(line), len(nxt)) and line[share] == nxt[share]:
                share += 1
            frames = [(clock, cum[keep - 1] if keep else 0.0)]
            cursor.append((clock, x0 + frames[0][1]))
            for cw in cum[keep:]:
                clock += type_dt
                frames.append((clock, cw))
                cursor.append((clock, x0 + cw))
            clock += hold if not nxt else rethink
            for n in range(len(line) - 1, share - 1, -1):
                clock += erase_dt * (2.5 if nxt else 1)  # a slower, more deliberate backspace when changing course
                width = cum[n - 1] if n else 0.0
                frames.append((clock, width))
                cursor.append((clock, x0 + width))
            clock += gap
            frames.append((clock, 0.0))  # hand over to the next line at the same instant it appears
            plans.append((line, x0, cum[-1], frames))
            keep = share
    total = clock
    first_x0 = plans[0][1]

    def anim(attr, frames, start):
        frames = [(0.0, start)] + frames + [(total, frames[-1][1])]
        keys = ";".join(f"{min(tm / total, 1):.4f}" for tm, _ in frames)
        vals = ";".join(f"{v:.1f}" for _, v in frames)
        return (f'<animate attributeName="{attr}" dur="{total:.2f}s" repeatCount="indefinite" '
                f'calcMode="discrete" keyTimes="{keys}" values="{vals}"/>')

    base = h / 2 + size * 0.35
    defs, texts = [], []
    for i, (line, x0, lw, frames) in enumerate(plans):
        static = lw + 2 if i == 0 else 0  # what a renderer without SMIL shows: the first line
        defs.append(f'<clipPath id="c{i}"><rect x="{x0:.1f}" y="0" width="{static:.1f}" height="{h}">'
                    f'{anim("width", frames, 0.0)}</rect></clipPath>')
        texts.append(f'<text x="{x0:.1f}" y="{base:.1f}" clip-path="url(#c{i})" xml:space="preserve">{esc(line)}</text>')
    ch = size * 1.15
    spoken = " · ".join(e if isinstance(e, str) else e[-1] for e in script)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(spoken)}">
<defs>{"".join(defs)}</defs>
<g font-family="{MONO}" font-size="{size}" font-weight="600" fill="{t["text"]}">{"".join(texts)}</g>
<rect x="{first_x0:.1f}" y="{(h - ch) / 2:.1f}" width="3" height="{ch:.1f}" fill="{t["text"]}">{anim("x", cursor, first_x0)}<animate attributeName="opacity" values="1;1;0;0" dur="1s" repeatCount="indefinite"/></rect>
</svg>
'''


def badge_svg(t, name, label, version=None, narrow=False, live=True):
    """A pill link: a name, then a tagline after a divider. Used for the featured project and the blog.
    `version` is the project's latest release tag, shown after its name when there is one.
    The narrow form drops the tagline so the pill fits a phone screen at full size.
    `live` draws the filled green dot of a running service; otherwise the dot is a plain ring."""
    fs, h = 13, 32
    name_w = sum(char_w(c, fs) for c in name)
    dot = (f'<circle cx="18" cy="{h / 2}" r="4" fill="{t["add"]}"/>' if live else
           f'<circle cx="18" cy="{h / 2}" r="3.5" fill="none" stroke="{t["muted"]}" stroke-width="1.5"/>')
    ver = f'<text x="{30 + name_w + 8:.0f}" y="{h / 2 + 4}" font-size="11" fill="{t["muted"]}">{esc(version)}</text>' if version else ""
    w1 = name_w + 44 + (len(version) * 11 * 0.6 + 8 if version else 0)
    w2 = 0 if narrow else sum(char_w(c, 12) for c in label) + 28
    w = w1 + w2
    tagline = "" if narrow else (
        f'<path d="M{w1:.0f} 7V{h - 7}" stroke="{t["border"]}"/>'
        f'<text x="{w1 + 14:.0f}" y="{h / 2 + 4}" font-size="12" fill="{t["muted"]}">{esc(label)}</text>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h}" viewBox="0 0 {w:.0f} {h}" font-family="{MONO}">
<rect x="0.5" y="0.5" width="{w - 1:.0f}" height="{h - 1}" rx="{(h - 1) / 2}" fill="{t["bg"]}" stroke="{t["border"]}"/>
{dot}
<text x="30" y="{h / 2 + 4.5}" font-size="{fs}" font-weight="600" fill="{t["text"]}">{esc(name)}</text>{ver}
{tagline}
</svg>
'''


def activity_narrow_svg(t, s, d):
    """The seven-day panel for phones: three counters, then lines changed beside the daily bars."""
    w, h, cw = 360, 212, 108
    cells = [(d["commits"], t["text"]), (d["prs"], t["text"]), (d["repos"], t["text"]),
             (f"+{d['added']:,}", t["add"]), (f"−{d['removed']:,}", t["rem"])]
    nums = ""
    for i, (v, color) in enumerate(cells):
        x, y = 18 + cw * (i % 3) + cw / 2, 76 if i < 3 else 134
        nums += (f'<text x="{x:.0f}" y="{y}" font-size="22" font-weight="700" fill="{color}" text-anchor="middle">{esc(v)}</text>'
                 f'<text x="{x:.0f}" y="{y + 18}" font-size="11" fill="{t["muted"]}" text-anchor="middle">{esc(s["cells"][i])}</text>')
    peak = max(d["per_day"]) or 1
    bars = []
    for i, (n, label) in enumerate(zip(d["per_day"], d["day_labels"])):
        x = 243 + i * 14
        bh = max(2, round(34 * n / peak)) if n else 2
        bars.append(f'<rect x="{x}" y="{138 - bh}" width="9" height="{bh}" rx="1.5" fill="{t["text"] if n else t["weak"]}"/>'
                    f'<text x="{x + 4.5}" y="152" font-size="9" fill="{t["muted"]}" text-anchor="middle">{esc(label)}</text>')
    top = s["top"].format(d["top"]) if d["top"] else s["idle"]
    spacing = ' letter-spacing="1.5"' if s["title"].isascii() else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{MONO}">
<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12" fill="{t["bg"]}" stroke="{t["border"]}"/>
<text x="18" y="30" font-size="12" font-weight="600"{spacing} fill="{t["muted"]}">{esc(s["title"])}</text>
<text x="{w - 18}" y="30" font-size="12" fill="{t["muted"]}" text-anchor="end">{esc(d["range"])}</text>
{nums}
{"".join(bars)}
<text x="18" y="180" font-size="11" fill="{t["muted"]}">{esc(top)}</text>
<text x="18" y="197" font-size="11" fill="{t["muted"]}">{esc(s["updated"].format(d["updated"]))}</text>
</svg>
'''


def activity_svg(t, s, d):
    """Seven-day panel: five counters on the left, commits per day on the right."""
    w, h = 720, 170
    cells = [(d["commits"], t["text"]), (d["prs"], t["text"]), (d["repos"], t["text"]),
             (f"+{d['added']:,}", t["add"]), (f"−{d['removed']:,}", t["rem"])]
    cw = 94
    nums = "".join(
        f'<text x="{24 + cw * i + cw / 2:.0f}" y="88" font-size="24" font-weight="700" fill="{color}" text-anchor="middle">{esc(v)}</text>'
        f'<text x="{24 + cw * i + cw / 2:.0f}" y="110" font-size="11" fill="{t["muted"]}" text-anchor="middle">{esc(s["cells"][i])}</text>'
        for i, (v, color) in enumerate(cells))
    peak = max(d["per_day"]) or 1
    bars = []
    for i, (n, label) in enumerate(zip(d["per_day"], d["day_labels"])):
        x = 528 + i * 24
        bh = max(2, round(56 * n / peak)) if n else 2
        bars.append(f'<rect x="{x}" y="{104 - bh}" width="16" height="{bh}" rx="2" fill="{t["text"] if n else t["weak"]}"/>'
                    f'<text x="{x + 8}" y="124" font-size="11" fill="{t["muted"]}" text-anchor="middle">{esc(label)}</text>')
    top = s["top"].format(d["top"]) if d["top"] else s["idle"]
    spacing = ' letter-spacing="1.5"' if s["title"].isascii() else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{MONO}">
<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12" fill="{t["bg"]}" stroke="{t["border"]}"/>
<text x="24" y="34" font-size="12" font-weight="600"{spacing} fill="{t["muted"]}">{esc(s["title"])}</text>
<text x="{w - 24}" y="34" font-size="12" fill="{t["muted"]}" text-anchor="end">{esc(d["range"])}</text>
<path d="M504 52V124" stroke="{t["border"]}"/>
{nums}
{"".join(bars)}
<text x="24" y="152" font-size="11" fill="{t["muted"]}">{esc(top)}</text>
<text x="{w - 24}" y="152" font-size="11" fill="{t["muted"]}" text-anchor="end">{esc(s["updated"].format(d["updated"]))}</text>
</svg>
'''


def graphql(query, variables):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required for the contribution calendar")
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": "Bearer " + token, "User-Agent": "profile-readme-updater"})
    body = fetch(req)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def calendar():
    """The last year of contributions as [(week index, date, count)]."""
    data = graphql("query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{"
                   "totalContributions weeks{contributionDays{date contributionCount}}}}}}", {"login": USER})
    cal = data["user"]["contributionsCollection"]["contributionCalendar"]
    days = [(w, dt.date.fromisoformat(d["date"]), d["contributionCount"])
            for w, week in enumerate(cal["weeks"]) for d in week["contributionDays"]]
    return dict(total=cal["totalContributions"], weeks=len(cal["weeks"]), days=days)


def rnd(key, salt):
    """A stable pseudo-random number in [0, 1) for a date, so a star never moves between runs."""
    return int(hashlib.md5(f"{salt}:{key}".encode()).hexdigest()[:8], 16) / 0x100000000


def sky_svg(t, s, cal, narrow=False):
    """A year as a night sky: every day is a star, days with contributions light up,
    and the brightest nights of each streak are joined into a constellation.
    The narrow form is the same sky on a phone-sized canvas, with the captions stacked."""
    w, h, pad, x_lo, x_span, jitter = (360, 316, 18, 36, 288, 30) if narrow else (720, 300, 24, 62, 596, 44)
    top, bottom = 58, 230
    weeks = max(cal["weeks"] - 1, 1)
    peak = max((c for _, _, c in cal["days"]), default=0) or 1

    def place(week, day):
        x = x_lo + week / weeks * x_span + (rnd(day, "x") - 0.5) * jitter
        band = 144 + 30 * math.sin(2 * math.pi * week / weeks * 1.2 + 0.5)  # a slow Milky Way curve
        spread = (rnd(day, "a") + rnd(day, "b") + rnd(day, "c")) / 3 - 0.5
        return x, min(bottom, max(top, band + spread * 170))

    nights = sum(1 for _, _, c in cal["days"] if c)
    k = max(0.55, min(1.0, (45 / nights) ** 0.35)) if nights else 1.0  # a crowded sky gets smaller, calmer stars
    dust, stars, lit = [], [], []
    for week, day, count in cal["days"]:
        x, y = place(week, day)
        if not count:
            dust.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{0.5 + 0.5 * rnd(day, "r"):.2f}" '
                        f'opacity="{0.22 + 0.4 * rnd(day, "o"):.2f}"/>')
            continue
        r = (1.5 + 2.3 * math.sqrt(count / peak)) * k
        lit.append(dict(day=day, count=count, x=x, y=y, r=r))
        spark = ""
        if count >= 0.6 * peak:
            a = r * 4.2
            spark = (f'<path d="M{x - a:.1f} {y:.1f}H{x + a:.1f}M{x:.1f} {y - a:.1f}V{y + a:.1f}" '
                     f'stroke="{t["text"]}" stroke-width=".7" opacity=".65"/>')
        stars.append(
            f'<g class="s" style="animation-duration:{2.6 + 2.4 * rnd(day, "d"):.1f}s;animation-delay:-{4 * rnd(day, "p"):.1f}s">'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * 3.2:.1f}" opacity="{0.09 * k:.3f}"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * 1.9:.1f}" opacity="{0.14 * k:.3f}"/>'
            f'{spark}<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"/></g>')

    # Constellations: a run of nearby active days, at most twelve nights long; join its six brightest.
    chains, streak, best_streak, prev = [], 0, 0, None
    for star in lit:
        gap = (star["day"] - prev["day"]).days if prev else None
        streak = streak + 1 if gap == 1 else 1
        best_streak = max(best_streak, streak)
        if prev and gap <= 2 and len(chains[-1]) < 12:
            chains[-1].append(star)
        else:
            chains.append([star])
        prev = star
    lines = []
    for n, chain in enumerate(c for c in chains if len(c) > 1):
        pick = sorted(sorted(chain, key=lambda p: -p["count"])[:6], key=lambda p: p["x"])
        path, rest = [pick[0]], pick[1:]
        while rest:  # nearest neighbour, so the figure reads as a shape instead of a zigzag
            nxt = min(rest, key=lambda p: (p["x"] - path[-1]["x"]) ** 2 + (p["y"] - path[-1]["y"]) ** 2)
            rest.remove(nxt)
            path.append(nxt)
        d = "M" + "L".join(f'{p["x"]:.1f} {p["y"]:.1f}' for p in path)
        lines.append(f'<path class="c" style="animation-delay:{0.3 + 0.15 * (n % 12):.2f}s" pathLength="1" d="{d}"/>')

    label = ""
    if lit:
        b = max(lit, key=lambda p: (p["count"], p["day"]))
        txt = s["brightest"].format(m=b["day"].month, d=b["day"].day, mon=f"{b['day']:%b}", n=b["count"])
        tw, reach = sum(char_w(c, 10) for c in txt), b["r"] * 4.2 + 6
        x0 = min(max(b["x"] - tw / 2, pad + 4), w - pad - 4 - tw)
        spots = [(x0, b["y"] + reach + 9), (x0, b["y"] - reach - 2),  # below, above, left, right of the star
                 (b["x"] - reach - tw, b["y"] + 3.5), (b["x"] + reach, b["y"] + 3.5)]

        def clear(spot):  # inside the sky and not on top of another lit star
            lx, ly = spot
            if lx < pad or lx + tw > w - pad or ly - 10 < top - 8 or ly > bottom + 12:
                return False
            return not any(lx - p["r"] * 2 < p["x"] < lx + tw + p["r"] * 2 and ly - 11 - p["r"] * 2 < p["y"] < ly + 3 + p["r"] * 2
                           for p in lit if p is not b)

        lx, ly = next((sp for sp in spots if clear(sp)), spots[0])
        label = (f'<rect x="{lx - 4:.1f}" y="{ly - 10:.1f}" width="{tw + 8:.1f}" height="14" rx="3" fill="{t["bg"]}" opacity=".8"/>'
                 f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="10" fill="{t["muted"]}">{esc(txt)}</text>')

    months, last_x, seen = [], -99, None
    for week, day, _ in cal["days"]:
        if day.month != seen and (seen is None or day.day <= 7):
            x = x_lo + week / weeks * x_span
            if seen is not None and x - last_x >= 30:
                months.append(f'<text x="{x:.0f}" y="254" font-size="9" fill="{t["muted"]}" text-anchor="middle" '
                              f'opacity=".8">{esc(s["months"][day.month - 1])}</text>')
                last_x = x
        seen = day.month

    first, last = cal["days"][0][1], cal["days"][-1][1]
    stats = s["sky_stats"].format(total=cal["total"], lit=len(lit), streak=best_streak)
    spacing = ' letter-spacing="1.5"' if s["sky_title"].isascii() else ""
    if narrow:
        span = f"{first:%Y-%m} → {last:%Y-%m}"
        captions = (f'<text x="{pad}" y="280" font-size="10.5" fill="{t["muted"]}">{esc(s["sky_legend"])}</text>'
                    f'<text x="{pad}" y="297" font-size="10.5" fill="{t["muted"]}">{esc(stats)}</text>')
    else:
        span = f"{first:%Y-%m-%d} → {last:%Y-%m-%d}"
        captions = (f'<text x="{pad}" y="282" font-size="11" fill="{t["muted"]}">{esc(s["sky_legend"])}</text>'
                    f'<text x="{w - pad}" y="282" font-size="11" fill="{t["muted"]}" text-anchor="end">{esc(stats)}</text>')
    m0, m1 = (w * 0.29, 66), (w * 0.56, 66 + w * 0.103)  # the shooting star's path
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{MONO}">
<defs><linearGradient id="tail" gradientUnits="userSpaceOnUse" x1="-54" y1="-21" x2="0" y2="0"><stop offset="0" stop-color="{t["text"]}" stop-opacity="0"/><stop offset="1" stop-color="{t["text"]}"/></linearGradient></defs>
<style>
@keyframes tw{{0%,100%{{opacity:1}}50%{{opacity:.45}}}}
@keyframes draw{{to{{stroke-dashoffset:0}}}}
@keyframes shoot{{0%{{transform:translate({m0[0]:.0f}px,{m0[1]:.0f}px);opacity:0}}1.5%{{opacity:.9}}6%{{transform:translate({m1[0]:.0f}px,{m1[1]:.0f}px);opacity:0}}100%{{transform:translate({m1[0]:.0f}px,{m1[1]:.0f}px);opacity:0}}}}
.s{{animation:tw 3s ease-in-out infinite}}
.c{{fill:none;stroke:{t["muted"]};stroke-width:.8;stroke-linecap:round;opacity:.6;stroke-dasharray:1;stroke-dashoffset:1;animation:draw 1.4s ease-out forwards}}
.m{{animation:shoot 13s linear 2.5s infinite;opacity:0}}
</style>
<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12" fill="{t["bg"]}" stroke="{t["border"]}"/>
<text x="{pad}" y="34" font-size="12" font-weight="600"{spacing} fill="{t["muted"]}">{esc(s["sky_title"])}</text>
<text x="{w - pad}" y="34" font-size="12" fill="{t["muted"]}" text-anchor="end">{span}</text>
<g fill="{t["muted"]}">{"".join(dust)}</g>
{"".join(lines)}
<g fill="{t["text"]}">{"".join(stars)}</g>
<g class="m"><path d="M-54 -21L0 0" stroke="url(#tail)" stroke-width="1.4" stroke-linecap="round"/></g>
{label}
{"".join(months)}
{captions}
</svg>
'''


def latest_release(repo):
    """The repo's latest release tag, or None if it has none or the API won't say."""
    try:
        return get(f"repos/{USER}/{repo}/releases/latest").get("tag_name")
    except Exception as e:  # a badge without a version beats a failed run
        print("latest release unavailable:", e)
        return None


def when(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def ago(s, then, now):
    days = (now.astimezone(TZ).date() - then.astimezone(TZ).date()).days
    return s["today"] if days <= 0 else (s["yesterday"] if days == 1 else s["ago"].format(days))


def describe(desc, lang):
    """Repo descriptions here read 'English | 中文'; keep the part for this language, up to its colon."""
    parts = (desc or "").split(" | ")
    if lang == "en":
        return parts[0].split(": ")[0].strip()
    return parts[-1].split("：")[0].strip()


def collect(now):
    # The panel's seven bars are today and the six days before it in UTC+8, so the counters
    # start at that first day's midnight too, and the date range says exactly those days.
    today = now.astimezone(TZ).date()
    days = [today - dt.timedelta(days=6 - i) for i in range(7)]
    since = dt.datetime.combine(days[0], dt.time(), TZ)
    iso = since.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    per_day = dict.fromkeys(days, 0)
    repos = [r for r in get(f"users/{USER}/repos?sort=pushed&per_page=30&type=owner")
             if not r["fork"] and r["name"].lower() != USER.lower()]
    commits, added, removed, per_repo, latest = 0, 0, 0, {}, {}
    for r in repos:
        if when(r["pushed_at"]) < since:
            continue
        for c in get(f"repos/{r['full_name']}/commits?author={USER}&since={iso}&per_page=100"):
            commits += 1
            per_repo[r["name"]] = per_repo.get(r["name"], 0) + 1
            if len(latest.setdefault(r["name"], [])) < 3:  # the API lists newest first
                latest[r["name"]].append(dict(sha=c["sha"][:7], url=c["html_url"], date=when(c["commit"]["author"]["date"]),
                                              subject=c["commit"]["message"].split("\n")[0]))
            day = when(c["commit"]["author"]["date"]).astimezone(TZ).date()
            if day in per_day:
                per_day[day] += 1
            stats = get(f"repos/{r['full_name']}/commits/{c['sha']}").get("stats", {})
            added += stats.get("additions", 0)
            removed += stats.get("deletions", 0)
    prs = get("search/issues?per_page=50&q=" + urllib.parse.quote(f"author:{USER} type:pr created:>={iso}"))
    data = dict(
        commits=commits, prs=prs["total_count"], repos=len(per_repo), added=added, removed=removed,
        per_day=[per_day[x] for x in days],
        top=max(per_repo, key=per_repo.get) if per_repo else "",
        range=f"{days[0]:%m-%d} → {today:%m-%d}",
        updated=f"{now.astimezone(TZ):%m-%d %H:%M}",
        weekdays=[x.weekday() for x in days],
    )
    return data, repos[:5], prs["items"], per_repo, latest


def md_text(text, limit=72):
    """Commit subjects and PR titles as plain Markdown text: cut long ones, and escape anything
    that would turn into formatting, HTML, a mention or an issue link."""
    text = text if len(text) <= limit else text[:limit - 1].rstrip() + "…"
    return re.sub(r"([\\`*_{}\[\]<>()#+!|~@&])", r"\\\1", text)


def feed_md(lang, repos, pr_items, per_repo, latest, now):
    s = TEXT[lang]
    feed = []
    for r in repos:
        n = per_repo.get(r["name"])
        if lang == "en":
            note = s["commits"].format(n, "" if n == 1 else "s") if n else s["touched"].format(ago(s, when(r["pushed_at"]), now))
        else:
            note = s["commits"].format(n, "") if n else s["touched"].format(ago(s, when(r["pushed_at"]), now))
        sub = "".join(f"\n  - [`{c['sha']}`]({c['url']}) {md_text(c['subject'])} <sub>{ago(s, c['date'], now)}</sub>"
                      for c in latest.get(r["name"], []))
        feed.append((when(r["pushed_at"]), f"[{r['name']}]({r['html_url']})", describe(r["description"], lang), note, sub))
    for item in pr_items:
        repo = item["repository_url"].split("repos/")[-1]
        if repo.split("/")[0].lower() == USER.lower():
            continue
        made = when(item["created_at"])
        feed.append((made, f"[{repo}]({item['html_url']})", md_text(item["title"]), s["pr"].format(ago(s, made, now)), ""))
    feed.sort(key=lambda f: f[0], reverse=True)
    lines = [f"- **{name}**" + (f" — {desc}" if desc else "") + f" <sub>{note}</sub>" + sub
             for _, name, desc, note, sub in feed[:6]]
    return "\n".join(lines) or s["quiet"]


def main():
    ASSETS.mkdir(exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc)
    data, repos, pr_items, per_repo, latest = collect(now)
    version = latest_release(FEATURED)
    try:
        cal = calendar()
    except Exception as e:  # keep yesterday's sky rather than fail the whole run
        print("contribution calendar unavailable:", e)
        cal = None
    for lang, s in TEXT.items():
        d = dict(data, day_labels=[s["days"][k] for k in data["weekdays"]])
        for theme, t in THEMES.items():
            # Each picture comes in two widths; the README picks the narrow one on phone-sized screens.
            art = {
                f"header-{lang}-{theme}": typing_svg(s["header"], t),
                f"header-{lang}-{theme}-narrow": typing_svg(s["header"], t, size=19, w=360, h=48),
                f"badge-{lang}-{theme}": badge_svg(t, FEATURED, s["badge"], version),
                f"badge-{lang}-{theme}-narrow": badge_svg(t, FEATURED, s["badge"], version, narrow=True),
                f"blog-{lang}-{theme}": badge_svg(t, s["blog"], BLOG, live=False),
                f"blog-{lang}-{theme}-narrow": badge_svg(t, s["blog"], BLOG, narrow=True, live=False),
                f"activity-{lang}-{theme}": activity_svg(t, s, d),
                f"activity-{lang}-{theme}-narrow": activity_narrow_svg(t, s, d),
            }
            if cal:
                art[f"sky-{lang}-{theme}"] = sky_svg(t, s, cal)
                art[f"sky-{lang}-{theme}-narrow"] = sky_svg(t, s, cal, narrow=True)
            for name, svg in art.items():
                (ASSETS / f"{name}.svg").write_text(svg, encoding="utf-8")
        readme = READMES[lang]
        feed = feed_md(lang, repos, pr_items, per_repo, latest, now)
        text = readme.read_text(encoding="utf-8")
        text = re.sub(r"(<!-- RECENT_ACTIVITY:START -->).*?(<!-- RECENT_ACTIVITY:END -->)",
                      lambda m: f"{m[1]}\n{feed}\n{m[2]}", text, flags=re.S)
        readme.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
