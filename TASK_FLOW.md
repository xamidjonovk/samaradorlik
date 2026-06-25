# TASK FLOW — Hokimiyat Task Management System

## 1. Core Principles

- **Creator (Rahbar)** = final authority
- **Main Executor** = controls completion
- **Executors** = independent progress
- System uses:
  - Global Task State
  - Per-Executor State
  - Parallel Flags (sub-states)

---

## 2. State Model

### 2.1 Global Task States

```
CREATED
ASSIGNED
IN_PROGRESS
IN_REVIEW
COMPLETED
CANCELLED
ARCHIVED
```

### 2.2 Sub-State Flags (Non-blocking)

```
DELAYED
BLOCKED
ESCALATED
```

Example:

```
IN_PROGRESS + BLOCKED
IN_REVIEW + DELAYED
```

### 2.3 Per-Executor States

```
ASSIGNED
IN_PROGRESS
BLOCKED
DONE
```

---

## 3. Core State Flow

```
CREATED → ASSIGNED → IN_PROGRESS → IN_REVIEW → COMPLETED → ARCHIVED
```

---

## 4. Role-Based Transition Authority

| Transition              | Allowed Role              |
| ----------------------- | ------------------------- |
| CREATED → ASSIGNED      | Creator                   |
| ASSIGNED → IN_PROGRESS  | Executor                  |
| IN_PROGRESS → IN_REVIEW | Executor                  |
| IN_REVIEW → COMPLETED   | Creator ONLY              |
| ANY → CANCELLED         | Rahbar / Bo‘lim boshlig‘i |
| COMPLETED → ARCHIVED    | System/Admin              |

---

## 5. Multi-Executor Logic

- Each executor has independent state
- One **Main Executor** exists

### Rules:

- Task can move to `IN_REVIEW` only if:

  ```
  ALL executors = DONE
  ```

- Global state calculation:
  ```
  IF any executor BLOCKED → BLOCKED flag
  IF any executor IN_PROGRESS → IN_PROGRESS
  IF all executors DONE → allow IN_REVIEW
  ```

---

## 6. Blocker System

### Types

- Manual (executor created)
- Automatic (subtask deadline expired)

### Behavior

When blocker created:

```
→ add BLOCKED flag with comment
→ pause deadline
→ notify creator + chain members
```

When resolved:

```
→ remove BLOCKED flag with comment
→ resume deadline
→ state = IN_PROGRESS
→ notify executor + chain members
```

### Important Rules

- Multiple blockers allowed
- Executor may continue work
- BLOCKED flag remains until resolved by manager

---

## 7. Deadline Engine

### On Deadline Expiry

```
→ add DELAYED flag
→ notify all
→ require:
   - reason
   - new deadline request
```

### Special Cases

- IN_REVIEW + expired:
  - stays IN_REVIEW
  - adds DELAYED flag

- BLOCKED:
  - deadline paused
  - resumes after resolution

---

## 8. Reassignment Logic

When reassigned:

```
→ keep full history
→ new executor state = IN_PROGRESS
→ notify executor
```

If task in review:

```
→ reset to IN_PROGRESS
```

### Executor Removal

- Executor cannot reject directly
- Can request removal (irrelevant)
- Creator approves → executor removed

---

## 9. Review & Approval System

### Flow

```
Executor → IN_REVIEW → Approval Chain → COMPLETED
```

### Rules

- Multi-level approval (bottom → top)
- Partial approvals allowed
- Final decision = Rahbar

### Rejection

```
→ system moves task back to IN_PROGRESS
→ notification sent to all levels
```

---

## 10. Escalation System

### Trigger

```
IF delay exceeds threshold
→ escalate level
```

### Hierarchy

```
Executor → Bo‘lim boshlig‘i → Rahbar
```

### Penalty

```
Repeated delays:
→ lock new assignments
→ require manual unlock
```

---

## 11. Dependency (BT Tasks)

### Rules

- If parent not completed:

```
→ child = LOCKED
```

- If parent cancelled:

```
→ auto cancel children
→ notify
```

- No automatic deadline shifting

---

## 12. Cancellation

- Allowed by: Rahbar / Bo‘lim boshlig‘i
- Affects performance scoring
- Keeps full audit log

### Difference

- CANCELLED = no longer needed
- ARCHIVED = completed and stored

---

## 13. Scoring System

| Case               | Result                     |
| ------------------ | -------------------------- |
| On-time completion | Positive score             |
| Delayed            | Penalty                    |
| Valid blocker      | Neutral                    |
| Reassignment       | No penalty transfer        |
| Cancelled          | Tracked (negative/neutral) |

---

## 14. AI Agent Rules

### Risk Detection

```
IF deadline < 24h AND not IN_REVIEW
→ mark HIGH RISK
```

### Hidden Blocker Detection

```
IF no activity for defined time
→ suggest blocker
```

### Reassignment Suggestion

```
IF overload OR repeated delays
→ suggest reassignment
```

### Task Prioritization

Sort by:

1. Deadline proximity
2. Escalation level
3. Priority

---

## 15. System Rules (Summary)

- Deadline does NOT override state (only adds flag)
- Blocker pauses deadline
- Only Creator can complete task
- Main Executor controls final submission
- All actions are logged (audit log)

---

## 16. Minimal JSON Logic (for AI/Backend)

```json
{
  "states": [
    "CREATED",
    "ASSIGNED",
    "IN_PROGRESS",
    "IN_REVIEW",
    "COMPLETED",
    "CANCELLED",
    "ARCHIVED"
  ],
  "flags": ["DELAYED", "BLOCKED", "ESCALATED"],
  "rules": {
    "deadline_passed": {
      "add_flag": "DELAYED",
      "require": ["reason", "new_deadline"]
    },
    "blocker_created": {
      "add_flag": "BLOCKED",
      "pause_deadline": true
    },
    "all_done": {
      "allow_transition": "IN_REVIEW"
    }
  }
}
```

---

**END OF TASK FLOW SPEC**
