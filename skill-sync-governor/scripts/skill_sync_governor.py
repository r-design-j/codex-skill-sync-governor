#!/usr/bin/env python3
"""Review local Codex/Claude skill folders before GitHub sync."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


EXCLUDED_DIRS = {
    ".agent",
    ".codex-work",
    ".git",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
}

EXCLUDED_SUFFIXES = {
    ".pyc",
    ".log",
    ".tmp",
    ".DS_Store",
}

SECRET_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9_]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (RSA|OPENSSH|PRIVATE)"),
    re.compile(
        r"(?i)\b(tenant_access_token|app_secret|client_secret|private_key)\b"
        r"\s*[:=]\s*['\"]?[^'\"\s]{8,}"
    ),
    re.compile(r"(?i)Authorization:\s*Bearer\s+(?!\$)[A-Za-z0-9._-]{12,}"),
    re.compile(r"(?i)cookie:\s*(?!\$)[^\s]{12,}"),
]

PRIVATE_SURFACE_PATTERNS = [
    re.compile(r"/Users/[^/\s]+"),
    re.compile(r"(?i)\bmi\.feishu\.cn\b"),
    re.compile(r"(?i)\bfeishu\.cn\b"),
    re.compile(r"(?i)\bfigma\.com\b"),
    re.compile(r"(?i)\bmioffice\.cn\b"),
    re.compile(r"(?i)\bxiaomi\.com\b"),
    re.compile(r"(?i)\bgit\.n\.xiaomi\.com\b"),
    re.compile(r"(?i)\btest\.ai\.srv\b"),
    re.compile(r"(?i)\bSSRDOG\b"),
    re.compile(r"\bactiveFileKey\b"),
    re.compile(r"\bfileKey\b"),
]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def expand(path: str) -> Path:
    return Path(path).expanduser().resolve()


def should_skip(path: Path) -> bool:
    if any(part in EXCLUDED_DIRS for part in path.parts):
        return True
    if path.name in EXCLUDED_SUFFIXES:
        return True
    return any(path.name.endswith(suffix) for suffix in EXCLUDED_SUFFIXES)


def iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    if not root.exists():
        return files
    for path in root.rglob("*"):
        if should_skip(path):
            continue
        if path.is_file():
            files.append(path)
    return sorted(files)


def parse_frontmatter(skill_md: Path) -> dict[str, str]:
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end == -1:
        return {}
    result: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        result[key.strip()] = value.strip().strip("\"'")
    return result


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def skill_digest(files: list[Path], base: Path) -> str:
    h = hashlib.sha256()
    for path in files:
        rel = path.relative_to(base).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(file_sha256(path).encode("ascii"))
        h.update(b"\0")
    return h.hexdigest()


def scan_text(path: Path, patterns: list[re.Pattern[str]]) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    # Avoid flagging the scanner's own regex definitions or documented scan commands.
    text = "\n".join(
        line
        for line in text.splitlines()
        if "re.compile(" not in line and not line.strip().startswith("rg -n")
        and "$OPENAI_API_KEY" not in line
        and "$GROQ_API_KEY" not in line
        and "input_text=" not in line
        and "REDACTED" not in line
        and "redacted.stdout" not in line
    )
    hits: list[str] = []
    for pattern in patterns:
        if pattern.search(text):
            hits.append(pattern.pattern)
    return hits


def git_status(repo: Path | None) -> list[str]:
    if repo is None:
        return []
    try:
        result = subprocess.run(
            ["git", "status", "--short"],
            cwd=repo,
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError:
        return []
    if result.returncode != 0:
        return [f"git status failed: {result.stderr.strip()}"]
    return result.stdout.splitlines()


def classify_visibility(
    secret_hits: int, private_hits: int, name: str, skill_dir: Path | None = None
) -> str:
    lowered = name.lower()
    private_names = ("itp", "feishu", "figma", "wanxiang", "design-review")
    if secret_hits:
        return "blocked"
    if skill_dir is not None:
        parts = set(skill_dir.parts)
        if "private-workflow" in parts:
            return "private-workflow"
        if "local-only" in parts:
            return "local-only"
        if "defer-audit" in parts:
            return "defer-audit"
    if private_hits or any(part in lowered for part in private_names):
        return "private-workflow"
    return "public-starter"


def inspect_skill(skill_dir: Path, since: datetime | None) -> dict[str, Any]:
    files = iter_files(skill_dir)
    skill_md = skill_dir / "SKILL.md"
    frontmatter = parse_frontmatter(skill_md) if skill_md.exists() else {}
    name = frontmatter.get("name") or skill_dir.name
    validation: list[str] = []
    if not skill_md.exists():
        validation.append("missing SKILL.md")
    if not frontmatter.get("name"):
        validation.append("missing frontmatter name")
    if not frontmatter.get("description"):
        validation.append("missing frontmatter description")

    changed_files: list[str] = []
    if since is not None:
        for path in files:
            mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
            if mtime >= since:
                changed_files.append(path.relative_to(skill_dir).as_posix())

    secret_hits: list[dict[str, Any]] = []
    private_hits: list[dict[str, Any]] = []
    for path in files:
        rel = path.relative_to(skill_dir).as_posix()
        secrets = scan_text(path, SECRET_PATTERNS)
        private = scan_text(path, PRIVATE_SURFACE_PATTERNS)
        if secrets:
            secret_hits.append({"path": rel, "patterns": secrets})
        if private:
            private_hits.append({"path": rel, "patterns": private})

    return {
        "name": name,
        "path": str(skill_dir),
        "file_count": len(files),
        "bytes": sum(path.stat().st_size for path in files),
        "digest": skill_digest(files, skill_dir) if files else "",
        "validation": validation,
        "changed_files": changed_files,
        "secret_hits": secret_hits,
        "private_surface_hits": private_hits,
        "recommended_group": classify_visibility(
            len(secret_hits), len(private_hits), name, skill_dir
        ),
    }


def find_skill_dirs(roots: list[Path]) -> list[Path]:
    skill_dirs: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for skill_md in sorted(root.rglob("SKILL.md")):
            if should_skip(skill_md):
                continue
            skill_dirs.append(skill_md.parent)
    seen: set[Path] = set()
    result: list[Path] = []
    for path in skill_dirs:
        if path in seen:
            continue
        seen.add(path)
        result.append(path)
    return result


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Skill Sync Review",
        "",
        f"Generated: {report['generated_at']}",
        f"Since: {report['since'] or 'not filtered'}",
        "",
        "## Summary",
        "",
        f"- Skill roots: {len(report['skill_roots'])}",
        f"- Skills found: {report['summary']['skills_found']}",
        f"- Changed skills: {report['summary']['changed_skills']}",
        f"- Validation failures: {report['summary']['validation_failures']}",
        f"- Secret-hit skills: {report['summary']['secret_hit_skills']}",
        f"- Private-surface skills: {report['summary']['private_surface_skills']}",
        "",
        "## Changed Skills",
        "",
    ]
    changed = [s for s in report["skills"] if s["changed_files"]]
    if not changed:
        lines.append("- None")
    for skill in changed:
        lines.append(
            f"- `{skill['name']}` -> {skill['recommended_group']} "
            f"({len(skill['changed_files'])} changed files)"
        )
    lines.extend(["", "## Blockers", ""])
    blockers = [
        s for s in report["skills"] if s["validation"] or s["secret_hits"]
    ]
    if not blockers:
        lines.append("- None")
    for skill in blockers:
        if skill["validation"]:
            lines.append(f"- `{skill['name']}` validation: {skill['validation']}")
        if skill["secret_hits"]:
            paths = [hit["path"] for hit in skill["secret_hits"]]
            lines.append(f"- `{skill['name']}` secret hits: {paths}")
    lines.extend(["", "## Recommended Groups", ""])
    groups: dict[str, list[str]] = {}
    for skill in report["skills"]:
        groups.setdefault(skill["recommended_group"], []).append(skill["name"])
    for group, names in sorted(groups.items()):
        lines.append(f"- `{group}`: {', '.join(sorted(names))}")
    if report["git_status"]:
        lines.extend(["", "## Git Status", ""])
        for line in report["git_status"]:
            lines.append(f"- `{line}`")
    lines.append("")
    return "\n".join(lines)


def plan_publish_report(review_report: dict[str, Any], include_unchanged: bool) -> dict[str, Any]:
    skills = review_report["skills"]
    if not include_unchanged:
        skills = [skill for skill in skills if skill["changed_files"]]

    ready_public = []
    ready_private = []
    blocked = []
    local_only = []
    for skill in skills:
        if skill["validation"] or skill["secret_hits"]:
            blocked.append(skill)
        elif skill["recommended_group"] == "public-starter":
            ready_public.append(skill)
        elif skill["recommended_group"] == "private-workflow":
            ready_private.append(skill)
        else:
            local_only.append(skill)

    return {
        "generated_at": utc_now().isoformat(),
        "source_review_generated_at": review_report["generated_at"],
        "include_unchanged": include_unchanged,
        "summary": {
            "ready_public": len(ready_public),
            "ready_private": len(ready_private),
            "blocked": len(blocked),
            "local_only": len(local_only),
        },
        "ready_public": ready_public,
        "ready_private": ready_private,
        "blocked": blocked,
        "local_only": local_only,
        "policy": {
            "public": "copy into skills/public-starter only after diff review",
            "private": "copy into skills/private-workflow in a private repo only",
            "blocked": "do not publish until validation or secret issues are resolved",
        },
    }


def render_publish_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Skill Publish Plan",
        "",
        f"Generated: {report['generated_at']}",
        f"Source review: {report['source_review_generated_at']}",
        "",
        "## Summary",
        "",
    ]
    for key, value in report["summary"].items():
        lines.append(f"- {key.replace('_', ' ')}: {value}")
    sections = [
        ("Ready For Public Starter", "ready_public"),
        ("Ready For Private Workflow", "ready_private"),
        ("Blocked", "blocked"),
        ("Local Only", "local_only"),
    ]
    for title, key in sections:
        lines.extend(["", f"## {title}", ""])
        items = report[key]
        if not items:
            lines.append("- None")
            continue
        for skill in items:
            changed = len(skill["changed_files"])
            lines.append(
                f"- `{skill['name']}` ({changed} changed files, "
                f"{skill['file_count']} files total)"
            )
    lines.extend(
        [
            "",
            "## Next Actions",
            "",
            "- Review diffs before copying any skill into the repo.",
            "- Keep private workflow skills out of public repos.",
            "- Commit generated reports only when the repo is private and the user wants an audit trail.",
        ]
    )
    return "\n".join(lines) + "\n"


def local_changed_recently(skill: dict[str, Any], hours: float) -> bool:
    cutoff = utc_now() - timedelta(hours=hours)
    for path in iter_files(Path(skill["path"])):
        mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        if mtime >= cutoff:
            return True
    return False


def skill_map(roots: list[Path], since: datetime | None = None) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for skill_dir in find_skill_dirs(roots):
        skill = inspect_skill(skill_dir, since)
        result.setdefault(skill["name"], []).append(skill)
    return result


def build_pull_plan(args: argparse.Namespace) -> dict[str, Any]:
    repo_roots = [expand(path) for path in args.repo_skill_root]
    local_roots = [expand(path) for path in args.local_skill_root]
    repo_skills = skill_map(repo_roots)
    local_skills = skill_map(local_roots)

    items: list[dict[str, Any]] = []
    for name, repo_entries in sorted(repo_skills.items()):
        if len(repo_entries) > 1:
            items.append(
                {
                    "name": name,
                    "status": "repo-duplicate",
                    "repo_paths": [entry["path"] for entry in repo_entries],
                    "local_paths": [entry["path"] for entry in local_skills.get(name, [])],
                }
            )
            continue
        repo_skill = repo_entries[0]
        local_entries = local_skills.get(name, [])
        if not local_entries:
            items.append(
                {
                    "name": name,
                    "status": "install-candidate",
                    "repo_path": repo_skill["path"],
                    "local_paths": [],
                }
            )
            continue
        if len(local_entries) > 1:
            items.append(
                {
                    "name": name,
                    "status": "local-duplicate",
                    "repo_path": repo_skill["path"],
                    "local_paths": [entry["path"] for entry in local_entries],
                }
            )
            continue
        local_skill = local_entries[0]
        if repo_skill["digest"] == local_skill["digest"]:
            status = "up-to-date"
        elif local_changed_recently(local_skill, args.local_change_window_hours):
            status = "conflict-local-recent"
        else:
            status = "update-candidate"
        items.append(
            {
                "name": name,
                "status": status,
                "repo_path": repo_skill["path"],
                "local_path": local_skill["path"],
                "repo_digest": repo_skill["digest"],
                "local_digest": local_skill["digest"],
            }
        )

    repo_names = set(repo_skills)
    local_only = [
        entry
        for name, entries in sorted(local_skills.items())
        if name not in repo_names
        for entry in entries
    ]

    summary: dict[str, int] = {}
    for item in items:
        summary[item["status"]] = summary.get(item["status"], 0) + 1
    return {
        "generated_at": utc_now().isoformat(),
        "repo_skill_roots": [str(path) for path in repo_roots],
        "local_skill_roots": [str(path) for path in local_roots],
        "summary": summary,
        "items": items,
        "local_only_count": len(local_only),
        "local_only": [
            {"name": entry["name"], "path": entry["path"]} for entry in local_only
        ],
        "policy": {
            "install-candidate": "can be installed after backup and validation",
            "update-candidate": "can be updated after visible diff and backup",
            "conflict-local-recent": "do not overwrite; ask the user",
            "duplicate": "resolve repository or local duplicate before sync",
        },
    }


def render_pull_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Skill Pull Plan",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "## Summary",
        "",
    ]
    if report["summary"]:
        for key, value in sorted(report["summary"].items()):
            lines.append(f"- {key}: {value}")
    else:
        lines.append("- No repo skills found")
    lines.append(f"- local-only skills: {report['local_only_count']}")
    lines.extend(["", "## Repo To Local Actions", ""])
    if not report["items"]:
        lines.append("- None")
    for item in report["items"]:
        lines.append(f"- `{item['name']}` -> {item['status']}")
    lines.extend(["", "## Safety", ""])
    lines.append("- Do not overwrite `conflict-local-recent` skills.")
    lines.append("- Back up target skill folders before install or update.")
    lines.append("- Run validation after every applied update.")
    return "\n".join(lines) + "\n"


def build_report(args: argparse.Namespace) -> dict[str, Any]:
    roots = [expand(path) for path in args.skills_root]
    repo = expand(args.repo) if args.repo else None
    since = None
    if args.since_hours is not None:
        since = utc_now() - timedelta(hours=args.since_hours)
    skills = [inspect_skill(path, since) for path in find_skill_dirs(roots)]
    return {
        "generated_at": utc_now().isoformat(),
        "since": since.isoformat() if since else None,
        "skill_roots": [str(root) for root in roots],
        "git_status": git_status(repo),
        "summary": {
            "skills_found": len(skills),
            "changed_skills": sum(1 for s in skills if s["changed_files"]),
            "validation_failures": sum(1 for s in skills if s["validation"]),
            "secret_hit_skills": sum(1 for s in skills if s["secret_hits"]),
            "private_surface_skills": sum(
                1 for s in skills if s["private_surface_hits"]
            ),
        },
        "skills": sorted(skills, key=lambda item: item["name"]),
    }


def write_report(report: dict[str, Any], output_dir: Path) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    json_path = output_dir / f"skill-sync-review-{stamp}.json"
    md_path = output_dir / f"skill-sync-review-{stamp}.md"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return {"json": str(json_path), "markdown": str(md_path)}


def write_named_report(
    report: dict[str, Any],
    output_dir: Path,
    prefix: str,
    markdown_renderer,
) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    json_path = output_dir / f"{prefix}-{stamp}.json"
    md_path = output_dir / f"{prefix}-{stamp}.md"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(markdown_renderer(report), encoding="utf-8")
    return {"json": str(json_path), "markdown": str(md_path)}


def review(args: argparse.Namespace) -> int:
    report = build_report(args)
    if args.no_write:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    paths = write_report(report, expand(args.output))
    print(json.dumps({"summary": report["summary"], "outputs": paths}, indent=2))
    return 0


def publish_plan(args: argparse.Namespace) -> int:
    review_report = build_report(args)
    report = plan_publish_report(review_report, args.include_unchanged)
    if args.no_write:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    paths = write_named_report(
        report,
        expand(args.output),
        "skill-sync-publish-plan",
        render_publish_markdown,
    )
    print(json.dumps({"summary": report["summary"], "outputs": paths}, indent=2))
    return 0


def pull_plan(args: argparse.Namespace) -> int:
    report = build_pull_plan(args)
    if args.no_write:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    paths = write_named_report(
        report,
        expand(args.output),
        "skill-sync-pull-plan",
        render_pull_markdown,
    )
    print(json.dumps({"summary": report["summary"], "outputs": paths}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    review_parser = subparsers.add_parser("review", help="scan skills and write a review")
    review_parser.add_argument(
        "--skills-root",
        action="append",
        default=[],
        help="Skill root to scan. Repeat for multiple roots.",
    )
    review_parser.add_argument("--repo", help="Optional git repo to include status for.")
    review_parser.add_argument(
        "--since-hours",
        type=float,
        default=24,
        help="Mark files changed within this many hours. Use 0 to disable.",
    )
    review_parser.add_argument(
        "--output",
        default=".skill-sync-governor/reports",
        help="Directory for JSON and markdown reports.",
    )
    review_parser.add_argument(
        "--no-write",
        action="store_true",
        help="Print JSON to stdout instead of writing files.",
    )
    review_parser.set_defaults(func=review)

    publish_parser = subparsers.add_parser(
        "publish-plan", help="review local skills and write a publish plan"
    )
    publish_parser.add_argument(
        "--skills-root",
        action="append",
        default=[],
        help="Skill root to scan. Repeat for multiple roots.",
    )
    publish_parser.add_argument("--repo", help="Optional git repo to include status for.")
    publish_parser.add_argument(
        "--since-hours",
        type=float,
        default=24,
        help="Only plan skills changed within this many hours. Use 0 to disable.",
    )
    publish_parser.add_argument(
        "--include-unchanged",
        action="store_true",
        help="Include unchanged skills in the publish plan.",
    )
    publish_parser.add_argument(
        "--output",
        default=".skill-sync-governor/reports",
        help="Directory for JSON and markdown plans.",
    )
    publish_parser.add_argument("--no-write", action="store_true")
    publish_parser.set_defaults(func=publish_plan)

    pull_parser = subparsers.add_parser(
        "pull-plan", help="compare repo skills with local skills without overwriting"
    )
    pull_parser.add_argument(
        "--repo-skill-root",
        action="append",
        default=[],
        help="Skill root inside the repository. Repeat for multiple roots.",
    )
    pull_parser.add_argument(
        "--local-skill-root",
        action="append",
        default=[],
        help="Local skill root to compare against. Repeat for multiple roots.",
    )
    pull_parser.add_argument(
        "--local-change-window-hours",
        type=float,
        default=24,
        help="Treat differing local skills changed within this window as conflicts.",
    )
    pull_parser.add_argument(
        "--output",
        default=".skill-sync-governor/reports",
        help="Directory for JSON and markdown plans.",
    )
    pull_parser.add_argument("--no-write", action="store_true")
    pull_parser.set_defaults(func=pull_plan)

    args = parser.parse_args(argv)
    if hasattr(args, "skills_root") and not args.skills_root:
        args.skills_root = [
            os.path.expanduser("~/.codex/skills"),
            os.path.expanduser("~/.claude/skills"),
        ]
    if getattr(args, "since_hours", None) == 0:
        args.since_hours = None
    if hasattr(args, "repo_skill_root") and not args.repo_skill_root:
        args.repo_skill_root = ["skills/public-starter", "skills/private-workflow"]
    if hasattr(args, "local_skill_root") and not args.local_skill_root:
        args.local_skill_root = [os.path.expanduser("~/.codex/skills")]
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
