"use client";
import { useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { dashboardFilesApi, usersApi } from "@hokimiyat/shared/api";
import type {
  DashboardItem,
  DashboardItemCategory,
  DashboardPeriod,
  ReportDashboardSpec,
  User,
} from "@hokimiyat/shared/types";
import DashboardSpecEditor, {
  isSpecEmpty,
} from "@/components/reports/DashboardSpecEditor";

import { useHasPermission } from "@/hooks/use-permissions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MSIcon } from "@/components/ui/ms-icon";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

const PERIODS: { value: DashboardPeriod; label: string }[] = [
  { value: "daily", label: "Har kuni" },
  { value: "weekly", label: "Har hafta" },
  { value: "monthly", label: "Har oy" },
  { value: "quarterly", label: "Har chorak" },
];

//: Radix Select cannot hold an empty-string value, so "no category" needs a
//: sentinel. Same trick for the "create a new one" row.
const NO_CATEGORY = "__none__";
const NEW_CATEGORY = "__new__";

function periodLabel(p: DashboardPeriod): string {
  return PERIODS.find((x) => x.value === p)?.label ?? p;
}

function errorDetail(e: unknown): string {
  return (
    (e as { response?: { data?: { detail?: string } } })?.response?.data
      ?.detail ?? "Xatolik yuz berdi"
  );
}

export default function DashboardItemsManagePage() {
  // Own key rather than admin:settings — the screen is handed out from
  // Ruxsatlarni boshqarish without opening the rest of the admin panel.
  const isAdmin = useHasPermission("dashboard_files:manage");
  const qc = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<DashboardItem | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DashboardItem | null>(null);

  const { data: items, isLoading } = useQuery({
    queryKey: ["dashboard-items", "admin"],
    queryFn: () =>
      dashboardFilesApi.listItems().then((r) => r.data as DashboardItem[]),
    enabled: isAdmin,
  });

  const refetch = () => qc.invalidateQueries({ queryKey: ["dashboard-items"] });

  if (!isAdmin) {
    return (
      <div className="p-6">
        <p className="text-sm text-muted-foreground">
          Bu bo&apos;lim uchun ruxsatingiz yo&apos;q.
        </p>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-4xl">
      <div className="flex items-center gap-2 flex-wrap">
        <Link href="/dashboard-files">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold">Dashboard ma&apos;lumotlari</h1>
          <p className="text-xs text-muted-foreground">
            Xodimga biriktiriladigan davriy Excel topshiriqlari
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <MSIcon name="add" className="h-4 w-4 mr-1" />
          Yangi topshiriq
        </Button>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-16 w-full" />
          ))}
        </div>
      ) : (items ?? []).length === 0 ? (
        <Card className="p-8 text-center">
          <MSIcon
            name="table_view"
            className="h-8 w-8 mx-auto text-muted-foreground mb-2"
          />
          <p className="text-sm text-muted-foreground mb-3">
            Hali topshiriq qo&apos;shilmagan
          </p>
          <Button onClick={() => setCreateOpen(true)}>
            <MSIcon name="add" className="h-4 w-4 mr-1" />
            Yangi topshiriq
          </Button>
        </Card>
      ) : (
        <Card className="overflow-hidden">
          <div className="divide-y">
            {(items ?? []).map((item) => (
              <div key={item.id} className="p-3 flex items-start gap-2 hover:bg-muted/30">
                <MSIcon
                  name="table_view"
                  className="h-4 w-4 text-muted-foreground shrink-0 mt-0.5"
                />
                <div className="flex-1 min-w-0 space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <p className="font-medium text-sm break-words">{item.title}</p>
                    <Badge variant="outline" className="text-[10px]">
                      {periodLabel(item.period)}
                    </Badge>
                    {item.category_name ? (
                      <Badge variant="secondary" className="text-[10px]">
                        {item.category_name}
                      </Badge>
                    ) : (
                      <Badge variant="outline" className="text-[10px]">
                        Kategoriyasiz
                      </Badge>
                    )}
                    {item.has_template && (
                      <Badge variant="outline" className="text-[10px]">
                        Shablon bor
                      </Badge>
                    )}
                    {!item.is_active && (
                      <Badge variant="destructive" className="text-[10px]">
                        Nofaol
                      </Badge>
                    )}
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Mas&apos;ul: {item.assignee_name ?? "—"} · Topshirilgan:{" "}
                    {item.submission_count} ta
                    {item.latest?.status === "approved" && " · joriy davr tasdiqlangan"}
                  </p>
                  <p className="text-xs text-muted-foreground line-clamp-2">
                    {item.prompt_text}
                  </p>
                </div>
                <RowMenu
                  onEdit={() => setEditTarget(item)}
                  onDelete={() => setDeleteTarget(item)}
                />
              </div>
            ))}
          </div>
        </Card>
      )}

      <CreateItemDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        onSaved={refetch}
      />
      {/* Keyed + conditional: the edit form seeds its state from the item on
          mount, so a different row must produce a different component. */}
      {editTarget && (
        <EditItemDialog
          key={editTarget.id}
          item={editTarget}
          onClose={() => setEditTarget(null)}
          onSaved={refetch}
        />
      )}
      {deleteTarget && (
        <DeleteItemDialog
          key={deleteTarget.id}
          item={deleteTarget}
          onClose={() => setDeleteTarget(null)}
          onDeleted={refetch}
        />
      )}
    </div>
  );
}

