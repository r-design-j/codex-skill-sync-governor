# Launch Copy

## Short Post

I built a small Codex skill for people who use Codex on multiple machines:
Skill Sync Governor.

It reviews local skill changes, scans for secrets/private paths, classifies
what is safe to publish, and compares repo skills against another device before
anything gets overwritten.

The key idea: review first, sync second.

https://github.com/r-design-j/codex-skill-sync-governor

## Longer Post

I keep running into the same problem: my Codex skills evolve on one computer,
but my other machines slowly drift out of date.

Blind file sync felt risky because skills are not passive notes. They are agent
behavior: instructions, scripts, workflows, and sometimes private operational
assumptions.

So I made Skill Sync Governor, a review-first Codex skill that:

- inventories local skills
- reviews daily changes
- scans for common secrets and private surfaces
- separates public, private, blocked, and local-only skills
- creates publish and pull plans before anything is copied
- flags recent local edits as conflicts instead of overwriting them

It is early, but already useful if you run Codex across multiple devices.

Repo: https://github.com/r-design-j/codex-skill-sync-governor

## Chinese Post

我做了一个给多设备 Codex 用户用的小 Skill：Skill Sync Governor。

它解决的问题很简单：一台电脑上的 Skill 改了，其他电脑经常跟不上；但直接同步又很危险，因为 Skill 不是普通文档，而是会影响 Agent 行为的指令、脚本和流程。

所以这个 Skill 的思路是：先复盘，再同步。

它可以：

- 盘点本地 Skill
- 复盘最近一天哪些 Skill 改了
- 扫常见 secret 和私有路径
- 判断哪些适合公开、哪些应该私有、哪些要阻断
- 在另一台设备更新前先做 pull plan
- 遇到本地最近改动时停止覆盖

如果你也在多台电脑上用 Codex，可能会有用。

https://github.com/r-design-j/codex-skill-sync-governor

## GitHub Description

Review-first Codex skill sync across multiple devices with validation, secret
scanning, publish plans, pull plans, and conflict-safe updates.

## Topics

codex, skills, sync, automation, github, multi-device, agent-tools, workflow
