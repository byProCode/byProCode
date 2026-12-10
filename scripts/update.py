"""Regenerate the profile's header, weekly digest card and recent activity list.

Stdlib only. Run by .github/workflows/update.yml; locally: GITHUB_TOKEN=... python scripts/update.py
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
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
README = ROOT / "README.md"
TZ = dt.timezone(dt.timedelta(hours=8))  # owner's local time (UTC+8)

THEMES = {
    "dark": dict(bg="#0d1117", panel="#161b22", bubble="#1f2a37", border="#30363d",
                 text="#e6edf3", muted="#8b949e", accent="#2aabee"),
    "light": dict(bg="#ffffff", panel="#f6f8fa", bubble="#e8f4fd", border="#d0d7de",
                  text="#1f2328", muted="#656d76", accent="#168acd"),
}
FONT = "-apple-system, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', 'Noto Sans CJK SC', sans-serif"

HEADER_LINES = [
    "你好，我是 Procode",
    "Monash 计算机专业",
    "喜欢把重复的事情交给代码，写自托管的小工具",
    "/stack  Python · JavaScript · Linux · Telegram Bot API",
]


def get(path):
    req = urllib.request.Request("https://api.github.com/" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "profile-readme-updater"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def text_width(s, size):
    return sum(size if ord(c) > 0x2E80 else size * 0.55 for c in s)


def esc(s):
    return html.escape(s, quote=True)


def header_svg(t):
    """A bot chat window: bubbles pop in one after another, like pushes arriving."""
    w, fs, top = 720, 17, 64
    parts, styles, y = [], [], top
    for i, line in enumerate(HEADER_LINES):
        bw = text_width(line, fs) + 36
        delay = 0.4 + i * 0.9
        cmd = line.startswith("/")
        fill = t["accent"] if cmd else t["bubble"]
        color = "#ffffff" if cmd else t["text"]
        x = w - 24 - bw if cmd else 24
        parts.append(
            f'<g class="b{i}"><rect x="{x:.0f}" y="{y}" width="{bw:.0f}" height="38" rx="14" fill="{fill}"/>'
            f'<text x="{x + 18:.0f}" y="{y + 25}" font-size="{fs}" fill="{color}">{esc(line)}</text></g>')
        styles.append(f".b{i}{{opacity:0;animation:pop .35s ease-out {delay:.2f}s forwards}}")
        y += 50
    h = y + 14
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">
<style>@keyframes pop{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}{"".join(styles)}</style>
<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="16" fill="{t["panel"]}" stroke="{t["border"]}"/>
<circle cx="36" cy="30" r="13" fill="{t["accent"]}"/><text x="36" y="35" font-size="13" fill="#fff" text-anchor="middle" font-weight="700">P</text>
<text x="58" y="27" font-size="15" font-weight="600" fill="{t["text"]}">Procode</text>
<text x="58" y="44" font-size="12" fill="{t["accent"]}">在线 · 自托管中</text>
{"".join(parts)}
</svg>
'''


def digest_svg(t, d):
    """A weekly briefing card, styled like edmoodle-bot's /week push."""
    w, h = 720, 150
    cells = [("提交", d["commits"]), ("Pull Request", d["prs"]), ("活跃仓库", d["repos"])]
    cw = (w - 48) / 3
    body = "".join(
        f'<text x="{24 + cw * i + cw / 2:.0f}" y="96" font-size="34" font-weight="700" fill="{t["text"]}" text-anchor="middle">{v}</text>'
        f'<text x="{24 + cw * i + cw / 2:.0f}" y="120" font-size="13" fill="{t["muted"]}" text-anchor="middle">{esc(k)}</text>'
        for i, (k, v) in enumerate(cells))
    top = f"最忙：{d['top']}" if d["top"] else "这周在休息"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">
<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="16" fill="{t["panel"]}" stroke="{t["border"]}"/>
<rect x="1" y="20" width="4" height="30" rx="2" fill="{t["accent"]}"/>
<text x="24" y="34" font-size="15" font-weight="600" fill="{t["text"]}">本周摘要</text>
<text x="24" y="52" font-size="12" fill="{t["muted"]}">{esc(d["range"])} · {esc(top)}</text>
<text x="{w - 24}" y="34" font-size="12" fill="{t["muted"]}" text-anchor="end">更新于 {esc(d["updated"])}</text>
{body}
</svg>
'''


def ago(when, now):
    days = (now - when).days
    return "今天" if days <= 0 else ("昨天" if days == 1 else f"{days} 天前")


def collect(now):
    since = now - dt.timedelta(days=7)
    iso = since.strftime("%Y-%m-%dT%H:%M:%SZ")
    repos = [r for r in get(f"users/{USER}/repos?sort=pushed&per_page=30&type=owner")
             if not r["fork"] and r["name"].lower() != USER.lower()]
    commits, per_repo = 0, {}
    for r in repos:
        pushed = dt.datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00"))
        if pushed < since:
            continue
        n = len(get(f"repos/{r['full_name']}/commits?author={USER}&since={iso}&per_page=100"))
        commits += n
        if n:
            per_repo[r["name"]] = n
    prs = get("search/issues?per_page=50&q=" + urllib.parse.quote(f"author:{USER} type:pr created:>={since:%Y-%m-%d}"))
    digest = dict(
        commits=commits, prs=prs["total_count"], repos=len(per_repo),
        top=max(per_repo, key=per_repo.get) if per_repo else "",
        range=f"{since.astimezone(TZ):%m-%d} 至 {now.astimezone(TZ):%m-%d}",
        updated=f"{now.astimezone(TZ):%m-%d %H:%M}",
    )
    feed = []
    for r in repos[:5]:
        pushed = dt.datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00"))
        desc = (r["description"] or "").split(" | ")[-1].split("：")[0]
        n = per_repo.get(r["name"])
        note = f"本周 {n} 个提交" if n else "有更新"
        feed.append((pushed, f"[{r['name']}]({r['html_url']})", note, desc))
    for item in prs["items"]:
        repo = item["repository_url"].split("repos/")[-1]
        if repo.split("/")[0].lower() == USER.lower():
            continue
        made = dt.datetime.fromisoformat(item["created_at"].replace("Z", "+00:00"))
        feed.append((made, f"[{repo}]({item['html_url']})", "提交了 PR", item["title"]))
    feed.sort(key=lambda f: f[0], reverse=True)
    lines = [f"- `{ago(w, now)}` **{name}** {note}" + (f"：{desc}" if desc else "")
             for w, name, note, desc in feed[:6]]
    return digest, "\n".join(lines) or "- 最近很安静，可能在写作业"


def main():
    ASSETS.mkdir(exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc)
    digest, feed = collect(now)
    for name, t in THEMES.items():
        (ASSETS / f"header-{name}.svg").write_text(header_svg(t), encoding="utf-8")
        (ASSETS / f"digest-{name}.svg").write_text(digest_svg(t, digest), encoding="utf-8")
    text = README.read_text(encoding="utf-8")
    text = re.sub(r"(<!-- RECENT_ACTIVITY:START -->).*?(<!-- RECENT_ACTIVITY:END -->)",
                  lambda m: f"{m[1]}\n{feed}\n{m[2]}", text, flags=re.S)
    README.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
