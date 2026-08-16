from enum import Enum
from functools import wraps
from typing import Set
from fastapi import HTTPException, status


class Role(str, Enum):
    SUPER_ADMIN = "super_admin"
    RAHBAR = "rahbar"           # Hokim / Deputy
    BOLIM_BOSHLIGHI = "bolim_boshlighi"  # Department Head
    REVIEWER = "reviewer"       # AI candidate reviewer (post-meeting audit role)
    XODIM = "xodim"             # Employee / Executor
    KUZATUVCHI = "kuzatuvchi"   # Observer (read-only)


# Role hierarchy: higher index = more permissions
ROLE_HIERARCHY = [
    Role.KUZATUVCHI,
    Role.XODIM,
    Role.REVIEWER,
    Role.BOLIM_BOSHLIGHI,
    Role.RAHBAR,
    Role.SUPER_ADMIN,
]


class Permission(str, Enum):
    # AI Hokimlik — evidence-backed council, simulation and governed actions
    AI_COMMAND_VIEW = "ai_command:view"
    AI_COMMAND_CREATE_CASE = "ai_command:create_case"
    AI_COMMAND_RUN_COUNCIL = "ai_command:run_council"
    AI_COMMAND_VIEW_EVIDENCE = "ai_command:view_evidence"
    AI_COMMAND_SIMULATE = "ai_command:simulate"
    AI_COMMAND_PROPOSE_ACTION = "ai_command:propose_action"
    AI_COMMAND_APPROVE_ACTION = "ai_command:approve_action"
    AI_COMMAND_EXECUTE_ACTION = "ai_command:execute_action"
    AI_COMMAND_MANAGE_MISSION = "ai_command:manage_mission"
    AI_COMMAND_ADMIN = "ai_command:admin"

    # Muammoli vaziyatlar — adaptive 3–5 Whys and hierarchical routing
    PROBLEM_CREATE = "problem:create"
    PROBLEM_VIEW_OWN = "problem:view_own"
    PROBLEM_ANSWER_REQUEST = "problem:answer_request"
    PROBLEM_SUBMIT_TO_LEADER = "problem:submit_to_leader"
    PROBLEM_MESSAGE = "problem:message"
    PROBLEM_VIEW_LEADER_INBOX = "problem:view_leader_inbox"
    PROBLEM_TRIAGE = "problem:triage"
    PROBLEM_REMIND = "problem:remind"
    PROBLEM_ESCALATE = "problem:escalate"
    PROBLEM_ROUTE_TO_COUNCIL = "problem:route_to_council"
    PROBLEM_RESOLVE = "problem:resolve"
    PROBLEM_VIEW_RESTRICTED = "problem:view_restricted"
    PROBLEM_VIEW_RESTRICTED_IDENTITY = "problem:view_restricted_identity"

    # Tasks
    TASK_CREATE = "task:create"
    TASK_READ = "task:read"
    TASK_UPDATE = "task:update"
    TASK_DELETE = "task:delete"
    TASK_ASSIGN = "task:assign"
    TASK_REASSIGN = "task:reassign"         # only Rahbar / Bolim boshlighi
    TASK_APPROVE_DEADLINE = "task:approve_deadline"
    TASK_CANCEL = "task:cancel"             # cancel a task (Rahbar+)
    TASK_ADMIN_ASSIGN = "task:admin_assign" # override assignee as admin
    TASKFLOW_CONFIG = "taskflow:config"     # configure assignment-flow rules (SUPER_ADMIN)

    # Blockers
    BLOCKER_CREATE = "blocker:create"
    BLOCKER_RESOLVE = "blocker:resolve"

    # Reports
    REPORT_VIEW = "report:view"
    REPORT_EXPORT = "report:export"

    # Startups
    STARTUP_READ = "startup:read"
    STARTUP_CREATE = "startup:create"
    STARTUP_UPDATE = "startup:update"
    STARTUP_DELETE = "startup:delete"
    STARTUP_TRANSITION = "startup:transition"
    STARTUP_MANAGE_FILES = "startup:manage_files"
    STARTUP_MANAGE_MEMBERS = "startup:manage_members"

    # AI task candidate review
    CANDIDATE_READ = "candidate:read"
    CANDIDATE_APPROVE = "candidate:approve"
    CANDIDATE_REJECT = "candidate:reject"
    CANDIDATE_REASSIGN_AUDIO = "candidate:reassign_audio"

    # Recurrences
    RECURRENCE_ADMIN = "recurrence:admin"   # manage recurring task templates

    # Region analytics (Toshkent viloyati hududiy analitik platforma)
    REGION_VIEW = "region:view"             # view regional analytics dashboards

    # Virtual office (kotibiyat — ovozli kotib + dinamik virtual ofis)
    VIRTUAL_OFFICE_VIEW = "virtual_office:view"      # open virtual office + dept structure
    VIRTUAL_OFFICE_MANAGE = "virtual_office:manage"  # create tasks via voice/chat agent

    # Dashboard widgets
    DASHBOARD_REGION_MAP = "dashboard:region_map"  # interactive region map widget on the dashboard
    DASHBOARD_PRICE_TICKER = "dashboard:price_ticker"  # auto-scrolling narx (price) ticker board on the dashboard

    # Dashboardga fayllar (admin biriktirgan davriy Excel topshiriqlari)
    DASHBOARD_FILES_VIEW = "dashboard_files:view"  # own assigned items page + sidebar
    DASHBOARD_FILES_MANAGE = "dashboard_files:manage"  # create/assign items + categories

    # Org tree (tashkiliy daraxt — bo'lim → xodim → joriy ish hajmi)
    ORG_TREE_VIEW = "org_tree:view"  # view the org/department employee tree; default admin-only

    # Staff monitoring (xodimlar nazorati — bo'lim → rahbar → xodim faolligi)
    STAFF_VIEW = "staff:view"  # view staff activity heatmaps; default-deny, per-user grant only

    # Majlislar (rejalashtirilgan majlis — sana, ishtirokchilar, Telegram eslatma).
    # MAJLIS_CREATE is seeded to every role so today's "anyone can create"
    # behaviour is unchanged; the admin later narrows it without touching a
    # single endpoint (see majlis/service.assert_can_include).
    MAJLIS_CREATE = "majlis:create"      # create / edit own / cancel own
    MAJLIS_MANAGE = "majlis:manage"      # edit or delete someone else's meeting
    MAJLIS_VIEW_ALL = "majlis:view_all"  # see meetings you are not part of

    # Admin
    ADMIN_USERS = "admin:users"
    ADMIN_DEPARTMENTS = "admin:departments"
    ADMIN_SETTINGS = "admin:settings"
    ADMIN_AUDIT = "admin:audit"
    ADMIN_PERMISSIONS = "admin:permissions"
    ADMIN_FCM = "admin:fcm"                 # manage FCM push subscriptions
    ADMIN_TASKS = "admin:tasks"             # admin-level task management view


