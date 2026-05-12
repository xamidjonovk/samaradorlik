"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Search, Plus, Link as LinkIcon, FileText, Users, MapPin } from "lucide-react";
import { startupsApi } from "@hokimiyat/shared/api";
import type { StartupListItem, StartupStatus } from "@hokimiyat/shared/types";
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

const STATUS_FILTERS: { value: StartupStatus | "all"; label: string }[] = [
  { value: "all", label: "Hammasi" },
  { value: "idea", label: "G'oya" },
  { value: "mvp", label: "MVP" },
  { value: "dev", label: "Dev" },
  { value: "prod", label: "Prod" },
];

const PAGE_SIZE = 20;

export default function StartupsPage() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [searchRaw, setSearchRaw] = useState(searchParams.get("q") ?? "");
  const [statusFilter, setStatusFilter] = useState<StartupStatus | "all">(
    (searchParams.get("status") as StartupStatus | null) ?? "all",
  );
  const [page, setPage] = useState(0);
  const [showCreate, setShowCreate] = useState(false);
  const canCreate = useHasPermission("startup:create");

  const q = useDebounce(searchRaw, 300);

  // Sync URL
  useEffect(() => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (statusFilter !== "all") params.set("status", statusFilter);
    if (page > 0) params.set("page", String(page));
    const qs = params.toString();
    router.replace(`/startups${qs ? `?${qs}` : ""}`, { scroll: false });
  }, [q, statusFilter, page, router]);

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
    limit: PAGE_SIZE,
    offset: page * PAGE_SIZE,
  };
  if (q) queryParams.q = q;
  if (statusFilter !== "all") queryParams.status = statusFilter;

  const { data, isLoading, isError } = useQuery({
    queryKey: ["startups", queryParams],
    queryFn: () => startupsApi.list(queryParams).then((r) => r.data as StartupListItem[]),
    placeholderData: (prev) => prev,
  });

  const startups = data ?? [];

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b bg-background sticky top-0 z-10">
        <h1 className="text-xl font-semibold">Startaplar</h1>
        {canCreate && (
          <Button size="sm" onClick={() => setShowCreate(true)}>
            <Plus className="h-4 w-4 mr-1" />
            Yangi startup
          </Button>
        )}
      </div>

      {/* Filters */}
      <div className="px-6 py-3 flex flex-col gap-3 border-b bg-background">
        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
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
                  <TableHead>Nomi</TableHead>
                  <TableHead>Bosqich</TableHead>
                  <TableHead>Tuman</TableHead>
                  <TableHead className="hidden md:table-cell">G&apos;oya</TableHead>
                  <TableHead className="text-center w-16">
                    <LinkIcon className="h-3.5 w-3.5 inline" />
                  </TableHead>
                  <TableHead className="text-center w-16">
                    <FileText className="h-3.5 w-3.5 inline" />
                  </TableHead>
                  <TableHead className="text-center w-24">
                    <Users className="h-3.5 w-3.5 inline" />
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {startups.map((startup) => (
                  <TableRow
                    key={startup.id}
                    className="cursor-pointer"
                    onClick={() => router.push(`/startups/${startup.id}`)}
                  >
                    <TableCell className="font-medium max-w-[220px] truncate">
                      {startup.title}
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={startup.status} />
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {startup.district_name ? (
                        <span className="flex items-center gap-1">
                          <MapPin className="h-3 w-3" />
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
        {!isLoading && startups.length > 0 && (
          <div className="flex items-center justify-between mt-6 pt-4 border-t">
            <Button
              variant="outline"
              size="sm"
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              Oldingi
            </Button>
            <span className="text-sm text-muted-foreground">
              Sahifa {page + 1}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={startups.length < PAGE_SIZE}
              onClick={() => setPage((p) => p + 1)}
            >
              Keyingi
            </Button>
          </div>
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
