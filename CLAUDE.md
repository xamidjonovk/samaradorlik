# Project Instructions for AI Agents

This file provides instructions and context for AI coding agents working on this project.

<!-- BEGIN BEADS INTEGRATION v:1 profile:minimal hash:ca08a54f -->

## Beads Issue Tracker

This project uses **bd (beads)** for issue tracking. Run `bd prime` to see full workflow context and commands.

### Quick Reference

```bash
bd ready              # Find available work
bd show <id>          # View issue details
bd update <id> --claim  # Claim work
bd close <id>         # Complete work
```

### Rules

- Use `bd` for ALL task tracking — do NOT use TodoWrite, TaskCreate, or markdown TODO lists
- Run `bd prime` for detailed command reference and session close protocol
- Use `bd remember` for persistent knowledge — do NOT use MEMORY.md files

## Session Completion

**When ending a work session**, you MUST complete ALL steps below. Work is NOT complete until `git push` succeeds.

**MANDATORY WORKFLOW:**

1. **File issues for remaining work** - Create issues for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **PUSH TO REMOTE** - This is MANDATORY:
   ```bash
   git pull --rebase
   bd dolt push
   git push
   git status  # MUST show "up to date with origin"
   ```
5. **Clean up** - Clear stashes, prune remote branches
6. **Verify** - All changes committed AND pushed
7. **Hand off** - Provide context for next session

**CRITICAL RULES:**

- Work is NOT complete until `git push` succeeds
- NEVER stop before pushing - that leaves work stranded locally
- NEVER say "ready to push when you are" - YOU must push
- If push fails, resolve and retry until it succeeds
<!-- END BEADS INTEGRATION -->

## Build & Test

_Add your build and test commands here_

```bash
# Example:
# npm install
# npm test
```

## Architecture Overview

### Government task management system for hokimiyat efficiency tracking:

- Task lifecycle management
- Deadline control
- Employee performance analytics
- Real-time monitoring dashboard
- Task flow by role

### Core Modules

- Task Management (CRUD + assignment)
- Deadline & Delay Tracking
- Blocker System
- Notification Engine
- Calendar & Planning
- Dashboard & Analytics
- Admin Panel

## Conventions & Patterns

## Quick Memo

### `DAY_REPORT` trigger

When the user types **`DAY_REPORT`**, generate a daily report for that day (today by default, unless the user specifies a date) and save it to `./day_by_day/{YYYY-MM-DD}.txt`.

**Source of truth:** that day's `git log` commits + relevant `bd` closed/updated issues.

**Language:** Uzbek (latin).

**Format (template):**

```
Sana: {YYYY-MM-DD}
Kunlik hisobot

{Section by area — Backend, Frontend, Mobile, Native Android, Admin, Infra, etc.}:
- {Short description per commit, grouped by feature/area, in Uzbek}.

Beads (yopilgan masalalar bilan bog‘liq):
- {projects-XXX: short note} — only if closed that day.

Jami: {N} commit ({one-line theme of the day}).
```

**Rules:**

- One file per day, overwrite if exists.
- Group commits by area/feature, not chronologically.
- Keep each line concise; preserve issue IDs (`projects-XXX`) and phase tags (e.g. `P1.4`) verbatim.
- Skip merge/chore commits unless they carry real substance.
