"use client";

import { useParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ExternalLink,
  FileText,
  FileImage,
  Presentation,
  Users,
  Download,
} from "lucide-react";
import { startupsApi } from "@hokimiyat/shared/api";
import type { Startup, StartupStatusChange } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "../_components/StatusBadge";

function formatDate(iso: string) {
  return new Date(iso).toLocaleDateString("uz-UZ", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function FileIcon({ contentType }: { contentType: string }) {
  if (contentType.startsWith("image/")) return <FileImage className="h-4 w-4 text-blue-500" />;
  if (contentType.includes("pdf")) return <FileText className="h-4 w-4 text-red-500" />;
  if (contentType.includes("presentation") || contentType.includes("powerpoint"))
    return <Presentation className="h-4 w-4 text-orange-500" />;
  return <FileText className="h-4 w-4 text-muted-foreground" />;
}

function Avatar({ name }: { name: string }) {
  const initials = (name || "?")
    .split(" ")
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  return (
    <span className="h-9 w-9 rounded-full bg-primary text-primary-foreground flex items-center justify-center text-xs font-semibold shrink-0">
      {initials}
    </span>
  );
}

export default function StartupDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();

  const { data: startup, isLoading, isError } = useQuery({
    queryKey: ["startup", params.id],
    queryFn: () => startupsApi.get(params.id).then((r) => r.data as Startup),
    enabled: !!params.id,
  });

  const handleDownload = async (fileId: string) => {
    try {
      const res = await startupsApi.getFileUrl(params.id, fileId);
      const { url } = res.data as { url: string; filename: string };
      window.open(url, "_blank");
    } catch {
      // silently fail — presigned URL error is rare
    }
  };

  if (isLoading) {
    return (
      <div className="p-6 space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-32" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }

  if (isError || !startup) {
    return (
      <div className="p-6 text-center">
        <p className="text-destructive text-lg">Startup topilmadi yoki xatolik yuz berdi.</p>
        <Button variant="outline" className="mt-4" onClick={() => router.push("/startups")}>
          <ArrowLeft className="h-4 w-4 mr-1" />
          Orqaga
        </Button>
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto px-6 py-6 space-y-8">
      {/* Back button */}
      <Button variant="ghost" size="sm" onClick={() => router.push("/startups")}>
        <ArrowLeft className="h-4 w-4 mr-1" />
        Startaplar
      </Button>

      {/* Header */}
      <div className="flex items-start gap-3">
        <div className="flex-1">
          <h1 className="text-2xl font-bold mb-2">{startup.title}</h1>
          <StatusBadge status={startup.status} />
        </div>
      </div>

      {/* Description */}
      <section>
        <h2 className="text-lg font-semibold mb-2">G&apos;oya</h2>
        <p className="text-sm text-muted-foreground whitespace-pre-wrap leading-relaxed">
          {startup.idea}
        </p>
      </section>

      {/* Links */}
      {startup.links.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold mb-3">Havolalar</h2>
          <ul className="space-y-2">
            {startup.links.map((link) => (
              <li key={link.id}>
                <a
                  href={link.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-sm text-primary hover:underline"
                >
                  <ExternalLink className="h-3 w-3" />
                  {link.label || link.url}
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Files */}
      {startup.files.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold mb-3">Fayllar</h2>
          <ul className="space-y-2">
            {startup.files.map((file) => (
              <li
                key={file.id}
                className="flex items-center gap-3 p-3 rounded-lg border bg-muted/30 hover:bg-muted/60 transition-colors"
              >
                <FileIcon contentType={file.content_type} />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium truncate">{file.filename}</p>
                  <p className="text-xs text-muted-foreground">{formatBytes(file.size_bytes)}</p>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => handleDownload(file.id)}
                >
                  <Download className="h-4 w-4" />
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Members */}
      {startup.members.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold mb-3">
            <Users className="inline h-5 w-5 mr-1 align-text-bottom" />
            Jamoa
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {startup.members.map((member) => (
              <div
                key={member.id}
                className="flex items-start gap-3 p-3 rounded-lg border bg-card"
              >
                <Avatar name={member.user?.full_name || "?"} />
                <div className="flex-1 min-w-0">
                  <p className="font-medium text-sm">
                    {member.user?.full_name || member.user_id}
                  </p>
                  <p className="text-xs text-primary font-medium">{member.role_label}</p>
                  {member.bio && (
                    <p className="text-xs text-muted-foreground mt-1 line-clamp-2">
                      {member.bio}
                    </p>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Status Timeline */}
      {startup.status_changes.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold mb-4">Status tarixi</h2>
          <TimelineRail changes={startup.status_changes} />
        </section>
      )}
    </div>
  );
}

function TimelineRail({ changes }: { changes: StartupStatusChange[] }) {
  const STATUS_LABEL: Record<string, string> = {
    idea: "G'oya",
    mvp: "MVP",
    dev: "Dev",
    prod: "Prod",
  };

  return (
    <ol className="relative border-l border-border ml-3 space-y-6">
      {changes.map((change) => (
        <li key={change.id} className="ml-6">
          <span className="absolute flex items-center justify-center w-3 h-3 rounded-full -left-1.5 mt-1 bg-primary border-2 border-background" />
          <div className="text-sm">
            <p className="font-medium text-foreground">
              {change.from_status
                ? `${STATUS_LABEL[change.from_status] ?? change.from_status} → ${STATUS_LABEL[change.to_status] ?? change.to_status}`
                : `Yaratildi: ${STATUS_LABEL[change.to_status] ?? change.to_status}`}
            </p>
            {change.note && (
              <p className="text-muted-foreground text-xs mt-0.5">{change.note}</p>
            )}
            <p className="text-xs text-muted-foreground mt-1">
              {formatDate(change.created_at)}
            </p>
          </div>
        </li>
      ))}
    </ol>
  );
}
