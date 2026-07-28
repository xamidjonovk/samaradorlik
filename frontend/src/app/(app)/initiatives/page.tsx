"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { initiativesApi } from "@hokimiyat/shared/api";
import type {
  InitiativeListItem,
  InitiativeListResponse,
  InitiativeStatus,
} from "@hokimiyat/shared/types";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { StatusBadge } from "./_components/StatusBadge";
import { InitiativeFormDialog } from "./_components/InitiativeFormDialog";
import { useHasPermission } from "@/hooks/use-permissions";
import { useAuthStore } from "@/store/authStore";
import { useDebounce } from "@/hooks/use-debounce";
import { MobileFilterBar } from "@/components/ui/mobile-filter-bar";

// ─── Constants ───────────────────────────────────────────────────────────────

const STATUS_FILTERS: { value: InitiativeStatus | "all"; label: string }[] = [
  { value: "all", label: "Hammasi" },
  { value: "draft", label: "Qoralama" },
  { value: "new", label: "Yangi" },
  { value: "approved", label: "Tasdiqlangan" },
  { value: "rejected", label: "Rad etilgan" },
];

const PAGE_SIZE_OPTIONS = [10, 15, 25, 50] as const;
const DEFAULT_PAGE_SIZE = 15;

type TabValue = "mine" | "shared";

// ─── Page ────────────────────────────────────────────────────────────────────

