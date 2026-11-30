"use client";
/* Dashboard ticker — /region/narx mahsulot narxlarining uzluksiz aylanuvchi lavhasi.
 * `dashboard:price_ticker` ruxsati bilan boshqariladi (default: admin).
 * Ma'lumotlar narxOverview endpointidan (region:view) keladi.
 * Bosilganda to'liq /region/narx tahliliga olib boradi. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useMemo } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { regionApi } from "@hokimiyat/shared/api";
import { MSIcon } from "@/components/ui/ms-icon";
import { fmt } from "@/lib/region/helpers";
import { cn } from "@/lib/utils";
import "./price-ticker.css";

type Product = {
  product_id: number;
  name: string;
  price: number | null;
  change_pct: number | null;
};

function TickerItem({ p }: { p: Product }) {
  const up = (p.change_pct ?? 0) > 0;
  const down = (p.change_pct ?? 0) < 0;
  return (
    <span className="inline-flex items-center gap-1.5 px-4 border-r border-border/60 last:border-r-0">
      <span className="text-xs font-medium text-foreground">{p.name}</span>
      <span className="text-xs font-mono tabular-nums text-muted-foreground">
        {fmt(p.price)}
      </span>
      <span
        className={cn(
          "inline-flex items-center gap-0.5 text-[11px] font-semibold tabular-nums",
          up && "text-destructive",
          down && "text-emerald-600",
          !up && !down && "text-muted-foreground",
        )}
      >
        <MSIcon
          name={up ? "trending_up" : down ? "trending_down" : "trending_flat"}
          width={13}
          height={13}
        />
        {p.change_pct != null
          ? `${p.change_pct > 0 ? "+" : ""}${p.change_pct}%`
          : "—"}
      </span>
    </span>
  );
}

export default function PriceTickerWidget({ className }: { className?: string }) {
  const { data, isError } = useQuery({
    queryKey: ["region", "narx", "overview", "ticker"],
    queryFn: () => regionApi.narxOverview().then((r: any) => r.data),
    staleTime: 5 * 60_000,
    retry: false,
  });

  const products: Product[] = useMemo(
    () => (data?.products ?? []).filter((p: Product) => p.price != null),
    [data],
  );

  // Hide silently if narx data isn't available — widget never blocks the dashboard.
  if (isError || (data && products.length === 0)) return null;

  // Duration scales with item count so scroll speed stays roughly constant.
  const duration = Math.max(24, products.length * 3.2);

  return (
    <div
      className={cn(
        "group flex items-center min-w-0 rounded-lg border bg-card overflow-hidden",
        className,
      )}
    >
      <a
        href="https://narxtahlil.uz/"
        target="_blank"
        rel="noopener noreferrer"
        title="narxtahlil.uz saytini yangi oynada ochish"
        className="flex items-center gap-1.5 shrink-0 self-stretch px-3 py-2 bg-primary/10 text-primary border-r hover:bg-primary/15"
      >
        <MSIcon name="payments" width={15} height={15} />
        <span className="text-xs font-semibold whitespace-nowrap">Narxlar</span>
      </a>

      <Link
        href="/region/narx"
        title="Narx monitoringini ochish"
        className="flex min-w-0 flex-1 self-stretch items-center"
      >
        {!data ? (
          <span className="px-4 py-2 text-xs text-muted-foreground">Yuklanmoqda…</span>
        ) : (
          <div
            className="price-ticker flex-1 min-w-0 py-2"
            style={{ ["--ticker-duration" as any]: `${duration}s` }}
          >
            <div className="price-ticker__track">
              {[...products, ...products].map((p, i) => (
                <TickerItem key={`${p.product_id}-${i}`} p={p} />
              ))}
            </div>
          </div>
        )}

        <span className="shrink-0 px-2.5 text-muted-foreground group-hover:text-primary transition-colors">
          <MSIcon name="arrow_forward" width={16} height={16} />
        </span>
      </Link>
    </div>
  );
}
