"use client";

/**
 * Topshiriqlar ro'yxati — uchta sahifaning umumiy tanasi.
 *
 * NEGA KOMPONENT: sidebardagi uchta bo'lim (`Barcha topshiriqlar`,
 * `Kechikkan — bajarilmagan`, `Kechikkan — bajarilgan`) endi alohida sahifa.
 * Ilgari ular bitta sahifada `?kechikkan=` so'rov parametri va sahifa ichidagi
 * ochiluvchi ro'yxat orqali ochilardi — natijada bitta narsa ikki joyda
 * boshqarilardi: menyudan ham, filtrdan ham. Filtr olib tashlandi, rejimni
 * endi FAQAT yo'l belgilaydi.
 *
 * Jadval va karta ko'rinishi uchala rejimda bir xil, shuning uchun nusxa
 * ko'chirilmadi.
 */

import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery, keepPreviousData } from "@tanstack/react-query";
import { useOverdueCount } from "@/lib/tasksBadge";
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

/** Qaysi sahifa ochilgani. Yo'l belgilaydi, foydalanuvchi filtri emas. */
export type TasksMode = "all" | "delayed_pending" | "delayed_done";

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
  { value: "blocked", label: STATUS_LABEL.blocked },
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

// Kechikkan topshiriqlar alohida sahifalarda turadi — oddiy ro'yxatda
// ko'rinmaydi. DELAYED bayrog'i hech qachon o'chirilmaydi (backend faqat
// qo'yadi, tozalamaydi: app/domains/tasks/flags.py), shuning uchun topshiriq
// bajarilgandan keyin ham kechikkanlar orasida qoladi — faqat «Bajarilmagan»
// sahifasidan «Bajarilgan» sahifasiga o'tadi.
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
const DELAYED_ALL = "__delayed_all__";
const DELAYED_ONLY = "delayed";
const NOT_DELAYED = "not_delayed";
const PAGE_SIZE = 10;

// Ro'yxat «menga topshirilgan» va «men yaratgan» topshiriqlarni birga
// ko'rsatadi (serverdagi `_mine_filter` ikkalasini ham oladi). Bu chalkashlik
// tug'dirgandi: xodim ro'yxatida turgan topshiriqni ochganda ijrochi boshqa
// odam chiqardi. Serverdagi qamrov O'ZGARTIRILMADI — o'rniga har bir satrda
// rol belgisi bor va shu filtr bilan ajratib ko'rsatiladi.
const ROLE_ALL = "__role_all__";
const ROLE_ASSIGNED = "__role_assigned__";
const ROLE_CREATED = "__role_created__";

const MODE_TITLE: Record<TasksMode, string> = {
  all: "Topshiriqlar",
  delayed_pending: "Kechikkan — bajarilmagan",
  delayed_done: "Kechikkan — bajarilgan",
};

const MODE_EMPTY: Record<TasksMode, string> = {
  all: "Topshiriq topilmadi",
  delayed_pending: "Bajarilmagan kechikkan topshiriq yo'q",
  delayed_done: "Bajarilgan kechikkan topshiriq yo'q",
};

interface TasksResponse {
  total: number;
  page: number;
  page_size: number;
  items: Task[];
}

