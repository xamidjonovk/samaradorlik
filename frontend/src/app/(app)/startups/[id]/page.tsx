"use client";

import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ExternalLink,
  Users,
  Pencil,
  Trash2,
  ArrowRight,
} from "lucide-react";
import { startupsApi } from "@hokimiyat/shared/api";
import type { Startup, StartupStatusChange } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "../_components/StatusBadge";
import { StartupFormDialog } from "../_components/StartupFormDialog";
import { DeleteConfirmDialog } from "../_components/DeleteConfirmDialog";
import { StatusTransitionDialog } from "../_components/StatusTransitionDialog";
import { FileUploadZone } from "../_components/FileUploadZone";
import { MembersPanel } from "../_components/MembersPanel";
import { useAuthStore } from "@/store/authStore";

function formatDate(iso: string) {
  return new Date(iso).toLocaleDateString("uz-UZ", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}


export default function StartupDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const [showEdit, setShowEdit] = useState(false);
  const [showDelete, setShowDelete] = useState(false);
  const [showStatus, setShowStatus] = useState(false);

  const { data: startup, isLoading, isError } = useQuery({
    queryKey: ["startup", params.id],
    queryFn: () => startupsApi.get(params.id).then((r) => r.data as Startup),
    enabled: !!params.id,
  });

  // Simple permission: super_admin/rahbar can always edit; others we show buttons for members
  const canEdit =
    user?.role === "super_admin" ||
    user?.role === "rahbar" ||
    (user?.role === "bolim_boshlighi" &&
      startup?.department_id === user?.department_id) ||
    (user?.role === "xodim" &&
      startup?.members.some((m) => m.user_id === user?.id));
  const canDelete =
    user?.role === "super_admin" ||
    user?.role === "rahbar" ||
    (user?.role === "bolim_boshlighi" &&
      startup?.department_id === user?.department_id);
  const canManageMembers =
    user?.role === "super_admin" ||
    user?.role === "rahbar" ||
    (user?.role === "bolim_boshlighi" &&
      startup?.department_id === user?.department_id);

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
          <div className="flex items-center gap-2 flex-wrap">
            <StatusBadge status={startup.status} />
            {canEdit && startup.status !== "prod" && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowStatus(true)}
              >
                <ArrowRight className="h-3 w-3 mr-1" />
                Keyingi bosqich
              </Button>
            )}
          </div>
        </div>
        <div className="flex gap-2 shrink-0">
          {canEdit && (
            <Button variant="outline" size="sm" onClick={() => setShowEdit(true)}>
              <Pencil className="h-4 w-4 mr-1" />
              Tahrirlash
            </Button>
          )}
          {canDelete && (
            <Button
              variant="outline"
              size="sm"
              className="text-destructive hover:text-destructive"
              onClick={() => setShowDelete(true)}
            >
              <Trash2 className="h-4 w-4 mr-1" />
              O&apos;chirish
            </Button>
          )}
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
      <section>
        <h2 className="text-lg font-semibold mb-3">Fayllar</h2>
        <FileUploadZone
          startupId={startup.id}
          existingFiles={startup.files}
          canEdit={!!canEdit}
        />
      </section>

      {/* Members */}
      <section>
        <h2 className="text-lg font-semibold mb-3">
          <Users className="inline h-5 w-5 mr-1 align-text-bottom" />
          Jamoa
        </h2>
        <MembersPanel
          startupId={startup.id}
          members={startup.members}
          canManage={!!canManageMembers}
        />
      </section>

      {/* Status Timeline */}
      {startup.status_changes.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold mb-4">Status tarixi</h2>
          <TimelineRail changes={startup.status_changes} />
        </section>
      )}

      {/* Dialogs */}
      <StartupFormDialog
        open={showEdit}
        onOpenChange={setShowEdit}
        startup={startup}
      />
      <DeleteConfirmDialog
        open={showDelete}
        onOpenChange={setShowDelete}
        startupId={startup.id}
        startupTitle={startup.title}
        redirectAfterDelete
      />
      <StatusTransitionDialog
        open={showStatus}
        onOpenChange={setShowStatus}
        startup={startup}
      />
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
