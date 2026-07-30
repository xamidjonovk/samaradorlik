"use client";
import { useMemo, useState } from "react";
import { useQuery, keepPreviousData } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { tasksApi, usersApi, departmentsApi } from "@hokimiyat/shared/api";
import { CreateTaskForm } from "@/components/tasks/CreateTaskForm";
import { TaskDrawer } from "@/components/tasks/TaskDrawer";
import type { Task, TaskStatus, TaskPriority, User, Department } from "@hokimiyat/shared/types";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { MobileFilterBar } from "@/components/ui/mobile-filter-bar";
import { useDebounce } from "@/hooks/use-debounce";
import { useCommentSeen } from "@/hooks/use-comment-seen";
import { FLAG_CLASS, FLAG_LABEL, STATUS_CLASS, STATUS_LABEL } from "@/lib/taskStatus";
import { formatUzDate } from "@/lib/businessCalendar";
import { useAuthStore } from "@/store/authStore";

// projects-wtrk: classify a task relative to the current user.
//   inbound  → I'm an assignee (someone delegated to me)
//   outgoing → I'm the creator and not an assignee (I delegated to someone)
//   self     → I'm both creator and assignee (rare)
//   none     → I'm neither (admin/observer view)
type TaskDirection = "inbound" | "outgoing" | "self" | "none";

function taskDirection(task: Task, userId: string | undefined): TaskDirection {
  if (!userId) return "none";
  const isAssignee = task.assignees.some((a) => a.user_id === userId);
  const isCreator = task.creator_id === userId;
  if (isAssignee && isCreator) return "self";
  if (isAssignee) return "inbound";
  if (isCreator) return "outgoing";
  return "none";
}

// TASK_FLOW.md §2.1 + §11 + §12 — full status picker including LOCKED + CANCELLED.
const STATUS_OPTIONS: { value: TaskStatus; label: string }[] = [
  { value: "created", label: STATUS_LABEL.created },
  { value: "locked", label: STATUS_LABEL.locked },
  { value: "assigned", label: STATUS_LABEL.assigned },
  { value: "in_progress", label: STATUS_LABEL.in_progress },
  { value: "in_review", label: STATUS_LABEL.in_review },
  { value: "completed", label: STATUS_LABEL.completed },
  { value: "cancelled", label: STATUS_LABEL.cancelled },
  { value: "archived", label: STATUS_LABEL.archived },
];

const PRIORITY_OPTIONS: { value: TaskPriority; label: string }[] = [
  { value: "high", label: "Yuqori" },
  { value: "medium", label: "O'rta" },
  { value: "low", label: "Past" },
];

const PRIORITY_CLASS: Record<TaskPriority, string> = {
  high: "bg-destructive/15 text-destructive hover:bg-destructive/15",
  medium: "bg-yellow-100 text-yellow-700 hover:bg-yellow-100",
  low: "bg-emerald-100 text-emerald-700 hover:bg-emerald-100",
};

const PRIORITY_LABEL: Record<TaskPriority, string> = {
  high: "Yuqori",
  medium: "O'rta",
  low: "Past",
};

const PRIORITY_ORDER: Record<TaskPriority, number> = { high: 0, medium: 1, low: 2 };

// Kechikkan topshiriqlar alohida bo'limda turadi — oddiy ro'yxatda ko'rinmaydi.
// DELAYED bayrog'i hech qachon o'chirilmaydi (backend faqat qo'yadi, tozalamaydi:
// app/domains/tasks/flags.py), shuning uchun topshiriq bajarilgandan keyin ham
// shu bo'limda qoladi — faqat "Bajarilmagan" dan "Bajarilgan" ga o'tadi.
function isDelayedTask(task: Task): boolean {
  return (task.active_flags ?? []).includes("delayed");
}

// "Bajarilgan" = yakunlangan yoki arxivlangan. Bekor qilingani bajarilgan emas,
// shuning uchun u "Bajarilmagan" tomonda qoladi.
function isDoneTask(task: Task): boolean {
  return task.status === "completed" || task.status === "archived";
}

function isTerminalTask(task: Task): boolean {
  return isDoneTask(task) || task.status === "cancelled";
}

function isOverdueTask(task: Task): boolean {
  return !!task.deadline && new Date(task.deadline) < new Date() && !isTerminalTask(task);
}

type SortKey = "title" | "status" | "priority" | "deadline" | "created_at";
type SortDir = "asc" | "desc";