export function TasksView({ mode }: { mode: TasksMode }) {
  const me = useAuthStore((s) => s.user);
  const searchParams = useSearchParams();
  const [status, setStatus] = useState<string>(ALL);
  const [delayedFilter, setDelayedFilter] = useState<string>(DELAYED_ALL);
  const [priority, setPriority] = useState<string>(ALL);
  const [department, setDepartment] = useState<string>(ALL);
  const [assignee, setAssignee] = useState<string>(ALL);
  const [role, setRole] = useState<string>(ROLE_ALL);
  const [tag, setTag] = useState<string>("");
  const [deadlineFrom, setDeadlineFrom] = useState<string>("");
  const [deadlineTo, setDeadlineTo] = useState<string>("");
  const [searchRaw, setSearchRaw] = useState<string>("");
  const search = useDebounce(searchRaw, 250);

  const [page, setPage] = useState(1);
  // API yangi yaratilgan topshiriqlarni avval qaytaradi. Shu tartib ro'yxatda
  // saqlansin; deadline bo'yicha saralash faqat foydalanuvchi so'raganda.
  const [sortKey, setSortKey] = useState<SortKey>("created_at");
  const [sortDir, setSortDir] = useState<SortDir>("desc");
  const [openTaskId, setOpenTaskId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const { hasUnread, markSeen } = useCommentSeen();

  useEffect(() => {
    setStatus(searchParams.get("status") ?? ALL);
    setPriority(searchParams.get("priority") ?? ALL);
    setDepartment(searchParams.get("department_id") ?? ALL);
    setAssignee(searchParams.get("assignee_id") ?? ALL);
    setDeadlineFrom(searchParams.get("deadline_from")?.slice(0, 10) ?? "");
    setDeadlineTo(searchParams.get("deadline_to")?.slice(0, 10) ?? "");
    setPage(1);
  }, [searchParams]);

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
    if (mode === "delayed_done") p.delayed = "done";
    else if (mode === "delayed_pending") p.delayed = "pending";
    else if (delayedFilter === DELAYED_ONLY) p.delayed = "all";
    else if (delayedFilter === NOT_DELAYED) p.delayed = "exclude";
    if (status !== ALL) p.status = status;
    if (priority !== ALL) p.priority = priority;
    if (department !== ALL) p.department_id = department;
    if (assignee !== ALL) p.assignee_id = assignee;
    // Sana filtri hokimiyatning mahalliy kuni (UTC+5) bo'yicha. Aks holda
    // 00:00–04:59 oralig'idagi topshiriqlar qo'shni kunga tushib qoladi.
    if (deadlineFrom) p.deadline_from = `${deadlineFrom}T00:00:00+05:00`;
    if (deadlineTo) p.deadline_to = `${deadlineTo}T23:59:59+05:00`;
    const sourceId = searchParams.get("source_id");
    if (sourceId) p.source_id = sourceId;
    const creatorId = searchParams.get("creator_id");
    if (creatorId) p.creator_id = creatorId;
    // Asosiy ro'yxat foydalanuvchining roli ruxsat bergan eng keng qamrovni
    // ko'rsatadi: SUPER_ADMIN/RAHBAR — barcha, BO'LIM BOSHLIG'I — bo'lim,
    // oddiy xodim — o'zi qatnashgan topshiriqlar. Dashboard drill-down aniq
    // scope yuborsa, o'sha qiymat ustun turadi.
    p.scope = searchParams.get("scope") ?? "auto";
    if (search.trim()) p.search = search.trim();
    return p;
  }, [page, status, delayedFilter, priority, department, assignee, deadlineFrom, deadlineTo, search, searchParams, mode]);

  // Kechikkan (bajarilmagan) topshiriqlar — serverdan, sidebar belgisi bilan
  // bitta so'rovdan.
  const overdueTotal = useOverdueCount();

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["tasks", "list", serverParams],
    queryFn: () => tasksApi.list(serverParams).then((r) => r.data as TasksResponse),
    placeholderData: keepPreviousData,
  });

  const filteredSorted = useMemo(() => {
    let list: Task[] = data?.items ?? [];

    if (priority !== ALL) list = list.filter((t) => t.priority === priority);
    // Rol filtri mijozda: server qamrovi o'zgarmasin, faqat ko'rinish ajralsin.
    // `self` (o'zim yaratib o'zimga bergan) ikkala guruhga ham tushadi — u
    // haqiqatan ham ikkala rolda.
    if (role !== ROLE_ALL) {
      list = list.filter((t) => {
        const d = taskDirection(t, me?.id);
        return role === ROLE_ASSIGNED
          ? d === "inbound" || d === "self"
          : d === "outgoing" || d === "self";
      });
    }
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
  }, [data, priority, role, me?.id, tag, deadlineFrom, deadlineTo, sortKey, sortDir]);

  // Rejim filtri serverda paginationdan OLDIN qo'llanadi. Aks holda sahifa
  // 10 ta satr olib, keyin delayed satrlarni yashirganda bo'sh/qisqa chiqardi.
  const visibleTasks = filteredSorted;

  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const paginationPages = useMemo(() => {
    if (totalPages <= 7) {
      return Array.from({ length: totalPages }, (_, index) => index + 1);
    }
    const values = new Set([1, totalPages, page - 1, page, page + 1]);
    return [...values]
      .filter((value) => value >= 1 && value <= totalPages)
      .sort((a, b) => a - b);
  }, [page, totalPages]);

  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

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
    setDelayedFilter(DELAYED_ALL);
    setPriority(ALL);
    setDepartment(ALL);
    setAssignee(ALL);
    setRole(ROLE_ALL);
    setTag("");
    setDeadlineFrom("");
    setDeadlineTo("");
    setSearchRaw("");
    setPage(1);
  }

  const activeFilters =
    (status !== ALL ? 1 : 0) +
    (mode === "all" && delayedFilter !== DELAYED_ALL ? 1 : 0) +
    (priority !== ALL ? 1 : 0) +
    (department !== ALL ? 1 : 0) +
    (assignee !== ALL ? 1 : 0) +
    (role !== ROLE_ALL ? 1 : 0) +
    (tag.trim() ? 1 : 0) +
    (deadlineFrom ? 1 : 0) +
    (deadlineTo ? 1 : 0) +
    (searchRaw.trim() ? 1 : 0);

  return (
    <div className="p-4 sm:p-6 space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold">{MODE_TITLE[mode]}</h1>
          <p className="text-xs text-muted-foreground">
            Jami: {total} · Ko'rsatildi: {visibleTasks.length}
            {/* Sidebar belgisi bilan AYNAN bir manba: `overdue-count`
                serverda `list_tasks` dagi o'sha scope doirasini ishlatadi,
                shuning uchun ikkovi hech qachon farq qilmaydi. Sahifadagi
                mijoz filtrlaridan qat'i nazar, bu son butun ish yuki. */}
            {overdueTotal > 0 && ` · Kechikkan: ${overdueTotal}`}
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

        {mode === "all" && (
          <Select
            value={delayedFilter}
            onValueChange={(value) => {
              setDelayedFilter(value);
              setPage(1);
            }}
          >
            <SelectTrigger className="w-auto min-w-[150px] h-9 text-sm">
              <SelectValue placeholder="Muddat holati" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={DELAYED_ALL}>Barcha muddatlar</SelectItem>
              <SelectItem value={DELAYED_ONLY}>Kechikkan</SelectItem>
              <SelectItem value={NOT_DELAYED}>Kechikmagan</SelectItem>
            </SelectContent>
          </Select>
        )}

        <Select
          value={priority}
          onValueChange={(v) => {
            setPriority(v);
            setPage(1);
          }}
        >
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

        {/* Rol: menga topshirilganmi yoki men yaratganmi. Ikkalasi bitta
            ro'yxatda kelgani chalkashlik tug'dirgandi. */}
        <Select
          value={role}
          onValueChange={(v) => {
            setRole(v);
            setPage(1);
          }}
        >
          <SelectTrigger
            className={cn(
              "w-auto min-w-[170px] h-9 text-sm",
              role !== ROLE_ALL && "border-primary/50 bg-primary/5",
            )}
          >
            <MSIcon name="swap_vert" className="h-4 w-4 mr-1 shrink-0" />
            <SelectValue placeholder="Rol" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ROLE_ALL}>Hammasi</SelectItem>
            <SelectItem value={ROLE_ASSIGNED}>Menga topshirilgan</SelectItem>
            <SelectItem value={ROLE_CREATED}>Men yaratganman</SelectItem>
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
                onChange={(e) => {
                  setTag(e.target.value);
                  setPage(1);
                }}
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
                onChange={(e) => {
                  setDeadlineFrom(e.target.value);
                  setPage(1);
                }}
                className="h-9 text-sm"
              />
            </div>
            <div className="space-y-1.5">
              <DropdownMenuLabel className="p-0 text-xs font-medium">Deadline gacha</DropdownMenuLabel>
              <Input
                type="date"
                value={deadlineTo}
                onChange={(e) => {
                  setDeadlineTo(e.target.value);
                  setPage(1);
                }}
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

      <Card className="hidden md:block overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-[90px]">№</TableHead>
              <SortableHeader sortKey="title" label="Sarlavha" active={sortKey} dir={sortDir} onClick={toggleSort} />
              <SortableHeader sortKey="status" label="Holat" active={sortKey} dir={sortDir} onClick={toggleSort} />
              <SortableHeader sortKey="priority" label="Ustunlik" active={sortKey} dir={sortDir} onClick={toggleSort} />
              <TableHead>Yaratuvchi</TableHead>
              <TableHead>Ijrochilar</TableHead>
              <TableHead>Nazoratchilar</TableHead>
              <TableHead>Manba</TableHead>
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
                  {Array.from({ length: 12 }).map((__, j) => (
                    <TableCell key={j}>
                      <Skeleton className="h-4 w-full" />
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : visibleTasks.length === 0 ? (
              <TableRow>
                <TableCell colSpan={12} className="text-center text-sm text-muted-foreground py-10">
                  {MODE_EMPTY[mode]}
                </TableCell>
              </TableRow>
            ) : (
              visibleTasks.map((task) => (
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
        ) : visibleTasks.length === 0 ? (
          <Card className="p-8 text-center text-sm text-muted-foreground">
            {MODE_EMPTY[mode]}
          </Card>
        ) : (
          visibleTasks.map((task) => (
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
        <nav
          aria-label="Topshiriqlar sahifalari"
          className="flex items-center justify-between gap-3"
        >
          <p className="text-xs text-muted-foreground">
            Sahifa {page} / {totalPages}
            {isFetching && " · yuklanmoqda..."}
          </p>
          <div className="flex items-center gap-1">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              aria-label="Oldingi sahifa"
              className="min-h-10"
            >
              <MSIcon name="chevron_left" className="h-4 w-4" />
              <span className="hidden sm:inline">Oldingi</span>
            </Button>
            {paginationPages.map((pageNumber, index) => {
              const previous = paginationPages[index - 1];
              return (
                <div key={pageNumber} className="contents">
                  {previous && pageNumber - previous > 1 && (
                    <span className="px-1 text-sm text-muted-foreground">…</span>
                  )}
                  <Button
                    variant={pageNumber === page ? "default" : "outline"}
                    size="sm"
                    onClick={() => setPage(pageNumber)}
                    aria-current={pageNumber === page ? "page" : undefined}
                    aria-label={`${pageNumber}-sahifa`}
                    className="min-h-10 min-w-10 px-2"
                  >
                    {pageNumber}
                  </Button>
                </div>
              );
            })}
            <Button
              variant="outline"
              size="sm"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              aria-label="Keyingi sahifa"
              className="min-h-10"
            >
              <span className="hidden sm:inline">Keyingi</span>
              <MSIcon name="chevron_right" className="h-4 w-4" />
            </Button>
          </div>
        </nav>
      )}

      {showCreate && <CreateTaskForm open={showCreate} onClose={() => setShowCreate(false)} />}
      {openTaskId && <TaskDrawer taskId={openTaskId} onClose={() => setOpenTaskId(null)} />}
    </div>
  );
}

// ─── Yaratuvchi va ijrochi ustunlari ────────────────────────────────────────
// «Kim berdi, kimga bordi» har bir satrda ko'rinishi kerak: ilgari faqat
// ijrochi bosh harflari bor edi, yaratuvchi esa umuman yo'q edi.

/** Ism + (lavozim · bo'lim). Ikkinchi qator bo'sh bo'lsa chizilmaydi. */
function PersonCell({
  name,
  detail,
}: {
  name: string | null | undefined;
  detail: (string | null | undefined)[];
}) {
  const sub = detail.filter(Boolean).join(" · ");
  if (!name) return <span className="text-muted-foreground text-xs">—</span>;
  return (
    <div className="max-w-[190px]">
      <p className="text-xs font-medium truncate" title={name}>
        {name}
      </p>
      {sub && (
        <p className="text-[11px] text-muted-foreground truncate" title={sub}>
          {sub}
        </p>
      )}
    </div>
  );
}

/** Ijrochilar: birinchisi to'liq, qolganlari «+N». */
function AssigneesCell({ task }: { task: Task }) {
  const first = task.assignees[0];
  if (!first) return <span className="text-muted-foreground text-xs">—</span>;
  const rest = task.assignees.length - 1;
  return (
    <div className="flex items-start gap-1.5 max-w-[210px]">
      <div className="w-6 h-6 shrink-0 rounded-full bg-blue-500 text-white text-xs flex items-center justify-center">
        {first.full_name[0]}
      </div>
      <div className="min-w-0">
        <p className="text-xs font-medium truncate" title={first.full_name}>
          {first.full_name}
          {rest > 0 && (
            <span
              className="ml-1 text-muted-foreground"
              title={task.assignees
                .slice(1)
                .map((a) => a.full_name)
                .join(", ")}
            >
              +{rest}
            </span>
          )}
        </p>
        {(first.job_title || first.department_name) && (
          <p className="text-[11px] text-muted-foreground truncate">
            {[first.job_title, first.department_name].filter(Boolean).join(" · ")}
          </p>
        )}
      </div>
    </div>
  );
}

function SupervisorsCell({ task }: { task: Task }) {
  const people = task.supervisors ?? [];
  if (!people.length) return <span className="text-muted-foreground text-xs">—</span>;
  return <span className="inline-block max-w-[180px] truncate text-xs" title={people.map((person) => person.full_name).join(", ")}>{people.map((person) => person.full_name).join(", ")}</span>;
}

// ─── Bitta topshiriq satri (desktop jadval) ─────────────────────────────────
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
      <TableCell className="w-[90px] font-mono text-xs font-medium text-muted-foreground">
        <span title={`UUID: ${task.id}`}>
          #{task.number}
        </span>
      </TableCell>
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
        <PersonCell
          name={task.creator_name}
          detail={[task.creator_job_title, task.creator_department_name]}
        />
      </TableCell>
      <TableCell>
        <AssigneesCell task={task} />
      </TableCell>
      <TableCell><SupervisorsCell task={task} /></TableCell>
      <TableCell>
        <span className="inline-block max-w-[150px] truncate text-xs text-muted-foreground" title={task.source_name ?? "Boshqa"}>
          {task.source_name ?? "Boshqa"}
        </span>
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
      <p
        className="mb-1 font-mono text-[10px] text-muted-foreground"
        title={`UUID: ${task.id}`}
      >
        № {task.number}
      </p>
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

      {/* Mobil kartada ham «kim berdi → kimga» ko'rinadi. */}
      <div className="mb-2 space-y-0.5 text-[11px] text-muted-foreground">
        <p className="truncate">
          <span className="font-medium text-foreground">Yaratdi:</span>{" "}
          {[task.creator_name, task.creator_job_title]
            .filter(Boolean)
            .join(" · ") || "—"}
        </p>
        <p className="truncate">
          <span className="font-medium text-foreground">Ijrochi:</span>{" "}
          {task.assignees.map((a) => a.full_name).join(", ") || "—"}
        </p>
        {(task.supervisors?.length ?? 0) > 0 && <p className="truncate"><span className="font-medium text-foreground">Nazoratchi:</span>{" "}{task.supervisors!.map((person) => person.full_name).join(", ")}</p>}
        <p className="truncate">
          <span className="font-medium text-foreground">Manba:</span>{" "}
          {task.source_name ?? "Boshqa"}
        </p>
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

function DirectionBadge({ direction }: { direction: TaskDirection }) {
  // projects-wtrk: small leading marker on each task row so users separate
  // work delegated to them (inbound) from work they delegated to others
  // (outgoing) at a glance. Hidden when the viewer is neither creator nor
  // assignee — admin/observer view stays uncluttered.
  if (direction === "none") return null;
  if (direction === "outgoing") {
    return (
      <span
        title="Men yaratganman"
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
      title={direction === "self" ? "O'zimga topshirganman" : "Menga topshirilgan"}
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
