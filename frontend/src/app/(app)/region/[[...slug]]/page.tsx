import RegionAnalyticsClient from "@/components/region/RegionAnalyticsClient";

/**
 * /region — Toshkent viloyati hududiy analitik platforma.
 *
 * Catch-all route: the sidebar submenu deep-links each tab to a sub-path
 * (e.g. /region/map, /region/block/2). The slug is resolved to the active
 * tab and handed to the client shell. Page-level visibility + the API are
 * both gated by the `region:view` permission.
 */
function tabFromSlug(slug?: string[]): string {
  if (!slug || slug.length === 0) return "overview";
  if (slug[0] === "block") return "block" + (slug[1] || "1");
  return slug[0];
}

export default async function RegionPage({
  params,
}: {
  params: Promise<{ slug?: string[] }>;
}) {
  const { slug } = await params;
  return <RegionAnalyticsClient initialTab={tabFromSlug(slug)} />;
}
