---
name: skill-sync-governor
description: Govern Codex skill synchronization across multiple devices through GitHub. Use when the user wants to inventory local skills, review daily skill changes, prepare a safe sync plan, publish skill changes to a repository, pull approved skill updates onto another device, or design a scheduled skill-sync workflow with validation, secret scanning, conflict handling, and rollback.
---

# Skill Sync Governor

## Overview

Use this skill to keep Codex skill folders consistent across multiple devices
without turning one device's half-finished edits into every other device's
broken setup.

Default to review-first behavior. Generate evidence and a sync plan before any
GitHub write, local overwrite, or scheduled automation. Treat the bundled
scanner as the source of operational evidence.

## Operating Modes

Choose the narrowest mode that satisfies the request:

1. `inventory`: list skill folders, canonical paths, sizes, and dependencies.
2. `daily-review`: identify skill files changed in the selected time window and
   generate a report.
3. `publish-plan`: decide what should be committed, what must stay private, and
   what is blocked by validation or secret risk.
4. `pull-plan`: compare a target repo checkout with local skill folders and
   plan updates without overwriting local edits.
5. `execute`: commit, push, pull, or install only after explicit user approval.

## Core Workflow

1. Confirm scope:
   - skill roots, usually `~/.codex/skills` and optionally `~/.claude/skills`
   - GitHub repository checkout or remote target
   - visibility boundary: public, private, or local-only
   - whether execution is allowed or report-only
2. Run the local scanner:
   - use `scripts/skill_sync_governor.py review`
   - include all relevant skill roots
   - write reports into a workspace-local evidence directory
3. Inspect the report:
   - validation failures block publish
   - secret or private-surface hits block public publish
   - modified skills with unknown ownership need human review
4. Prepare the GitHub action:
   - prefer branch or pull request for cross-device sync changes
   - push to `main` only when the user explicitly wants direct sync
   - do not upload generated evidence, logs, caches, screenshots, or runtime state
5. For other devices:
   - fetch the approved branch or release
   - compare before applying
   - back up local skill folders before overwrite
   - report any conflict instead of resolving silently

## Safety Rules

- Never sync `.env`, logs, caches, screenshots, local evidence folders, or
  hidden runtime state.
- Never treat a local path, Feishu URL, Figma file key, token, or cookie hit as
  safe for public release without review.
- Never overwrite local skill edits on another device without a backup and a
  visible diff.
- Keep public skills portable. Replace machine-specific paths with `~` or
  documented environment variables.
- Keep private workflows private when they contain company-specific operations,
  proprietary governance, local-only assumptions, or authenticated service
  assumptions.
- When a skill has a readiness label, preserve the original boundary. Do not
  promote a probe, draft, or partial workflow to a production-ready claim.

## Scanner

Use the bundled scanner for deterministic review.

Daily review:

```bash
python3 scripts/skill_sync_governor.py review \
  --skills-root ~/.codex/skills \
  --skills-root ~/.claude/skills \
  --repo . \
  --since-hours 24 \
  --output .skill-sync-governor/reports
```

Publish plan:

```bash
python3 scripts/skill_sync_governor.py publish-plan \
  --skills-root ~/.codex/skills \
  --skills-root ~/.claude/skills \
  --repo . \
  --since-hours 24 \
  --output .skill-sync-governor/reports
```

Pull plan on another device:

```bash
python3 scripts/skill_sync_governor.py pull-plan \
  --repo-skill-root skill-sync-governor \
  --local-skill-root ~/.codex/skills \
  --output .skill-sync-governor/reports
```

The scanner writes JSON and Markdown reports such as:

- `skill-sync-review-<timestamp>.json`
- `skill-sync-review-<timestamp>.md`
- `skill-sync-publish-plan-<timestamp>.json`
- `skill-sync-publish-plan-<timestamp>.md`
- `skill-sync-pull-plan-<timestamp>.json`
- `skill-sync-pull-plan-<timestamp>.md`

Use `--no-write` to print the JSON report to stdout only.

## Reference

Read `references/sync-policy.md` when designing repository layout, midnight
automation, branch policy, pull behavior, or rollback behavior.
