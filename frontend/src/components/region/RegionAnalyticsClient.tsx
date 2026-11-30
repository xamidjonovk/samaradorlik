"use client";
/* ECharts faqat brauzerda yuklanishi uchun ssr:false bilan dinamik import.
 * (RegionAnalytics echarts ni import qiladi — SSR paytida yuklanmasligi kerak.) */
import dynamic from "next/dynamic";

const RegionAnalytics = dynamic(() => import("./RegionAnalytics"), {
  ssr: false,
  loading: () => (
    <div className="flex min-h-[60vh] items-center justify-center">
      <div className="h-9 w-9 animate-spin rounded-full border-2 border-muted-foreground/30 border-t-primary" />
    </div>
  ),
});

export default function RegionAnalyticsClient({ initialTab }: { initialTab: string }) {
  return <RegionAnalytics initialTab={initialTab} />;
}