ROLE_PERMISSIONS: dict[Role, Set[Permission]] = {
    Role.KUZATUVCHI: {
        Permission.TASK_READ,
        Permission.REPORT_VIEW,
        Permission.REPORT_EXPORT,
        Permission.STARTUP_READ,
        Permission.REGION_VIEW,
        Permission.PROBLEM_VIEW_OWN,
    },
    Role.REVIEWER: {
        # Core review permissions
        Permission.CANDIDATE_READ,
        Permission.CANDIDATE_APPROVE,
        Permission.CANDIDATE_REJECT,
        Permission.CANDIDATE_REASSIGN_AUDIO,
        # Creating and reading tasks (approve mints a real Task row)
        Permission.TASK_CREATE,
        Permission.TASK_READ,
        Permission.PROBLEM_CREATE,
        Permission.PROBLEM_VIEW_OWN,
        Permission.PROBLEM_ANSWER_REQUEST,
        Permission.PROBLEM_SUBMIT_TO_LEADER,
        Permission.PROBLEM_MESSAGE,
    },
    Role.XODIM: {
        Permission.TASK_READ,
        Permission.TASK_UPDATE,
        Permission.BLOCKER_CREATE,
        Permission.REPORT_VIEW,
        Permission.STARTUP_READ,
        Permission.STARTUP_CREATE,
        Permission.STARTUP_UPDATE,
        Permission.STARTUP_TRANSITION,
        Permission.STARTUP_MANAGE_FILES,
        Permission.STARTUP_MANAGE_MEMBERS,
        Permission.REGION_VIEW,
        Permission.DASHBOARD_FILES_VIEW,
        Permission.PROBLEM_CREATE,
        Permission.PROBLEM_VIEW_OWN,
        Permission.PROBLEM_ANSWER_REQUEST,
        Permission.PROBLEM_SUBMIT_TO_LEADER,
        Permission.PROBLEM_MESSAGE,
        Permission.AI_COMMAND_VIEW,
        Permission.AI_COMMAND_CREATE_CASE,
        Permission.AI_COMMAND_RUN_COUNCIL,
        Permission.AI_COMMAND_VIEW_EVIDENCE,
        Permission.AI_COMMAND_SIMULATE,
        Permission.AI_COMMAND_PROPOSE_ACTION,
    },
    Role.BOLIM_BOSHLIGHI: {
        Permission.TASK_CREATE,
        Permission.TASK_READ,
        Permission.TASK_UPDATE,
        Permission.TASK_ASSIGN,
        Permission.TASK_REASSIGN,
        Permission.TASK_APPROVE_DEADLINE,
        Permission.TASK_CANCEL,
        Permission.BLOCKER_CREATE,
        Permission.BLOCKER_RESOLVE,
        Permission.REPORT_VIEW,
        Permission.REPORT_EXPORT,
        Permission.STARTUP_READ,
        Permission.STARTUP_CREATE,
        Permission.STARTUP_UPDATE,
        Permission.STARTUP_DELETE,
        Permission.STARTUP_TRANSITION,
        Permission.STARTUP_MANAGE_FILES,
        Permission.STARTUP_MANAGE_MEMBERS,
        Permission.REGION_VIEW,
        # Virtual office — department heads own a v-office over their members
        Permission.VIRTUAL_OFFICE_VIEW,
        Permission.VIRTUAL_OFFICE_MANAGE,
        Permission.DASHBOARD_FILES_VIEW,
        Permission.PROBLEM_CREATE,
        Permission.PROBLEM_VIEW_OWN,
        Permission.PROBLEM_ANSWER_REQUEST,
        Permission.PROBLEM_SUBMIT_TO_LEADER,
        Permission.PROBLEM_MESSAGE,
        Permission.PROBLEM_VIEW_LEADER_INBOX,
        Permission.PROBLEM_TRIAGE,
        Permission.PROBLEM_REMIND,
        Permission.PROBLEM_ESCALATE,
        Permission.PROBLEM_ROUTE_TO_COUNCIL,
        Permission.PROBLEM_RESOLVE,
        Permission.AI_COMMAND_VIEW,
        Permission.AI_COMMAND_CREATE_CASE,
        Permission.AI_COMMAND_RUN_COUNCIL,
        Permission.AI_COMMAND_VIEW_EVIDENCE,
        Permission.AI_COMMAND_SIMULATE,
        Permission.AI_COMMAND_PROPOSE_ACTION,
    },
    Role.RAHBAR: {
        Permission.TASK_CREATE,
        Permission.TASK_READ,
        Permission.TASK_UPDATE,
        Permission.TASK_DELETE,
        Permission.TASK_ASSIGN,
        Permission.TASK_REASSIGN,
        Permission.TASK_APPROVE_DEADLINE,
        Permission.TASK_CANCEL,
        Permission.TASK_ADMIN_ASSIGN,
        Permission.BLOCKER_CREATE,
        Permission.BLOCKER_RESOLVE,
        Permission.REPORT_VIEW,
        Permission.REPORT_EXPORT,
        Permission.RECURRENCE_ADMIN,
        Permission.ADMIN_USERS,
        Permission.ADMIN_DEPARTMENTS,
        Permission.ADMIN_AUDIT,
        Permission.ADMIN_TASKS,
        Permission.STARTUP_READ,
        Permission.STARTUP_CREATE,
        Permission.STARTUP_UPDATE,
        Permission.STARTUP_DELETE,
        Permission.STARTUP_TRANSITION,
        Permission.STARTUP_MANAGE_FILES,
        Permission.STARTUP_MANAGE_MEMBERS,
        # Candidate review access
        Permission.CANDIDATE_READ,
        Permission.CANDIDATE_APPROVE,
        Permission.CANDIDATE_REJECT,
        Permission.CANDIDATE_REASSIGN_AUDIO,
        # Region analytics
        Permission.REGION_VIEW,
        # Virtual office — Raxbar owns the top office over all level-2 heads
        Permission.VIRTUAL_OFFICE_VIEW,
        Permission.VIRTUAL_OFFICE_MANAGE,
        Permission.DASHBOARD_FILES_VIEW,
        Permission.AI_COMMAND_VIEW,
        Permission.AI_COMMAND_CREATE_CASE,
        Permission.AI_COMMAND_RUN_COUNCIL,
        Permission.AI_COMMAND_VIEW_EVIDENCE,
        Permission.AI_COMMAND_SIMULATE,
        Permission.AI_COMMAND_PROPOSE_ACTION,
        Permission.AI_COMMAND_APPROVE_ACTION,
        Permission.AI_COMMAND_MANAGE_MISSION,
        Permission.PROBLEM_CREATE,
        Permission.PROBLEM_VIEW_OWN,
        Permission.PROBLEM_ANSWER_REQUEST,
        Permission.PROBLEM_SUBMIT_TO_LEADER,
        Permission.PROBLEM_MESSAGE,
        Permission.PROBLEM_VIEW_LEADER_INBOX,
        Permission.PROBLEM_TRIAGE,
        Permission.PROBLEM_REMIND,
        Permission.PROBLEM_ESCALATE,
        Permission.PROBLEM_ROUTE_TO_COUNCIL,
        Permission.PROBLEM_RESOLVE,
        Permission.PROBLEM_VIEW_RESTRICTED,
    },
    Role.SUPER_ADMIN: set(Permission),  # all permissions (includes ADMIN_PERMISSIONS)
}


def has_permission(role: Role, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())


def require_permission(permission: Permission):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            current_user = kwargs.get("current_user")
            if not current_user:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
            if not has_permission(current_user.role, permission):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission denied: {permission}",
                )
            return await func(*args, **kwargs)
        return wrapper
    return decorator


def require_roles(*roles: Role):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            current_user = kwargs.get("current_user")
            if not current_user or current_user.role not in roles:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
            return await func(*args, **kwargs)
        return wrapper
    return decorator
