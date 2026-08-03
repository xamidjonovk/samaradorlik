"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type { DashboardTicketCategory } from "@hokimiyat/shared/types";

import { Card, CardContent } from "@/components/ui/card";
import { MSIcon } from "@/components/ui/ms-icon";
import { Skeleton } from "@/components/ui/skeleton";

//: Route segment for the null-category bucket. The API represents it as an
//: absent category_id, but a URL needs something to carry.
export const UNCATEGORIZED_SLUG = "kategoriyasiz";

export function categoryHref(id?: string | null): string {
  return `/dashboard-summaries/${id ?? UNCATEGORIZED_SLUG}`;
}

export function SummaryTickets() {
  const { data: categories, isLoading } = useQuery({
    queryKey: ["dashboard-ticket-categories"],
    queryFn: () =>
      dashboardFilesApi
        .ticketCategories()
        .then((r) => r.data as DashboardTicketCategory[]),
  });

  return (
    <Card className="rounded-[20px]">
      <CardContent className="p-4 sm:p-5 space-y-4">
        <div className="flex items-center gap-2">
          <MSIcon name="sticky_note_2" className="h-5 w-5 text-muted-foreground" />
          <h2 className="text-base flex-1 min-w-0">Hisobotlar</h2>
        </div>

        {isLoading ? (
          <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-24 rounded-[16px]" />
            ))}
          </div>
        ) : (categories ?? []).length === 0 ? (
          <p className="text-sm py-6 text-center">
            Hali tasdiqlangan xulosa yo&apos;q
          </p>
        ) : (
          // Never more than 4 across; narrower screens fall back to 2 and 1.
          <div className="grid gap-3 grid-cols-1 sm:grid-cols-2 lg:grid-cols-4">
            {(categories ?? []).map((c) => (
              <Link
                key={c.id ?? UNCATEGORIZED_SLUG}
                href={categoryHref(c.id)}
                className="rounded-[16px] border p-4 bg-background hover:bg-muted/40 transition-colors"
              >
                <div className="flex items-start gap-2">
                  <MSIcon name="folder" className="h-5 w-5 shrink-0 mt-0.5" />
                  <span className="flex-1 min-w-0 break-words">{c.name}</span>
                  <MSIcon name="chevron_right" className="h-4 w-4 shrink-0 mt-0.5" />
                </div>
                <p className="text-sm mt-2">{c.ticket_count} ta xulosa</p>
              </Link>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export default SummaryTickets;
