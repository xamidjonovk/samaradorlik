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
- Brainstorming/planning output goes into bd as an epic + tasks,
  not into docs/superpowers/specs/\*.md.
- Run `bd prime` for detailed command reference and session close protocol
- Use `bd remember` for persistent knowledge — do NOT use MEMORY.md files

## Session Completion

**When ending a work session**, you MUST complete ALL steps below. Work is NOT complete until `git push` succeeds.

**MANDATORY WORKFLOW:**

1. **File issues for remaining work** - Create issues for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **Update `./docs/`** - MANDATORY before closing/pushing. Create or update the relevant Obsidian note for every completed task. No push without docs updated.
5. **PUSH TO REMOTE** - This is MANDATORY:
   ```bash
   git pull --rebase
   bd dolt push
   git push
   git status  # MUST show "up to date with origin"
   ```
6. **Clean up** - Clear stashes, prune remote branches
7. **Verify** - All changes committed AND pushed
8. **Hand off** - Provide context for next session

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

## Knowledge Base (Obsidian Vault)

Project knowledge base lives in `./docs/` as Obsidian Flavored Markdown.

**When to read:** Before starting any feature — check `./docs/` for existing design notes, decisions, architecture docs relevant to the task.

**When to write:** After planning a new feature, making an architecture decision, or completing a phase — create or update a note in `./docs/`.

**Format rules:**

- Use Obsidian frontmatter (`title`, `tags`, `date`, `status`)
- Link related notes with wikilinks `[[Note Name]]`
- Use callouts for warnings/decisions: `> [!warning]`, `> [!success]`, `> [!note]`
- Use Mermaid for flow diagrams

**Current notes:**

- `Audio System — Plan.md` — audio pipeline architecture, stack decisions, zero data loss pattern
- `Audio System — Tasks.md` — all 27 bd tasks across 4 phases with outcomes
- `Audio System — Phase 1 Status.md` — what shipped, BD↔code map, gotchas
- `Audio System — Docker Services.md` — services, env vars, topics, buckets, volumes
- `Audio System — Operations.md` — bring-up runbook, troubleshooting matrix, reset commands
- `Users — Role Description.md` — two owned description columns, ownership rules, AI injection points

## Conventions & Patterns

- Backend logic in `backend/app/domains/<modules>`
- Front End in `frontend` in nextjs framework
- Mobile version in `platform` with Kotlin

## Quick Memo

### `DAY_REPORT` trigger

When the user types **`DAY_REPORT`**, generate a daily report for that day (today by default, unless the user specifies a date) and save it to `./day_by_day/{YYYY-MM-DD}.txt`.

**Source of truth:** that day's `git log` commits + relevant `bd` closed/updated issues.

**Language:** Uzbek (latin).

**Format (template):**

```
Sana: {YYYY-MM-DD}
Kunlik hisobot

{ Summirize what have been done and summiraize in pure humman readable language in Uzbek }

Bajarilgan ishlar:
{ module | example: On dashboard } - { Describe from todays tasks that relevant on module  }

**Rules:**

- One file per day, overwrite if exists.
- Act as a developer that report daily works on development
```

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:

- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
