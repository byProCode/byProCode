"""Regenerate the profile's weekly activity card.

Stdlib only. Run by .github/workflows/update.yml; locally: GITHUB_TOKEN=... python scripts/update.py
"""
import datetime as dt
import html
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

USER = os.environ.get("PROFILE_USER", "byProCode")
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
TZ = dt.timezone(dt.timedelta(hours=8))  # owner's local time (UTC+8)

THEMES = {
    "dark": dict(text="#fafafa", muted="#a3a3a3"),
    "light": dict(text="#171717", muted="#737373"),
}
FONT = "-apple-system, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', 'Noto Sans CJK SC', sans-serif"

def get(path):
    req = urllib.request.Request("https://api.github.com/" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "profile-readme-updater"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def esc(s):
    return html.escape(s, quote=True)


def card_svg(t, d):
    """A small black-and-white card with this week's numbers."""
    w, h = 460, 150
    stats = [("提交", d["commits"]), ("PR", d["prs"]), ("仓库", d["repos"])]
    cells = "".join(
        f'<text x="{w / 6 * (2 * i + 1):.0f}" y="82" font-size="30" font-weight="600" fill="{t["text"]}" text-anchor="middle">{v}</text>'
        f'<text x="{w / 6 * (2 * i + 1):.0f}" y="104" font-size="12" fill="{t["muted"]}" text-anchor="middle">{esc(k)}</text>'
        for i, (k, v) in enumerate(stats))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">
<text x="{w / 2:.0f}" y="30" font-size="12" fill="{t["muted"]}" text-anchor="middle">最近 7 天 · {esc(d["range"])}</text>
{cells}
<text x="{w / 2:.0f}" y="136" font-size="12" fill="{t["muted"]}" text-anchor="middle">更新于 {esc(d["updated"])}</text>
</svg>
'''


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
        range=f"{since.astimezone(TZ):%m.%d} – {now.astimezone(TZ):%m.%d}",
        updated=f"{now.astimezone(TZ):%m-%d %H:%M}",
    )
    return digest


def main():
    ASSETS.mkdir(exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc)
    digest = collect(now)
    for name, t in THEMES.items():
        (ASSETS / f"card-{name}.svg").write_text(card_svg(t, digest), encoding="utf-8")


if __name__ == "__main__":
    main()
