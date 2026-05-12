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
import { Card, CardContent } from "@/components/ui/card";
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
          <div className="space-y-3">
            {startups.map((startup) => (
              <StartupCard
                key={startup.id}
                startup={startup}
                onClick={() => router.push(`/startups/${startup.id}`)}
              />
            ))}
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

function StartupCard({
  startup,
  onClick,
}: {
  startup: StartupListItem;
  onClick: () => void;
}) {
  return (
    <Card
      className="cursor-pointer hover:shadow-md transition-shadow"
      onClick={onClick}
    >
      <CardContent className="py-4 px-5">
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <span className="font-medium truncate">{startup.title}</span>
              <StatusBadge status={startup.status} />
            </div>
            <p className="text-sm text-muted-foreground line-clamp-2 mb-2">
              {startup.idea_preview}
            </p>
            <div className="flex items-center gap-3 text-xs text-muted-foreground flex-wrap">
              {/* District */}
              {startup.district_name && (
                <span className="flex items-center gap-1">
                  <MapPin className="h-3 w-3" />
                  {startup.district_name}
                </span>
              )}
              {/* Links */}
              {startup.link_count > 0 && (
                <span className="flex items-center gap-1">
                  <LinkIcon className="h-3 w-3" />
                  {startup.link_count} ta havola
                </span>
              )}
              {/* Files */}
              {startup.file_count > 0 && (
                <span className="flex items-center gap-1">
                  <FileText className="h-3 w-3" />
                  {startup.file_count} ta fayl
                </span>
              )}
              {/* Members */}
              {startup.member_count > 0 && (
                <span className="flex items-center gap-1">
                  <Users className="h-3 w-3" />
                  {startup.member_count} a&apos;zo
                </span>
              )}
            </div>
          </div>
          {/* Avatar stack */}
          {startup.member_previews.length > 0 && (
            <div className="flex -space-x-2 shrink-0">
              {startup.member_previews.slice(0, 4).map((m, idx) => (
                <Avatar key={idx} name={m.name || "?"} />
              ))}
              {startup.member_count > 4 && (
                <span className="h-7 w-7 rounded-full bg-muted border-2 border-background flex items-center justify-center text-[10px] font-medium text-muted-foreground">
                  +{startup.member_count - 4}
                </span>
              )}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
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
