---
title: Employee Ratings — RAHBAR Exclusion
tags: [users, kpi, ratings, leaderboard, backend]
date: 2026-07-29
status: implemented
---

# Employee Ratings — RAHBAR Exclusion

**Commit:** ba5218d (feat(users,kpi): exclude RAHBAR (level 1) from employee ratings)

## Overview

Leadership users at seniority level 1 (RAHBAR / rahbar) are excluded from all employee performance ratings across three surfaces:

1. **Leaderboard** (`/users/leaderboard`) — RAHBAR never appear in ranked list
2. **Department comparison** (performance profile) — RAHBAR get no rank/percentile
3. **KPI exports** (`/reports/kpi`) — RAHBAR omitted from per-employee KPI reports

## Rationale

RAHBAR (level 1) is leadership, not an individual contributor. Including them in employee ratings causes two problems:

- **Rank inflation:** Leadership typically has high scores (delegation bias) and shifts subordinate ranks downward
- **Department average bias:** A leader's score inflates the department average, making peer comparisons misleading

Matching convention in [[Backend.md#RBAC]] where `owner.level <= 1` treats level 1 as the rahbar band.

## Implementation

### Files changed

- `backend/app/domains/users/api.py`
  - Added `_RATING_MIN_LEVEL = 1` constant at module scope
  - Filter in `leaderboard()`: `User.level > _RATING_MIN_LEVEL`
  - Filter in `_build_performance()`: exclude level-1 users from peer set

- `backend/app/domains/reports/kpi.py`
  - Added `_RATING_MIN_LEVEL = 1` constant (duplicated deliberately to avoid layering inversion)
  - Filter in `_aggregate_window()`: both assignment query and blocker-count query exclude level-1

## Verification Status

- Syntax validation: ✅ (ast.parse)
- Test suite: ⚠️ Not run (syntax-only validation)
- Database behavior: ⚠️ Unconfirmed (syntax-only, no live test)

## Related notes

- [[Backend.md]] — domain structure and RBAC
- [[RBAC — Dynamic Permissions Plan.md]] — user levels and role hierarchy
