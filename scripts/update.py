"""Regenerate the profile's typing header, project badge, 7-day activity panel and recent activity list.

Stdlib only. Run daily by .github/workflows/update.yml; locally: GITHUB_TOKEN=... python scripts/update.py
Writes English (README.md) and Chinese (README.zh-CN.md) variants, each in a dark and a light theme.
"""
import datetime as dt
import html
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

USER = os.environ.get("PROFILE_USER", "byProCode")
FEATURED = "edmoodle-bot"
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
        header=["Hi, I'm Procode", "Computer Science @ Monash", "Handing repetitive work to code",
                "Building small self-hosted tools"],
        badge="Ed · Moodle · OnTrack → Telegram",
        title="LAST 7 DAYS", cells=["Commits", "PRs", "Projects", "Added", "Removed"],
        days="MTWTFSS", top="Most active: {}", idle="Quiet week", updated="Updated {} UTC+8",
        commits="{} commit{} this week", touched="updated {}", pr="opened a PR · {}",
        today="today", yesterday="yesterday", ago="{} days ago",
        quiet="- Quiet week. Probably doing assignments.",
    ),
    "zh": dict(
        header=["你好，我是 Procode", "Monash 计算机专业", "喜欢把重复的事情交给代码", "写自托管的小工具"],
        badge="Ed · Moodle · OnTrack → Telegram",
        title="最近 7 天", cells=["提交", "PR", "项目", "新增行", "删除行"],
        days="一二三四五六日", top="最忙：{}", idle="这周在休息", updated="更新于 {}（UTC+8）",
        commits="本周 {} 个提交{}", touched="{}有更新", pr="提了 PR · {}",
        today="今天", yesterday="昨天", ago="{} 天前",
        quiet="- 最近很安静，可能在写作业",
    ),
}