const ALL = "__all__";
const PAGE_SIZE = 50;

interface TasksResponse {
  total: number;
  page: number;
  page_size: number;
  items: Task[];
}

export default function TasksPage() {
  const me = useAuthStore((s) => s.user);
  const [status, setStatus] = useState<string>(ALL);
  const [priority, setPriority] = useState<string>(ALL);
  const [department, setDepartment] = useState<string>(ALL);
  const [assignee, setAssignee] = useState<string>(ALL);
  const [tag, setTag] = useState<string>("");
  const [deadlineFrom, setDeadlineFrom] = useState<string>("");
  const [deadlineTo, setDeadlineTo] = useState<string>("");
  const [searchRaw, setSearchRaw] = useState<string>("");
  const search = useDebounce(searchRaw, 250);

  const [page, setPage] = useState(1);
  const [sortKey, setSortKey] = useState<SortKey>("deadline");
  const [sortDir, setSortDir] = useState<SortDir>("asc");
  const [openTaskId, setOpenTaskId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  // Kechikkanlar bo'limi — ochiq holatda boshlanadi, aks holda topshiriqlar
  // yo'qolgandek ko'rinadi.
  const [delayedOpen, setDelayedOpen] = useState(true);
  const { hasUnread, markSeen } = useCommentSeen();

  // projects-raq5: opening a task drawer clears its unread-comment indicator —
  // mark seen at the row's currently-known last_comment_at so any newer comments
  // arriving via WS still surface as unread.
  function openTask(task: Task) {
    if (task.last_comment_at) markSeen(task.id, task.last_comment_at);
    setOpenTaskId(task.id);
  }

  const { data: users } = useQuery({
    queryKey: ["users"],
    queryFn: () => usersApi.list({ is_active: true }).then((r) => r.data as User[]),
  });

  const { data: departments } = useQuery({
    queryKey: ["departments"],
    queryFn: () => departmentsApi.list().then((r) => r.data as Department[]),
  });

  const serverParams = useMemo(() => {
    const p: Record<string, unknown> = { page, page_size: PAGE_SIZE };
    if (status !== ALL) p.status = status;
    if (department !== ALL) p.department_id = department;
    if (assignee !== ALL) p.assignee_id = assignee;
    if (search.trim()) p.search = search.trim();
    return p;
  }, [page, status, department, assignee, search]);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["tasks", "list", serverParams],
    queryFn: () => tasksApi.list(serverParams).then((r) => r.data as TasksResponse),
    placeholderData: keepPreviousData,
  });

  const filteredSorted = useMemo(() => {
    let list: Task[] = data?.items ?? [];

    if (priority !== ALL) list = list.filter((t) => t.priority === priority);
    if (tag.trim()) {
      const needle = tag.trim().toLowerCase();
      list = list.filter((t) => t.tags.some((x) => x.toLowerCase().includes(needle)));
    }
    if (deadlineFrom) {
      const from = new Date(deadlineFrom).getTime();
      list = list.filter((t) => t.deadline && new Date(t.deadline).getTime() >= from);
    }
    if (deadlineTo) {
      const to = new Date(deadlineTo).getTime() + 24 * 60 * 60 * 1000 - 1;
      list = list.filter((t) => t.deadline && new Date(t.deadline).getTime() <= to);
    }

    const dir = sortDir === "asc" ? 1 : -1;
    return [...list].sort((a, b) => {
      switch (sortKey) {
        case "title":
          return a.title.localeCompare(b.title) * dir;
        case "status":
          return a.status.localeCompare(b.status) * dir;
        case "priority":
          return (PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority]) * dir;
        case "deadline": {
          const av = a.deadline ? new Date(a.deadline).getTime() : Number.POSITIVE_INFINITY;
          const bv = b.deadline ? new Date(b.deadline).getTime() : Number.POSITIVE_INFINITY;
          return (av - bv) * dir;
        }
        case "created_at":
          return (new Date(a.created_at).getTime() - new Date(b.created_at).getTime()) * dir;
        default:
          return 0;
      }
    });
  }, [data, priority, tag, deadlineFrom, deadlineTo, sortKey, sortDir]);

  // Kechikkanlarni oddiy ro'yxatdan ajratamiz: ular yuqoridagi alohida
  // bo'limda ko'rsatiladi, bu yerda takrorlanmaydi.
  const delayedTasks = useMemo(
    () => filteredSorted.filter(isDelayedTask),
    [filteredSorted],
  );
  const normalTasks = useMemo(
    () => filteredSorted.filter((t) => !isDelayedTask(t)),
    [filteredSorted],
  );
  const delayedPending = useMemo(
    () => delayedTasks.filter((t) => !isDoneTask(t)),
    [delayedTasks],
  );
  const delayedDone = useMemo(
    () => delayedTasks.filter(isDoneTask),
    [delayedTasks],
  );

  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
  }

  function resetFilters() {
    setStatus(ALL);
    setPriority(ALL);
    setDepartment(ALL);
    setAssignee(ALL);
    setTag("");
    setDeadlineFrom("");
    setDeadlineTo("");
    setSearchRaw("");
    setPage(1);
  }

  const activeFilters =
    (status !== ALL ? 1 : 0) +
    (priority !== ALL ? 1 : 0) +
    (department !== ALL ? 1 : 0) +
    (assignee !== ALL ? 1 : 0) +
    (tag.trim() ? 1 : 0) +
    (deadlineFrom ? 1 : 0) +
    (deadlineTo ? 1 : 0) +
    (searchRaw.trim() ? 1 : 0);

  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold">Topshiriqlar</h1>
          <p className="text-xs text-muted-foreground">
            Jami: {total} · Ko'rsatildi: {filteredSorted.length}
            {delayedTasks.length > 0 && ` · Kechikkan: ${delayedTasks.length}`}
          </p>
        </div>
        <Button onClick={() => setShowCreate(true)} className="min-h-11">
          <MSIcon name="add" className="h-4 w-4 mr-1" />
          Topshiriq qo'shish
        </Button>
      </div>

      <MobileFilterBar activeCount={activeFilters}>
        <div className="relative flex-1 min-w-[180px] max-w-sm">
          <MSIcon name="search" className="absolute left-2 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            value={searchRaw}
            onChange={(e) => {
              setSearchRaw(e.target.value);
              setPage(1);
            }}
            placeholder="Qidiruv..."
            className="pl-8 h-9 text-sm"
          />
        </div>

        <Select
          value={status}
          onValueChange={(v) => {
            setStatus(v);
            setPage(1);
          }}
        >
          <SelectTrigger className="w-auto min-w-[120px] h-9 text-sm">
            <SelectValue placeholder="Holat" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Barcha holat</SelectItem>
            {STATUS_OPTIONS.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <Select value={priority} onValueChange={setPriority}>
          <SelectTrigger className="w-auto min-w-[120px] h-9 text-sm">
            <SelectValue placeholder="Ustunlik" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Barcha muhimlik</SelectItem>
            {PRIORITY_OPTIONS.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <Select
          value={department}
          onValueChange={(v) => {
            setDepartment(v);
            setPage(1);
          }}
        >
          <SelectTrigger className="w-auto min-w-[130px] h-9 text-sm">
            <SelectValue placeholder="Bo'lim" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Barcha bo'lim</SelectItem>
            {(departments ?? []).map((d) => (
              <SelectItem key={d.id} value={d.id}>
                {d.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <Select
          value={assignee}
          onValueChange={(v) => {
            setAssignee(v);
            setPage(1);
          }}
        >
          <SelectTrigger className="w-auto min-w-[140px] h-9 text-sm">
            <SelectValue placeholder="Ijrochi" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Barcha ijrochi</SelectItem>
            {(users ?? []).map((u) => (
              <SelectItem key={u.id} value={u.id}>
                {u.full_name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className="gap-1 h-9">
              <MSIcon name="tune" className="h-4 w-4" />
              Qo'shimcha
              {(tag.trim() || deadlineFrom || deadlineTo) && (
                <Badge variant="secondary" className="ml-1 h-4 px-1 text-[10px]">
                  {(tag.trim() ? 1 : 0) + (deadlineFrom ? 1 : 0) + (deadlineTo ? 1 : 0)}
                </Badge>
              )}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-72 p-3 space-y-3">
            <div className="space-y-1.5">
              <DropdownMenuLabel className="p-0 text-xs font-medium">Teg</DropdownMenuLabel>
              <Input
                value={tag}
                onChange={(e) => setTag(e.target.value)}
                placeholder="Masalan: hujjat"
                className="h-9 text-sm"
              />
            </div>
            <DropdownMenuSeparator />
            <div className="space-y-1.5">
              <DropdownMenuLabel className="p-0 text-xs font-medium">Deadline dan</DropdownMenuLabel>
              <Input
                type="date"
                value={deadlineFrom}
                onChange={(e) => setDeadlineFrom(e.target.value)}
                className="h-9 text-sm"
              />
            </div>
            <div className="space-y-1.5">
              <DropdownMenuLabel className="p-0 text-xs font-medium">Deadline gacha</DropdownMenuLabel>
              <Input
                type="date"
                value={deadlineTo}
                onChange={(e) => setDeadlineTo(e.target.value)}
                className="h-9 text-sm"
              />
            </div>
          </DropdownMenuContent>
        </DropdownMenu>

        {activeFilters > 0 && (
          <Button variant="ghost" size="sm" onClick={resetFilters} className="h-9 px-2 gap-1">
            <MSIcon name="close" className="h-4 w-4" />
            Tozalash
          </Button>
        )}
      </MobileFilterBar>

      {delayedTasks.length > 0 && (
        <Card className="overflow-hidden border-amber-300 bg-amber-50/40">
          <button
            type="button"
            onClick={() => setDelayedOpen((o) => !o)}
            aria-expanded={delayedOpen}
            className="flex w-full items-center gap-2 px-4 py-3 text-left min-h-11 hover:bg-amber-100/50 transition-colors"
          >
            <MSIcon name="schedule" className="h-5 w-5 shrink-0 text-amber-700" />
            <span className="font-semibold text-sm text-amber-900">
              Kechikkan topshiriqlar
            </span>
            <Badge variant="secondary" className="bg-amber-200 text-amber-900 hover:bg-amber-200">
              {delayedTasks.length}
            </Badge>
            <span className="ml-auto flex items-center gap-3 text-xs text-amber-800">
              <span className="hidden sm:inline">
                Bajarilmagan: {delayedPending.length} · Bajarilgan: {delayedDone.length}
              </span>
              <MSIcon
                name={delayedOpen ? "expand_less" : "expand_more"}
                className="h-4 w-4 shrink-0"
              />
            </span>
          </button>

          {delayedOpen && (
            <div className="border-t border-amber-200 bg-background">
              <DelayedGroup
                title="Bajarilmagan"
                icon="pending_actions"
                tone="text-amber-800"
                tasks={delayedPending}
                emptyText="Bajarilmagan kechikkan topshiriq yo'q"
                meId={me?.id}
                sortKey={sortKey}
                sortDir={sortDir}
                onSort={toggleSort}
                hasUnread={hasUnread}
                onOpen={openTask}
              />
              <DelayedGroup
                title="Bajarilgan"
                icon="task_alt"
                tone="text-emerald-700"
                tasks={delayedDone}
                emptyText="Hali bajarilgani yo'q"
                meId={me?.id}
                sortKey={sortKey}
                sortDir={sortDir}
                onSort={toggleSort}
                hasUnread={hasUnread}
                onOpen={openTask}
              />
            </div>
          )}
        </Card>
      )}

      <Card className="hidden md:block overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow>
              <SortableHeader sortKey="title" label="Sarlavha" active={sortKey} dir={sortDir} onClick={toggleSort} />
              <SortableHeader sortKey="status" label="Holat" active={sortKey} dir={sortDir} onClick={toggleSort} />
              <SortableHeader sortKey="priority" label="Ustunlik" active={sortKey} dir={sortDir} onClick={toggleSort} />
              <TableHead>Ijrochilar</TableHead>
              <SortableHeader sortKey="deadline" label="Deadline" active={sortKey} dir={sortDir} onClick={toggleSort} />
              <TableHead>Teglar</TableHead>
              <TableHead className="text-right">Izoh</TableHead>
              <TableHead className="text-right">Blokerlar</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              Array.from({ length: 6 }).map((_, i) => (
                <TableRow key={i}>
                  {Array.from({ length: 8 }).map((__, j) => (
                    <TableCell key={j}>
                      <Skeleton className="h-4 w-full" />
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : normalTasks.length === 0 ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center text-sm text-muted-foreground py-10">
                  {delayedTasks.length > 0
                    ? "Kechikmagan topshiriq yo'q"
                    : "Topshiriq topilmadi"}
                </TableCell>
              </TableRow>
            ) : (
              normalTasks.map((task) => (
                <TaskRow
                  key={task.id}
                  task={task}
                  meId={me?.id}
                  unread={hasUnread(task.id, task.last_comment_at)}
                  onOpen={openTask}
                />
              ))
            )}
          </TableBody>
        </Table>
      </Card>

      <div className="md:hidden space-y-2">
        {isLoading ? (
          Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full" />
          ))
        ) : normalTasks.length === 0 ? (
          <Card className="p-8 text-center text-sm text-muted-foreground">
            {delayedTasks.length > 0
              ? "Kechikmagan topshiriq yo'q"
              : "Topshiriq topilmadi"}
          </Card>
        ) : (
          normalTasks.map((task) => (
            <TaskMobileCard
              key={task.id}
              task={task}
              meId={me?.id}
              unread={hasUnread(task.id, task.last_comment_at)}
              onOpen={openTask}
            />
          ))
        )}
      </div>

      {totalPages > 1 && (
        <div className="flex items-center justify-between">
          <p className="text-xs text-muted-foreground">
            Sahifa {page} / {totalPages}
            {isFetching && " · yuklanmoqda..."}
          </p>
          <div className="flex gap-2">
            <Button
              variant="outline"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="min-h-11"
            >
              Oldingi
            </Button>
            <Button
              variant="outline"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="min-h-11"
            >
              Keyingi
            </Button>
          </div>
        </div>
      )}

      {showCreate && <CreateTaskForm open={showCreate} onClose={() => setShowCreate(false)} />}
      {openTaskId && <TaskDrawer taskId={openTaskId} onClose={() => setOpenTaskId(null)} />}
    </div>
  );
}

// ─── Bitta topshiriq satri (desktop jadval) ─────────────────────────────────
// Uchta joyda ishlatiladi: oddiy ro'yxat, kechikkan-bajarilmagan,
// kechikkan-bajarilgan. Shu sababli alohida komponent — nusxa ko'chirilmaydi.
function TaskRow({
  task,
  meId,
  unread,
  onOpen,
}: {
  task: Task;
  meId: string | undefined;
  unread: boolean;
  onOpen: (t: Task) => void;
}) {
  const isOverdue = isOverdueTask(task);
  return (
    <TableRow
      onClick={() => onOpen(task)}
      className={cn("cursor-pointer", isOverdue && "bg-destructive/5")}
    >
      <TableCell className="font-medium max-w-[320px]">
        <div className="flex items-start gap-1.5">
          <DirectionBadge direction={taskDirection(task, meId)} />
          <span className="line-clamp-2">{task.title}</span>
        </div>
      </TableCell>
      <TableCell>
        <div className="flex gap-1 flex-wrap items-center">
          <Badge variant="secondary" className={STATUS_CLASS[task.status]}>
            {STATUS_LABEL[task.status]}
          </Badge>
          {(task.active_flags ?? []).map((f) => (
            <Badge key={f} variant="secondary" className={FLAG_CLASS[f]}>
              {FLAG_LABEL[f]}
            </Badge>
          ))}
        </div>
      </TableCell>
      <TableCell>
        <Badge variant="secondary" className={PRIORITY_CLASS[task.priority]}>
          {PRIORITY_LABEL[task.priority]}
        </Badge>
      </TableCell>
      <TableCell>
        <div className="flex -space-x-1">
          {task.assignees.slice(0, 3).map((a) => (
            <div
              key={a.user_id}
              title={a.full_name}
              className="w-6 h-6 rounded-full bg-blue-500 text-white text-xs flex items-center justify-center border-2 border-background"
            >
              {a.full_name[0]}
            </div>
          ))}
          {task.assignees.length > 3 && (
            <div className="w-6 h-6 rounded-full bg-muted text-foreground text-xs flex items-center justify-center border-2 border-background">
              +{task.assignees.length - 3}
            </div>
          )}
        </div>
      </TableCell>
      <TableCell className="font-mono text-xs">
        {task.deadline ? (
          <span className={cn(isOverdue && "text-destructive font-bold")}>
            {formatUzDate(task.deadline, { year: true })}
          </span>
        ) : (
          <span className="text-muted-foreground">—</span>
        )}
      </TableCell>
      <TableCell>
        <div className="flex gap-1 flex-wrap">
          {task.tags.slice(0, 2).map((t) => (
            <Badge key={t} variant="secondary" className="text-xs font-normal">
              {t}
            </Badge>
          ))}
          {task.tags.length > 2 && (
            <Badge variant="outline" className="text-xs font-normal">
              +{task.tags.length - 2}
            </Badge>
          )}
        </div>
      </TableCell>
      <TableCell className="text-right">
        <CommentBadge count={task.comment_count ?? 0} unread={unread} />
      </TableCell>
      <TableCell className="text-right">
        {task.active_blocker_count > 0 ? (
          <span className="inline-flex items-center gap-1 text-destructive font-semibold text-xs">
            <MSIcon name="report" className="h-3 w-3" />
            {task.active_blocker_count}
          </span>
        ) : (
          <span className="text-muted-foreground text-xs">—</span>
        )}
      </TableCell>
    </TableRow>
  );
}

// ─── Bitta topshiriq kartasi (mobil) ────────────────────────────────────────
function TaskMobileCard({
  task,
  meId,
  unread,
  onOpen,
}: {
  task: Task;
  meId: string | undefined;
  unread: boolean;
  onOpen: (t: Task) => void;
}) {
  const isOverdue = isOverdueTask(task);
  return (
    <Card
      onClick={() => onOpen(task)}
      className={cn(
        "p-3 cursor-pointer active:bg-muted/50",
        isOverdue && "border-destructive/40 bg-destructive/5"
      )}
    >
      <p className="font-medium text-sm leading-snug mb-2 line-clamp-2 flex items-start gap-1.5">
        <DirectionBadge direction={taskDirection(task, meId)} />
        <span>{task.title}</span>
      </p>
      <div className="flex items-center gap-1.5 flex-wrap mb-2">
        <Badge variant="secondary" className={STATUS_CLASS[task.status]}>
          {STATUS_LABEL[task.status]}
        </Badge>
        {(task.active_flags ?? []).map((f) => (
          <Badge key={f} variant="secondary" className={FLAG_CLASS[f]}>
            {FLAG_LABEL[f]}
          </Badge>
        ))}
        <Badge variant="secondary" className={PRIORITY_CLASS[task.priority]}>
          {PRIORITY_LABEL[task.priority]}
        </Badge>
        {task.active_blocker_count > 0 && (
          <span className="inline-flex items-center gap-1 text-destructive font-semibold text-xs">
            <MSIcon name="report" className="h-3 w-3" />
            {task.active_blocker_count}
          </span>
        )}
        <CommentBadge count={task.comment_count ?? 0} unread={unread} />
      </div>
      <div className="flex items-center justify-between text-xs">
        <div className="flex -space-x-1">
          {task.assignees.slice(0, 3).map((a) => (
            <div
              key={a.user_id}
              title={a.full_name}
              className="w-6 h-6 rounded-full bg-blue-500 text-white text-[10px] flex items-center justify-center border-2 border-background"
            >
              {a.full_name[0]}
            </div>
          ))}
          {task.assignees.length > 3 && (
            <div className="w-6 h-6 rounded-full bg-muted text-foreground text-[10px] flex items-center justify-center border-2 border-background">
              +{task.assignees.length - 3}
            </div>
          )}
        </div>
        {task.deadline ? (
          <span
            className={cn(
              "font-mono",
              isOverdue ? "text-destructive font-bold" : "text-muted-foreground"
            )}
          >
            {formatUzDate(task.deadline)}
          </span>
        ) : (
          <span className="text-muted-foreground">—</span>
        )}
      </div>
    </Card>
  );
}

// ─── Kechikkanlar ichidagi guruh: Bajarilmagan / Bajarilgan ─────────────────
function DelayedGroup({
  title,
  icon,
  tone,
  tasks,
  emptyText,
  meId,
  sortKey,
  sortDir,
  onSort,
  hasUnread,
  onOpen,
}: {
  title: string;
  icon: string;
  tone: string;
  tasks: Task[];
  emptyText: string;
  meId: string | undefined;
  sortKey: SortKey;
  sortDir: SortDir;
  onSort: (k: SortKey) => void;
  hasUnread: (id: string, at?: string | null) => boolean;
  onOpen: (t: Task) => void;
}) {
  return (
    <section className="border-b border-border last:border-b-0">
      <div className="flex items-center gap-2 px-4 py-2.5 bg-muted/40">
        <MSIcon name={icon} className={cn("h-4 w-4 shrink-0", tone)} />
        <h2 className="text-[13px] font-semibold">{title}</h2>
        <Badge variant="outline" className="text-xs font-normal">
          {tasks.length}
        </Badge>
      </div>

      {tasks.length === 0 ? (
        <p className="px-4 py-6 text-center text-xs text-muted-foreground">{emptyText}</p>
      ) : (
        <>
          <div className="hidden md:block">
            <Table>
              <TableHeader>
                <TableRow>
                  <SortableHeader sortKey="title" label="Sarlavha" active={sortKey} dir={sortDir} onClick={onSort} />
                  <SortableHeader sortKey="status" label="Holat" active={sortKey} dir={sortDir} onClick={onSort} />
                  <SortableHeader sortKey="priority" label="Ustunlik" active={sortKey} dir={sortDir} onClick={onSort} />
                  <TableHead>Ijrochilar</TableHead>
                  <SortableHeader sortKey="deadline" label="Deadline" active={sortKey} dir={sortDir} onClick={onSort} />
                  <TableHead>Teglar</TableHead>
                  <TableHead className="text-right">Izoh</TableHead>
                  <TableHead className="text-right">Blokerlar</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {tasks.map((task) => (
                  <TaskRow
                    key={task.id}
                    task={task}
                    meId={meId}
                    unread={hasUnread(task.id, task.last_comment_at)}
                    onOpen={onOpen}
                  />
                ))}
              </TableBody>
            </Table>
          </div>

          <div className="md:hidden space-y-2 p-3">
            {tasks.map((task) => (
              <TaskMobileCard
                key={task.id}
                task={task}
                meId={meId}
                unread={hasUnread(task.id, task.last_comment_at)}
                onOpen={onOpen}
              />
            ))}
          </div>
        </>
      )}
    </section>
  );
}

function DirectionBadge({ direction }: { direction: TaskDirection }) {
  // projects-wtrk: small leading marker on each task row so users separate
  // work delegated to them (inbound) from work they delegated to others
  // (outgoing) at a glance. Hidden when the viewer is neither creator nor
  // assignee — admin/observer view stays uncluttered.
  if (direction === "none") return null;
  if (direction === "outgoing") {
    return (
      <span
        title="Men berdim"
        className="inline-flex items-center justify-center w-5 h-5 rounded bg-blue-100 text-blue-700 shrink-0 mt-0.5"
      >
        <MSIcon name="arrow_upward" className="h-3 w-3" />
      </span>
    );
  }
  // inbound + self share the inbound styling — for self, the user owes
  // themselves the task, treat as inbound so the badge shows.
  return (
    <span
      title={direction === "self" ? "O'zimga" : "Menga"}
      className="inline-flex items-center justify-center w-5 h-5 rounded bg-emerald-100 text-emerald-700 shrink-0 mt-0.5"
    >
      <MSIcon name="arrow_downward" className="h-3 w-3" />
    </span>
  );
}

// projects-raq5: comment count chip + unread dot. Renders an em-dash when no
// comments exist so list rows stay aligned. The red dot is purely
// client-derived from useCommentSeen (last_comment_at vs locally-stored
// last-seen-at) — backend has no read tracking.
function CommentBadge({ count, unread }: { count: number; unread: boolean }) {
  if (count <= 0) return <span className="text-muted-foreground text-xs">—</span>;
  return (
    <span className="relative inline-flex items-center gap-1 text-xs font-medium">
      <MSIcon name="chat" className="h-3.5 w-3.5 text-muted-foreground" />
      {count}
      {unread && (
        <span
          aria-label="Yangi izoh"
          title="Yangi izoh"
          className="absolute -top-0.5 -right-1 h-2 w-2 rounded-full bg-destructive ring-2 ring-background"
        />
      )}
    </span>
  );
}

function SortableHeader({
  sortKey,
  label,
  active,
  dir,
  onClick,
}: {
  sortKey: SortKey;
  label: string;
  active: SortKey;
  dir: SortDir;
  onClick: (k: SortKey) => void;
}) {
  const isActive = active === sortKey;
  return (
    <TableHead>
      <button
        type="button"
        onClick={() => onClick(sortKey)}
        className="inline-flex items-center gap-1 hover:text-foreground"
      >
        {label}
        {isActive && (dir === "asc" ? <MSIcon name="arrow_upward" className="h-3 w-3" /> : <MSIcon name="arrow_downward" className="h-3 w-3" />)}
      </button>
    </TableHead>
  );
}
