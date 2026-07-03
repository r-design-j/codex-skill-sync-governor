# Skill Sync Policy

## Goal

Use GitHub as the source of truth for portable skill folders while keeping each
device protected from unsafe automatic overwrite.

## Recommended Repository Layouts

For a standalone public skill repository:

```text
codex-skill-sync-governor/
  README.md
  skill-sync-governor/
    SKILL.md
    agents/
    references/
    scripts/
```

For a personal multi-skill collection:

```text
codex-skill-collection/
  collection.yml
  skills/
    public-starter/
    private-workflow/
    local-only/
  policies/
    sync-policy.md
  reports/
    .gitkeep
```

Do not commit generated reports by default. Keep reports local unless the user
wants an audit trail in a private repository.

## Scheduled Review Flow

On the primary device, run a scheduled review at the user's chosen time:

1. Scan skill roots for files changed in the last day.
2. Validate every changed skill has `SKILL.md`, YAML frontmatter, `name`, and
   `description`.
3. Run secret and private-surface checks.
4. Generate a markdown review with:
   - changed skills
   - validation failures
   - secret/private hits
   - recommended publish group
   - blocked items
5. If clean and execution is approved, commit to a branch.
6. Prefer opening a PR for review. Direct push to `main` is allowed only for
   explicitly trusted private repos.

Default command:

```bash
python3 skill-sync-governor/scripts/skill_sync_governor.py publish-plan \
  --skills-root ~/.codex/skills \
  --skills-root ~/.claude/skills \
  --repo . \
  --since-hours 24 \
  --output .skill-sync-governor/reports
```

## Device Pull Flow

On a secondary device:

1. Fetch the repository.
2. Compare repo skill folders against local skill roots.
3. If local files changed, stop and report a conflict.
4. Back up the target skill folder.
5. Apply only approved updates.
6. Run validation after install.
7. Keep a receipt with old checksum, new checksum, and timestamp.

Default command:

```bash
python3 skill-sync-governor/scripts/skill_sync_governor.py pull-plan \
  --repo-skill-root skill-sync-governor \
  --local-skill-root ~/.codex/skills \
  --output .skill-sync-governor/reports
```

## Visibility Rules

Use `public-starter` for portable skills with no internal URLs, proprietary
governance, or authenticated workflow assumptions.

Use `private-workflow` for skills that depend on company services, Feishu,
Figma files, internal components, or private governance.

Use `local-only` for experimental skills, generated evidence, and machine-bound
adapters.

## Conflict Policy

Fail closed on conflicts:

- do not auto-merge two changed `SKILL.md` files
- do not overwrite scripts with local edits
- do not resolve visibility changes silently
- write a conflict report and ask the user

## Minimum Publish Gate

Publish only when all are true:

- frontmatter validation passes
- secret scan has no unresolved hits
- local absolute paths are removed or documented
- generated evidence and caches are excluded
- visibility group is explicit
- changed files are reviewed in a diff
