#!/usr/bin/env python3
"""Count poll votes from issues titled `vote: X` and redraw the poll images.

Every run recounts from all issues, so a run cancelled by the concurrency limit loses nothing.
Issue text is treated as data: only titles matching VOTE_RE count, and only fixed labels are drawn.
One account has one vote, and the newest counts. An issue closed as "not planned" is void.
"""

import json
import os
import re
import subprocess
from pathlib import Path

VOTE_RE = re.compile(r"^vote:\s*([A-D])\s*$")
ROOT = Path(__file__).resolve().parents[2]
TEXT = {
    "zh": {
        "title": "AI 跑命令前，你选哪种文档策略？",
        "total": "票",
        "A": "A 不接文档工具",
        "B": "B 让 AI 自己决定",
        "C": "C 出错和高风险时强制查",
        "D": "D 每次都强制查",
    },
    "en": {
        "title": "Which docs policy would you pick?",
        "total": "votes",
        "A": "A  No docs tool",
        "B": "B  Let the AI decide",
        "C": "C  Force on errors and high risk",
        "D": "D  Force every time",
    },
}


def tally(issues: list[dict]) -> dict[str, int]:
    latest = {}
    for issue in sorted(issues, key=lambda i: i["number"]):
        match = VOTE_RE.match(issue.get("title") or "")
        if not match or "pull_request" in issue or issue.get("state_reason") == "not_planned":
            continue
        user = issue.get("user") or {}
        if user.get("type") == "User":
            latest[user["id"]] = match.group(1)
    votes = list(latest.values())
    return {option: votes.count(option) for option in "ABCD"}


def render(counts: dict[str, int], lang: str) -> str:
    text = TEXT[lang]
    total = sum(counts.values())
    top = max(counts.values()) or 1
    rows = []
    for i, option in enumerate("ABCD"):
        y = 58 + i * 62
        count = counts[option]
        width = round(420 * count / top) if count else 4
        pct = round(100 * count / total) if total else 0
        rows.append(
            f'<text x="20" y="{y + 16}" class="l">{text[option]}</text>'
            f'<text x="540" y="{y + 16}" class="n" text-anchor="end">{count} · {pct}%</text>'
            f'<rect x="20" y="{y + 26}" width="520" height="16" rx="8" fill="#3a3a36"/>'
            f'<rect x="20" y="{y + 26}" width="{width}" height="16" rx="8" fill="#D97757">'
            f'<animate attributeName="width" from="0" to="{width}" dur="1.2s" begin="{i * 0.15}s" fill="freeze"/></rect>'
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="560" height="310" viewBox="0 0 560 310" role="img" '
        f'aria-label="{text["title"]}"><style>text{{font-family:-apple-system,\'Segoe UI\',\'Microsoft YaHei\','
        "'Noto Sans CJK SC',sans-serif}.l{fill:#FAF9F5;font-size:18px}.n{fill:#F0B59E;font-size:17px;font-weight:700}"
        "</style>"
        '<rect width="560" height="310" rx="16" fill="#1F1E1D"/>'
        f'<text x="20" y="36" fill="#FAF9F5" font-size="19" font-weight="700">{text["title"]}</text>'
        f'<text x="540" y="36" fill="#F0B59E" font-size="16" text-anchor="end">{total} {text["total"]}</text>'
        + "".join(rows)
        + "</svg>\n"
    )


def gh_json(path: str) -> list[dict]:
    out = subprocess.run(
        ["gh", "api", "--paginate", "--slurp", path], check=True, capture_output=True, text=True
    ).stdout
    return [item for page in json.loads(out) for item in page]


def main() -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    issues = gh_json(f"repos/{repo}/issues?state=all&per_page=100")
    counts = tally(issues)
    for lang in TEXT:
        (ROOT / "assets" / f"poll-{lang}.svg").write_text(render(counts, lang), encoding="utf-8")
    for issue in issues:
        if issue["state"] == "open" and VOTE_RE.match(issue.get("title") or ""):
            subprocess.run(
                ["gh", "issue", "close", str(issue["number"]), "--repo", repo,
                 "--comment", "投票已计入，感谢。Vote counted, thanks."],
                check=True,
            )
    print(counts)


if __name__ == "__main__":
    main()
