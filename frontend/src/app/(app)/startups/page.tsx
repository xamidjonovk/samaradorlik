"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { startupsApi } from "@hokimiyat/shared/api";
import type { StartupListItem, StartupListResponse, StartupStatus } from "@hokimiyat/shared/types";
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
import { StartupFormDialog } from "./_components/StartupFormDialog";
import { useHasPermission } from "@/hooks/use-permissions";
import { useDebounce } from "@/hooks/use-debounce";
import { MobileFilterBar } from "@/components/ui/mobile-filter-bar";

const STATUS_FILTERS: { value: StartupStatus | "all"; label: string }[] = [
  { value: "all", label: "Hammasi" },
  { value: "idea", label: "G'oya" },
  { value: "mvp", label: "MVP" },
  { value: "dev", label: "Dev" },
  { value: "prod", label: "Prod" },
];

const PAGE_SIZE_OPTIONS = [10, 15, 25, 50] as const;
const DEFAULT_PAGE_SIZE = 15;

export default function StartupsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [searchRaw, setSearchRaw] = useState(searchParams.get("q") ?? "");
  const [statusFilter, setStatusFilter] = useState<StartupStatus | "all">(
    (searchParams.get("status") as StartupStatus | null) ?? "all",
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
  const canCreate = useHasPermission("startup:create");

  const q = useDebounce(searchRaw, 300);

  // Sync URL
  useEffect(() => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (statusFilter !== "all") params.set("status", statusFilter);
    if (page > 0) params.set("page", String(page));
    if (pageSize !== DEFAULT_PAGE_SIZE) params.set("size", String(pageSize));
    const qs = params.toString();
    router.replace(`/startups${qs ? `?${qs}` : ""}`, { scroll: false });
  }, [q, statusFilter, page, pageSize, router]);

  // Reset page on filter change
  const handleStatusFilter = useCallback((val: StartupStatus | "all") => {
    setStatusFilter(val);
    setPage(0);
  }, []);

  const handleSearch = useCallback((val: string) => {
    setSearchRaw(val);
    setPage(0);
  }, []);

  const queryParams: Record<string, unknown> = {
    limit: pageSize,
    offset: page * pageSize,
  };
  if (q) queryParams.q = q;
  if (statusFilter !== "all") queryParams.status = statusFilter;

  const { data, isLoading, isError } = useQuery({
    queryKey: ["startups", queryParams],
    queryFn: () => startupsApi.list(queryParams).then((r) => r.data as StartupListResponse),
    placeholderData: (prev) => prev,
  });

  const startups: StartupListItem[] = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b bg-background sticky top-0 z-10">
        <h1 className="text-xl font-semibold">Startaplar</h1>
        {canCreate && (
          <Button size="sm" onClick={() => setShowCreate(true)}>
            <MSIcon name="add" className="h-4 w-4 mr-1" />
            Yangi startup
          </Button>
        )}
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
            <MSIcon name="search" className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input
              value={searchRaw}
              onChange={(e) => handleSearch(e.target.value)}
              placeholder="Startap nomi yoki g'oyasi bo'yicha qidirish..."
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
              <Skeleton key={i} className="h-24 w-full rounded-lg" />
            ))}
          </div>
        ) : isError ? (
          <div className="text-center text-destructive py-12">
            Xatolik yuz berdi. Qayta urinib ko&apos;ring.
          </div>
        ) : startups.length === 0 ? (
          <div className="text-center text-muted-foreground py-16">
            <p className="text-lg font-medium mb-1">Startaplar topilmadi</p>
            <p className="text-sm">Yangi startup qo&apos;shish uchun tugmani bosing</p>
          </div>
        ) : (
          <div className="rounded-lg border bg-card overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-12 text-center">#</TableHead>
                  <TableHead>Nomi</TableHead>
                  <TableHead>Bosqich</TableHead>
                  <TableHead>Tuman</TableHead>
                  <TableHead className="hidden md:table-cell">G&apos;oya</TableHead>
                  <TableHead className="text-center w-16">
                    <MSIcon name="link" className="h-3.5 w-3.5 inline" />
                  </TableHead>
                  <TableHead className="text-center w-16">
                    <MSIcon name="description" className="h-3.5 w-3.5 inline" />
                  </TableHead>
                  <TableHead className="text-center w-24">
                    <MSIcon name="group" className="h-3.5 w-3.5 inline" />
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {startups.map((startup, idx) => (
                  <TableRow
                    key={startup.id}
                    className="cursor-pointer"
                    onClick={() => router.push(`/startups/${startup.id}`)}
                  >
                    <TableCell className="text-center text-muted-foreground tabular-nums">
                      {page * pageSize + idx + 1}
                    </TableCell>
                    <TableCell className="font-medium max-w-[220px] truncate">
                      {startup.title}
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={startup.status} />
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {startup.district_name ? (
                        <span className="flex items-center gap-1">
                          <MSIcon name="location_on" className="h-3 w-3" />
                          {startup.district_name}
                        </span>
                      ) : (
                        <span className="text-muted-foreground/60">—</span>
                      )}
                    </TableCell>
                    <TableCell className="hidden md:table-cell text-sm text-muted-foreground max-w-[320px] truncate">
                      {startup.idea_preview}
                    </TableCell>
                    <TableCell className="text-center text-sm">
                      {startup.link_count || ""}
                    </TableCell>
                    <TableCell className="text-center text-sm">
                      {startup.file_count || ""}
                    </TableCell>
                    <TableCell>
                      {startup.member_previews.length > 0 ? (
                        <div className="flex -space-x-2 justify-center">
                          {startup.member_previews.slice(0, 3).map((m, idx) => (
                            <Avatar key={idx} name={m.name || "?"} />
                          ))}
                          {startup.member_count > 3 && (
                            <span className="h-6 w-6 rounded-full bg-muted border-2 border-background flex items-center justify-center text-[10px] font-medium text-muted-foreground">
                              +{startup.member_count - 3}
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="text-muted-foreground/60 text-sm">—</span>
                      )}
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
      <StartupFormDialog
        open={showCreate}
        onOpenChange={setShowCreate}
        startup={null}
        onSuccess={(s) => router.push(`/startups/${s.id}`)}
      />
    </div>
  );
}

function Avatar({ name }: { name: string }) {
  const initials = name
    .split(" ")
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  return (
    <span className="h-7 w-7 rounded-full bg-primary text-primary-foreground border-2 border-background flex items-center justify-center text-[10px] font-semibold">
      {initials}
    </span>
  );
}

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
          {from}–{to} / {total}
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
          ← Oldingi
        </Button>
        {pages.map((p, idx) =>
          p === "..." ? (
            <span key={`gap-${idx}`} className="px-2 text-muted-foreground">…</span>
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
          Keyingi →
        </Button>
      </div>
    </div>
  );
}

function buildPageList(current: number, totalPages: number): Array<number | "..."> {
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