def get(path):
    req = urllib.request.Request("https://api.github.com/" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "profile-readme-updater"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def esc(s):
    return html.escape(str(s), quote=True)


def char_w(c, size):
    return size if ord(c) > 0x2E80 else size * 0.6  # monospace Latin is 0.6em, CJK is 1em


def typing_svg(lines, t, size=28, w=720, h=64):
    """Lines are typed one at a time, held, erased, then the next one starts. SMIL, so it plays in <img>."""
    type_dt, hold, erase_dt, gap = 0.08, 1.8, 0.03, 0.35
    clock, plans, cursor = 0.3, [], [(0.0, None)]
    for line in lines:
        cum, acc = [], 0.0
        for c in line:
            acc += char_w(c, size)
            cum.append(acc)
        x0 = (w - acc) / 2
        frames = [(clock, 0.0)]
        cursor.append((clock, x0))
        for cw in cum:
            clock += type_dt
            frames.append((clock, cw))
            cursor.append((clock, x0 + cw))
        clock += hold
        for cw in list(reversed(cum[:-1])) + [0.0]:
            clock += erase_dt
            frames.append((clock, cw))
            cursor.append((clock, x0 + cw))
        clock += gap
        plans.append((line, x0, acc, frames))
    total = clock
    first_x0 = plans[0][1]
    cursor[0] = (0.0, first_x0)

    def anim(attr, frames, fmt="{:.1f}"):
        if frames[0][0] > 0:
            frames = [(0.0, frames[0][1] if attr == "x" else 0.0)] + frames
        frames = frames + [(total, frames[-1][1])]
        keys = ";".join(f"{min(tm / total, 1):.4f}" for tm, _ in frames)
        vals = ";".join(fmt.format(v) for _, v in frames)
        return (f'<animate attributeName="{attr}" dur="{total:.2f}s" repeatCount="indefinite" '
                f'calcMode="discrete" keyTimes="{keys}" values="{vals}"/>')

    base = h / 2 + size * 0.35
    defs, texts = [], []
    for i, (line, x0, lw, frames) in enumerate(plans):
        static = lw + 2 if i == 0 else 0  # what a renderer without SMIL shows: the first line
        defs.append(f'<clipPath id="c{i}"><rect x="{x0:.1f}" y="0" width="{static:.1f}" height="{h}">'
                    f'{anim("width", frames)}</rect></clipPath>')
        texts.append(f'<text x="{x0:.1f}" y="{base:.1f}" clip-path="url(#c{i})">{esc(line)}</text>')
    ch = size * 1.15
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(" · ".join(lines))}">
<defs>{"".join(defs)}</defs>
<g font-family="{MONO}" font-size="{size}" font-weight="600" fill="{t["text"]}">{"".join(texts)}</g>
<rect x="{first_x0:.1f}" y="{(h - ch) / 2:.1f}" width="3" height="{ch:.1f}" fill="{t["text"]}">{anim("x", cursor)}<animate attributeName="opacity" values="1;1;0;0" dur="1s" repeatCount="indefinite"/></rect>
</svg>
'''


def badge_svg(t, label):
    """A pill linking to the featured project, in the spirit of a personal-site badge."""
    name, fs, h = FEATURED, 13, 32
    w1 = len(name) * fs * 0.6 + 44
    w2 = sum(char_w(c, 12) for c in label) + 28
    w = w1 + w2
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h}" viewBox="0 0 {w:.0f} {h}" font-family="{MONO}">
<rect x="0.5" y="0.5" width="{w - 1:.0f}" height="{h - 1}" rx="{(h - 1) / 2}" fill="{t["bg"]}" stroke="{t["border"]}"/>
<path d="M{w1:.0f} 7V{h - 7}" stroke="{t["border"]}"/>
<circle cx="18" cy="{h / 2}" r="4" fill="{t["add"]}"/>
<text x="30" y="{h / 2 + 4.5}" font-size="{fs}" font-weight="600" fill="{t["text"]}">{esc(name)}</text>
<text x="{w1 + 14:.0f}" y="{h / 2 + 4}" font-size="12" fill="{t["muted"]}">{esc(label)}</text>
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
    since = now - dt.timedelta(days=7)
    iso = since.strftime("%Y-%m-%dT%H:%M:%SZ")
    today = now.astimezone(TZ).date()
    days = [today - dt.timedelta(days=6 - i) for i in range(7)]
    per_day = dict.fromkeys(days, 0)
    repos = [r for r in get(f"users/{USER}/repos?sort=pushed&per_page=30&type=owner")
             if not r["fork"] and r["name"].lower() != USER.lower()]
    commits, added, removed, per_repo = 0, 0, 0, {}
    for r in repos:
        if when(r["pushed_at"]) < since:
            continue
        for c in get(f"repos/{r['full_name']}/commits?author={USER}&since={iso}&per_page=100"):
            commits += 1
            per_repo[r["name"]] = per_repo.get(r["name"], 0) + 1
            day = when(c["commit"]["author"]["date"]).astimezone(TZ).date()
            if day in per_day:
                per_day[day] += 1
            stats = get(f"repos/{r['full_name']}/commits/{c['sha']}").get("stats", {})
            added += stats.get("additions", 0)
            removed += stats.get("deletions", 0)
    prs = get("search/issues?per_page=50&q=" + urllib.parse.quote(f"author:{USER} type:pr created:>={since:%Y-%m-%d}"))
    data = dict(
        commits=commits, prs=prs["total_count"], repos=len(per_repo), added=added, removed=removed,
        per_day=[per_day[x] for x in days],
        top=max(per_repo, key=per_repo.get) if per_repo else "",
        range=f"{since.astimezone(TZ):%m-%d} → {now.astimezone(TZ):%m-%d}",
        updated=f"{now.astimezone(TZ):%m-%d %H:%M}",
        weekdays=[x.weekday() for x in days],
    )
    return data, repos[:5], prs["items"], per_repo


def feed_md(lang, repos, pr_items, per_repo, now):
    s = TEXT[lang]
    feed = []
    for r in repos:
        n = per_repo.get(r["name"])
        if lang == "en":
            note = s["commits"].format(n, "" if n == 1 else "s") if n else s["touched"].format(ago(s, when(r["pushed_at"]), now))
        else:
            note = s["commits"].format(n, "") if n else s["touched"].format(ago(s, when(r["pushed_at"]), now))
        feed.append((when(r["pushed_at"]), f"[{r['name']}]({r['html_url']})", describe(r["description"], lang), note))
    for item in pr_items:
        repo = item["repository_url"].split("repos/")[-1]
        if repo.split("/")[0].lower() == USER.lower():
            continue
        made = when(item["created_at"])
        feed.append((made, f"[{repo}]({item['html_url']})", item["title"], s["pr"].format(ago(s, made, now))))
    feed.sort(key=lambda f: f[0], reverse=True)
    lines = [f"- **{name}**" + (f" — {desc}" if desc else "") + f" <sub>{note}</sub>"
             for _, name, desc, note in feed[:6]]
    return "\n".join(lines) or s["quiet"]


def main():
    ASSETS.mkdir(exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc)
    data, repos, pr_items, per_repo = collect(now)
    for lang, s in TEXT.items():
        d = dict(data, day_labels=[s["days"][k] for k in data["weekdays"]])
        for theme, t in THEMES.items():
            (ASSETS / f"header-{lang}-{theme}.svg").write_text(typing_svg(s["header"], t), encoding="utf-8")
            (ASSETS / f"badge-{lang}-{theme}.svg").write_text(badge_svg(t, s["badge"]), encoding="utf-8")
            (ASSETS / f"activity-{lang}-{theme}.svg").write_text(activity_svg(t, s, d), encoding="utf-8")
        readme = READMES[lang]
        feed = feed_md(lang, repos, pr_items, per_repo, now)
        text = readme.read_text(encoding="utf-8")
        text = re.sub(r"(<!-- RECENT_ACTIVITY:START -->).*?(<!-- RECENT_ACTIVITY:END -->)",
                      lambda m: f"{m[1]}\n{feed}\n{m[2]}", text, flags=re.S)
        readme.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