export default function InitiativesPage() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [tab, setTab] = useState<TabValue>(
    (searchParams.get("tab") as TabValue | null) ?? "mine",
  );
  const [searchRaw, setSearchRaw] = useState(searchParams.get("q") ?? "");
  const [statusFilter, setStatusFilter] = useState<InitiativeStatus | "all">(
    (searchParams.get("status") as InitiativeStatus | null) ?? "all",
  );
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState<number>(() => {
    const raw = searchParams.get("size");
    const n = raw ? Number(raw) : DEFAULT_PAGE_SIZE;
    return PAGE_SIZE_OPTIONS.includes(n as (typeof PAGE_SIZE_OPTIONS)[number])
      ? n
      : DEFAULT_PAGE_SIZE;
  });
  const [showCreate, setShowCreate] = useState(false);
  // Server 403s RAHBAR on POST /initiative; hide the create UI for them too.
  const isRahbar = useAuthStore((s) => s.user?.role) === "rahbar";
  const canCreate = useHasPermission("initiative:create") && !isRahbar;

  const q = useDebounce(searchRaw, 300);

  // Sync URL
  useEffect(() => {
    const params = new URLSearchParams();
    if (tab !== "mine") params.set("tab", tab);
    if (q) params.set("q", q);
    if (statusFilter !== "all") params.set("status", statusFilter);
    if (page > 0) params.set("page", String(page));
    if (pageSize !== DEFAULT_PAGE_SIZE) params.set("size", String(pageSize));
    const qs = params.toString();
    router.replace(`/initiatives${qs ? `?${qs}` : ""}`, { scroll: false });
  }, [tab, q, statusFilter, page, pageSize, router]);

  const handleStatusFilter = useCallback((val: InitiativeStatus | "all") => {
    setStatusFilter(val);
    setPage(0);
  }, []);

  const handleSearch = useCallback((val: string) => {
    setSearchRaw(val);
    setPage(0);
  }, []);

  const handleTab = useCallback((val: TabValue) => {
    setTab(val);
    setPage(0);
  }, []);

  const queryParams: Record<string, unknown> = {
    limit: pageSize,
    offset: page * pageSize,
    // Scope is server-side so pagination counts match the rendered tab.
    scope: tab, // "mine" | "shared"
  };
  if (q) queryParams.q = q;
  if (statusFilter !== "all") queryParams.status = statusFilter;

  const { data, isLoading, isError } = useQuery({
    queryKey: ["initiatives", queryParams],
    queryFn: () =>
      initiativesApi
        .list(queryParams)
        .then((r) => r.data as InitiativeListResponse),
    placeholderData: (prev) => prev,
  });

  // Tab split (mine vs shared) is applied server-side via `scope`, so the
  // returned page and `total` already match the active tab — no client filter.
  const items: InitiativeListItem[] = data?.items ?? [];
  const total = data?.total ?? 0;

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b bg-background sticky top-0 z-10">
        <h1 className="text-xl font-semibold">Tashabbuslar</h1>
        {canCreate && (
          <Button size="sm" onClick={() => setShowCreate(true)}>
            <MSIcon name="add" className="h-4 w-4 mr-1" />
            Yangi tashabbus
          </Button>
        )}
      </div>

      {/* Tabs */}
      <div className="flex border-b bg-background">
        <button
          type="button"
          onClick={() => handleTab("mine")}
          className={`px-6 py-3 text-sm font-medium border-b-2 transition-colors ${
            tab === "mine"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          Mening tashabbuslarim
        </button>
        <button
          type="button"
          onClick={() => handleTab("shared")}
          className={`px-6 py-3 text-sm font-medium border-b-2 transition-colors ${
            tab === "shared"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          Men bilan ulashilgan
        </button>
      </div>

      {/* Filters */}
      <div className="px-6 py-3 border-b bg-background">
        <MobileFilterBar
          activeCount={
            (searchRaw.trim() ? 1 : 0) + (statusFilter !== "all" ? 1 : 0)
          }
          className="flex flex-wrap items-center gap-3"
        >
          <div className="relative w-full sm:w-80">
            <MSIcon
              name="search"
              className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground"
            />
            <Input
              value={searchRaw}
              onChange={(e) => handleSearch(e.target.value)}
              placeholder="Tashabbus nomi bo'yicha qidirish..."
              className="pl-9"
            />
          </div>
          <div className="flex gap-2 flex-wrap">
            {STATUS_FILTERS.map((f) => (
              <button
                key={f.value}
                onClick={() => handleStatusFilter(f.value)}
                className={`px-3 py-1 rounded-full text-sm font-medium transition-colors border ${
                  statusFilter === f.value
                    ? "bg-primary text-primary-foreground border-primary"
                    : "bg-background border-border hover:bg-muted"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        </MobileFilterBar>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto px-6 py-4">
        {isLoading ? (
          <div className="space-y-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-16 w-full rounded-lg" />
            ))}
          </div>
        ) : isError ? (
          <div className="text-center text-destructive py-12">
            Xatolik yuz berdi. Qayta urinib ko&apos;ring.
          </div>
        ) : items.length === 0 ? (
          <div className="text-center text-muted-foreground py-16">
            <MSIcon
              name="lightbulb"
              className="h-12 w-12 mx-auto mb-3 text-muted-foreground/40"
            />
            <p className="text-lg font-medium mb-1">
              {tab === "mine"
                ? "Tashabbuslar topilmadi"
                : "Ulashilgan tashabbuslar yo'q"}
            </p>
            {tab === "mine" && canCreate && (
              <p className="text-sm">
                Yangi tashabbus qo&apos;shish uchun tugmani bosing
              </p>
            )}
          </div>
        ) : (
          <div className="rounded-lg border bg-card overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-12 text-center">#</TableHead>
                  <TableHead>Nomi</TableHead>
                  <TableHead>Holat</TableHead>
                  {tab === "shared" && (
                    <TableHead>Muallif</TableHead>
                  )}
                  <TableHead className="hidden md:table-cell">Mazmun</TableHead>
                  <TableHead className="text-center w-16">
                    <MSIcon name="description" className="h-3.5 w-3.5 inline" />
                  </TableHead>
                  <TableHead className="hidden sm:table-cell w-36">
                    Sana
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((item, idx) => (
                  <TableRow
                    key={item.id}
                    className="cursor-pointer"
                    onClick={() => router.push(`/initiatives/${item.id}`)}
                  >
                    <TableCell className="text-center text-muted-foreground tabular-nums">
                      {page * pageSize + idx + 1}
                    </TableCell>
                    <TableCell className="font-medium max-w-[200px] truncate">
                      {item.title}
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={item.status} />
                    </TableCell>
                    {tab === "shared" && (
                      <TableCell className="text-sm text-muted-foreground">
                        {item.creator_name ?? "—"}
                      </TableCell>
                    )}
                    <TableCell className="hidden md:table-cell text-sm text-muted-foreground max-w-[320px] truncate">
                      {item.body_preview}
                    </TableCell>
                    <TableCell className="text-center text-sm">
                      {item.file_count || ""}
                    </TableCell>
                    <TableCell className="hidden sm:table-cell text-xs text-muted-foreground">
                      {new Date(item.created_at).toLocaleDateString("uz-UZ")}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}

        {/* Pagination */}
        {!isLoading && total > 0 && (
          <PaginationNav
            page={page}
            totalPages={totalPages}
            total={total}
            pageSize={pageSize}
            pageSizeOptions={PAGE_SIZE_OPTIONS}
            onChange={setPage}
            onPageSizeChange={(s) => {
              setPageSize(s);
              setPage(0);
            }}
          />
        )}
      </div>

      {/* Create dialog */}
      <InitiativeFormDialog
        open={showCreate}
        onOpenChange={setShowCreate}
        initiative={null}
        onSuccess={(initiative) => router.push(`/initiatives/${initiative.id}`)}
      />
    </div>
  );
}

// ─── PaginationNav ───────────────────────────────────────────────────────────

function PaginationNav({
  page,
  totalPages,
  total,
  pageSize,
  pageSizeOptions,
  onChange,
  onPageSizeChange,
}: {
  page: number;
  totalPages: number;
  total: number;
  pageSize: number;
  pageSizeOptions: readonly number[];
  onChange: (p: number) => void;
  onPageSizeChange: (s: number) => void;
}) {
  const from = total === 0 ? 0 : page * pageSize + 1;
  const to = Math.min(total, (page + 1) * pageSize);
  const pages = buildPageList(page, totalPages);

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 mt-6 pt-4 border-t">
      <div className="flex items-center gap-3">
        <span className="text-sm text-muted-foreground">
          {from}&ndash;{to} / {total}
        </span>
        <label className="flex items-center gap-1.5 text-sm text-muted-foreground">
          <span>Sahifada:</span>
          <select
            value={pageSize}
            onChange={(e) => onPageSizeChange(Number(e.target.value))}
            className="h-8 rounded-md border border-input bg-background px-2 text-sm"
          >
            {pageSizeOptions.map((opt) => (
              <option key={opt} value={opt}>
                {opt}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="flex items-center gap-1">
        <Button
          variant="outline"
          size="sm"
          disabled={page === 0}
          onClick={() => onChange(Math.max(0, page - 1))}
        >
          &larr; Oldingi
        </Button>
        {pages.map((p, idx) =>
          p === "..." ? (
            <span key={`gap-${idx}`} className="px-2 text-muted-foreground">
              &hellip;
            </span>
          ) : (
            <Button
              key={p}
              variant={p === page ? "default" : "outline"}
              size="sm"
              className="min-w-8 px-2"
              onClick={() => onChange(p)}
            >
              {p + 1}
            </Button>
          ),
        )}
        <Button
          variant="outline"
          size="sm"
          disabled={page >= totalPages - 1}
          onClick={() => onChange(Math.min(totalPages - 1, page + 1))}
        >
          Keyingi &rarr;
        </Button>
      </div>
    </div>
  );
}

function buildPageList(
  current: number,
  totalPages: number,
): Array<number | "..."> {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, i) => i);
  }
  const out: Array<number | "..."> = [0];
  const left = Math.max(1, current - 1);
  const right = Math.min(totalPages - 2, current + 1);
  if (left > 1) out.push("...");
  for (let i = left; i <= right; i++) out.push(i);
  if (right < totalPages - 2) out.push("...");
  out.push(totalPages - 1);
  return out;
}