function RowMenu({
  onEdit,
  onDelete,
}: {
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="Amallar">
          <MSIcon name="more_vert" className="h-4 w-4" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onClick={onEdit}>
          <MSIcon name="edit" className="h-4 w-4 mr-2" />
          Tahrirlash
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={onDelete} className="text-destructive">
          <MSIcon name="delete" className="h-4 w-4 mr-2" />
          O&apos;chirish
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** Searchable employee picker.
 *
 * Deliberately not a Radix Select: Select owns keystrokes for its own typeahead,
 * so a text input inside it never receives what you type. This is a filtered
 * list under a plain input instead — no new dependency, and it stays usable
 * when the org grows past a scrollable dropdown.
 */
function UserPicker({
  users,
  value,
  onChange,
}: {
  users: User[];
  value: string;
  onChange: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const selected = users.find((u) => u.id === value) ?? null;

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return users.slice(0, 50);
    return users
      .filter((u) =>
        [u.full_name, u.username, u.job_title]
          .filter(Boolean)
          .some((f) => String(f).toLowerCase().includes(q)),
      )
      .slice(0, 50);
  }, [users, query]);

  return (
    <div className="relative">
      <Input
        value={open ? query : (selected?.full_name ?? "")}
        placeholder="Xodimni qidiring (ism yoki login)"
        onFocus={() => {
          setOpen(true);
          setQuery("");
        }}
        // Delayed so a click on a row lands before the list unmounts.
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
        }}
      />

      {open && (
        <div className="absolute z-50 mt-1 w-full rounded-md border bg-popover shadow-md max-h-56 overflow-y-auto">
          {matches.length === 0 ? (
            <p className="px-3 py-2 text-sm text-muted-foreground">
              Xodim topilmadi
            </p>
          ) : (
            matches.map((u) => (
              <button
                key={u.id}
                type="button"
                // onMouseDown, not onClick: the input's blur would otherwise
                // close the list before the click resolves.
                onMouseDown={(e) => {
                  e.preventDefault();
                  onChange(u.id);
                  setOpen(false);
                }}
                className={cn(
                  "w-full text-left px-3 py-2 text-sm hover:bg-muted",
                  u.id === value && "bg-muted",
                )}
              >
                <span className="block truncate">{u.full_name}</span>
                <span className="block text-[11px] text-muted-foreground truncate">
                  {[u.username, u.job_title].filter(Boolean).join(" · ")}
                </span>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  );
}

/** Category select with an inline "add new" row — the admin never leaves the form. */
function CategoryPicker({
  value,
  onChange,
  categories,
  onCreated,
}: {
  value: string;
  onChange: (v: string) => void;
  categories: DashboardItemCategory[];
  onCreated: (c: DashboardItemCategory) => void;
}) {
  const qc = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: () =>
      dashboardFilesApi
        .createCategory({ name: name.trim() })
        .then((r) => r.data as DashboardItemCategory),
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ["dashboard-file-categories"] });
      onCreated(created);
      setName("");
      setAdding(false);
      setErr(null);
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  return (
    <div className="space-y-2">
      <Select
        value={value}
        onValueChange={(v) => {
          if (v === NEW_CATEGORY) {
            setAdding(true);
            return;
          }
          onChange(v);
        }}
      >
        <SelectTrigger>
          <SelectValue placeholder="Kategoriya (ixtiyoriy)" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={NO_CATEGORY}>Kategoriyasiz</SelectItem>
          {categories.map((c) => (
            <SelectItem key={c.id} value={c.id}>
              {c.name}
            </SelectItem>
          ))}
          <SelectItem value={NEW_CATEGORY}>+ Yangi kategoriya</SelectItem>
        </SelectContent>
      </Select>

      {adding && (
        <div className="flex gap-2">
          <Input
            autoFocus
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Yangi kategoriya nomi"
          />
          <Button
            type="button"
            size="sm"
            disabled={!name.trim() || create.isPending}
            onClick={() => create.mutate()}
          >
            Qo&apos;shish
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => {
              setAdding(false);
              setErr(null);
            }}
          >
            Bekor
          </Button>
        </div>
      )}
      {err && <p className="text-xs text-destructive">{err}</p>}
    </div>
  );
}

function useFormData() {
  const { data: categories } = useQuery({
    queryKey: ["dashboard-file-categories"],
    queryFn: () =>
      dashboardFilesApi
        .listCategories()
        .then((r) => r.data as DashboardItemCategory[]),
  });
  const { data: users } = useQuery({
    queryKey: ["users", "assignable-dashboard-items"],
    queryFn: () =>
      usersApi.list({ is_active: true }).then((r) => r.data as User[]),
  });
  const sortedUsers = useMemo(
    () =>
      [...(users ?? [])].sort((a, b) =>
        (a.full_name ?? "").localeCompare(b.full_name ?? ""),
      ),
    [users],
  );
  return { categories: categories ?? [], users: sortedUsers };
}

function CreateItemDialog({
  open,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  onSaved: () => void;
}) {
  const { categories, users } = useFormData();
  const fileRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [categoryId, setCategoryId] = useState(NO_CATEGORY);
  const [assigneeId, setAssigneeId] = useState("");
  const [period, setPeriod] = useState<DashboardPeriod>("monthly");
  const [promptText, setPromptText] = useState("");
  const [template, setTemplate] = useState<File | null>(null);
  const [spec, setSpec] = useState<ReportDashboardSpec | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const reset = () => {
    setTitle("");
    setCategoryId(NO_CATEGORY);
    setAssigneeId("");
    setPeriod("monthly");
    setPromptText("");
    setTemplate(null);
    setSpec(null);
    setErr(null);
    if (fileRef.current) fileRef.current.value = "";
  };

  const create = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("title", title.trim());
      fd.append("assignee_id", assigneeId);
      fd.append("period", period);
      fd.append("prompt_text", promptText.trim());
      if (categoryId !== NO_CATEGORY) fd.append("category_id", categoryId);
      if (template) fd.append("template", template);
      // Bo'sh ta'rif yuborilmaydi: u holda backend har yuklamada AI bilan
      // o'zi tuzadi, saqlangan bo'sh ta'rif esa dashboardni umuman
      // o'chirib qo'yardi.
      if (!isSpecEmpty(spec)) fd.append("dashboard_spec", JSON.stringify(spec));
      return dashboardFilesApi.createItem(fd);
    },
    onSuccess: () => {
      onSaved();
      reset();
      onOpenChange(false);
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  const valid = title.trim() && assigneeId && promptText.trim();

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        if (!v) reset();
        onOpenChange(v);
      }}
    >
      {/* Dashboard tahrirlagichi keng — tor forma unga sig'maydi, shuning
          uchun oyna deyarli butun ekranni egallaydi. */}
      <DialogContent className="max-w-[96vw] sm:max-w-[92vw] lg:max-w-6xl h-[92vh] grid-rows-[auto_minmax(0,1fr)_auto] overflow-hidden">
        <DialogHeader>
          <DialogTitle>Yangi topshiriq</DialogTitle>
          <DialogDescription>
            Xodim shu topshiriqni har davrda Excel fayl bilan to&apos;ldiradi
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 overflow-y-auto pr-1">
          <div className="space-y-1.5">
            <Label htmlFor="di-title">Nomi</Label>
            <Input
              id="di-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Masalan: Oylik savdo hisoboti"
            />
          </div>

          <div className="space-y-1.5">
            <Label>Kategoriya</Label>
            <CategoryPicker
              value={categoryId}
              onChange={setCategoryId}
              categories={categories}
              onCreated={(c) => setCategoryId(c.id)}
            />
          </div>

          <div className="space-y-1.5">
            <Label>Mas&apos;ul xodim</Label>
            <UserPicker users={users} value={assigneeId} onChange={setAssigneeId} />
          </div>

          <div className="space-y-1.5">
            <Label>Davr</Label>
            <Select
              value={period}
              onValueChange={(v) => setPeriod(v as DashboardPeriod)}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {PERIODS.map((p) => (
                  <SelectItem key={p.value} value={p.value}>
                    {p.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <p className="text-[11px] text-muted-foreground">
              Xodimga hozir Telegram xabari boradi, keyin har davr tugashiga
              2 soat qolganda — agar topshiriq bajarilmagan bo&apos;lsa
            </p>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="di-prompt">Prompt matni</Label>
            <Textarea
              id="di-prompt"
              rows={4}
              value={promptText}
              onChange={(e) => setPromptText(e.target.value)}
              placeholder="AI xulosani qanday yozishi kerakligini yozing"
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="di-template">Shablon Excel (ixtiyoriy)</Label>
            <Input
              id="di-template"
              ref={fileRef}
              type="file"
              accept=".xlsx,.xls"
              onChange={(e) => {
                setTemplate(e.target.files?.[0] ?? null);
                // Yangi shablon — eski ta'rif boshqa ustunlarga tegishli
                // bo'lishi mumkin, shuning uchun tozalanadi.
                setSpec(null);
              }}
            />
          </div>

          {/* Promt va shablon tayyor bo'lgach — dashboard shu yerda ko'rinadi
              va tahrirlanadi, keyin topshiriq bilan birga saqlanadi. */}
          <DashboardSpecEditor
            file={template}
            promptText={promptText}
            title={title}
            spec={spec}
            onSpecChange={setSpec}
          />

          {err && <p className="text-xs text-destructive">{err}</p>}
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button disabled={!valid || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Saqlanmoqda..." : "Saqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function EditItemDialog({
  item,
  onClose,
  onSaved,
}: {
  item: DashboardItem;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { categories, users } = useFormData();
  const [err, setErr] = useState<string | null>(null);
  // Safe to seed once: the parent mounts this keyed by item id.
  const [title, setTitle] = useState(item.title);
  const [categoryId, setCategoryId] = useState(item.category_id ?? NO_CATEGORY);
  const [assigneeId, setAssigneeId] = useState(item.assignee_id);
  const [period, setPeriod] = useState<DashboardPeriod>(item.period);
  const [promptText, setPromptText] = useState(item.prompt_text);
  const [isActive, setIsActive] = useState(item.is_active);
  const [spec, setSpec] = useState<ReportDashboardSpec | null>(
    item.dashboard_spec ?? null,
  );
  // Dashboard ustunlar bo'yicha quriladi, ustunlar esa faylda — shuning uchun
  // qayta sozlash uchun namuna fayl kerak. Saqlangan shablon serverda qoladi,
  // lekin brauzerga qaytarilmaydi, shuning uchun admin uni qaytadan tanlaydi.
  const [sample, setSample] = useState<File | null>(null);

  const save = useMutation({
    mutationFn: () =>
      dashboardFilesApi.updateItem(item.id, {
        title: title.trim(),
        category_id: categoryId === NO_CATEGORY ? null : categoryId,
        assignee_id: assigneeId,
        period,
        prompt_text: promptText.trim(),
        is_active: isActive,
        // Bo'sh ta'rif — «yo'q» degani: keyingi yuklamada AI o'zi tuzadi.
        dashboard_spec: isSpecEmpty(spec) ? null : spec,
      }),
    onSuccess: () => {
      onSaved();
      onClose();
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      {/* Dashboard tahrirlagichi keng — tor forma unga sig'maydi, shuning
          uchun oyna deyarli butun ekranni egallaydi. */}
      <DialogContent className="max-w-[96vw] sm:max-w-[92vw] lg:max-w-6xl h-[92vh] grid-rows-[auto_minmax(0,1fr)_auto] overflow-hidden">
        <DialogHeader>
          <DialogTitle>Topshiriqni tahrirlash</DialogTitle>
          <DialogDescription>
            Shablon fayli o&apos;zgartirilmaydi — kerak bo&apos;lsa yangi topshiriq yarating
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 overflow-y-auto pr-1">
          <div className="space-y-1.5">
            <Label htmlFor="di-edit-title">Nomi</Label>
            <Input
              id="di-edit-title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label>Kategoriya</Label>
            <CategoryPicker
              value={categoryId}
              onChange={setCategoryId}
              categories={categories}
              onCreated={(c) => setCategoryId(c.id)}
            />
          </div>

          <div className="space-y-1.5">
            <Label>Mas&apos;ul xodim</Label>
            <UserPicker users={users} value={assigneeId} onChange={setAssigneeId} />
          </div>

          <div className="space-y-1.5">
            <Label>Davr</Label>
            <Select
              value={period}
              onValueChange={(v) => setPeriod(v as DashboardPeriod)}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {PERIODS.map((p) => (
                  <SelectItem key={p.value} value={p.value}>
                    {p.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="di-edit-prompt">Prompt matni</Label>
            <Textarea
              id="di-edit-prompt"
              rows={4}
              value={promptText}
              onChange={(e) => setPromptText(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="di-edit-sample">
              Dashboardni qayta sozlash uchun namuna Excel
            </Label>
            <Input
              id="di-edit-sample"
              type="file"
              accept=".xlsx,.xls"
              onChange={(e) => setSample(e.target.files?.[0] ?? null)}
            />
            <p className="text-[11px] text-muted-foreground">
              Faqat ko&apos;rinishni sozlash uchun ishlatiladi va saqlanmaydi.
              Tegilmasa, mavjud dashboard ta&apos;rifi o&apos;zgarishsiz qoladi.
            </p>
          </div>

          <DashboardSpecEditor
            file={sample}
            promptText={promptText}
            title={title}
            spec={spec}
            onSpecChange={setSpec}
          />

          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
            />
            Faol
          </label>

          {err && <p className="text-xs text-destructive">{err}</p>}
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            disabled={!title.trim() || !promptText.trim() || save.isPending}
            onClick={() => save.mutate()}
          >
            {save.isPending ? "Saqlanmoqda..." : "Saqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function DeleteItemDialog({
  item,
  onClose,
  onDeleted,
}: {
  item: DashboardItem;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const [err, setErr] = useState<string | null>(null);
  const remove = useMutation({
    mutationFn: () => dashboardFilesApi.removeItem(item.id),
    onSuccess: () => {
      onDeleted();
      onClose();
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Topshiriqni o&apos;chirish</DialogTitle>
          <DialogDescription>
            &laquo;{item.title}&raquo; va unga topshirilgan {item.submission_count} ta
            hisobot butunlay o&apos;chiriladi. Bu amalni qaytarib bo&apos;lmaydi.
          </DialogDescription>
        </DialogHeader>
        {err && <p className="text-xs text-destructive">{err}</p>}
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            variant="destructive"
            disabled={remove.isPending}
            onClick={() => remove.mutate()}
          >
            O&apos;chirish
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
