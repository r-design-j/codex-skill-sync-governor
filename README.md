# Codex Skill Sync Governor

A review-first Codex skill for people who use more than one machine and do not
want their skills to drift.

If you maintain personal Codex skills across a laptop, desktop, work machine, or
cloud dev box, the hard part is not copying files. The hard part is knowing
which skill changed, whether it is safe to publish, whether it contains private
surface area, and whether another machine has local edits that should not be
overwritten.

`skill-sync-governor` turns that into an explicit workflow:

- inventory local skill folders
- review daily skill changes
- detect missing `SKILL.md` metadata
- scan for common secrets and private surfaces
- classify skills as public, private, blocked, or local-only
- compare a repo copy against another device before install or update
- generate JSON and Markdown evidence before any write

The bias is deliberate: review first, sync second.

## Who It Is For

- People running Codex on multiple computers
- Builders who keep custom skills in `~/.codex/skills`
- Teams that want a light governance step before sharing skills
- Anyone who has accidentally copied half-finished automation to another setup

## Quick Install

From Codex, ask:

```text
Use skill-installer to install https://github.com/r-design-j/codex-skill-sync-governor/tree/main/skill-sync-governor
```

Manual install:

```bash
git clone https://github.com/r-design-j/codex-skill-sync-governor.git
mkdir -p ~/.codex/skills
cp -R codex-skill-sync-governor/skill-sync-governor ~/.codex/skills/
```

Restart Codex after installing a new skill.

## Quick Start

Review local skills changed in the last 24 hours:

```bash
python3 skill-sync-governor/scripts/skill_sync_governor.py review \
  --skills-root ~/.codex/skills \
  --repo . \
  --since-hours 24 \
  --output .skill-sync-governor/reports
```

Prepare a publish plan:

```bash
python3 skill-sync-governor/scripts/skill_sync_governor.py publish-plan \
  --skills-root ~/.codex/skills \
  --repo . \
  --since-hours 24 \
  --output .skill-sync-governor/reports
```

Compare a repo skill against a local machine before applying updates:

```bash
python3 skill-sync-governor/scripts/skill_sync_governor.py pull-plan \
  --repo-skill-root skill-sync-governor \
  --local-skill-root ~/.codex/skills \
  --output .skill-sync-governor/reports
```

Use `--no-write` to print JSON to stdout instead of creating report files.

## Example Verdicts

The scanner produces machine-readable and human-readable output. Common statuses
include:

- `public-starter`: portable enough to publish after diff review
- `private-workflow`: useful but likely tied to private services or local paths
- `blocked`: validation or secret risk must be resolved first
- `install-candidate`: present in the repo but not installed locally
- `conflict-local-recent`: local copy changed recently; do not overwrite

## What It Does Not Do Yet

This is not a blind auto-sync daemon.

It does not overwrite local skills by default. It does not push to GitHub by
default. It does not resolve conflicts silently. Those choices are intentional:
skills are executable agent behavior, so a bad sync can damage real workflows.

## Suggested Workflow

1. Keep a GitHub repo for approved skill folders.
2. Run `publish-plan` on the primary machine each day.
3. Review blocked/private hits before committing.
4. Pull the repo on secondary machines.
5. Run `pull-plan` before copying any skill locally.
6. Back up local skills before applying updates.

## Why This Exists

Personal agent setups are becoming real operating systems. Skills, prompts,
scripts, policies, and adapters change every day. Without a review layer,
multi-device productivity quietly decays: one machine has the latest workflow,
another has last week's behavior, and a third has a broken experiment.

This skill is a small guardrail for that problem.

If this saves you from one messy cross-device sync, a star helps me know it is
worth improving.

## License

MIT
