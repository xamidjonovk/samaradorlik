"use client";

import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { initiativesApi } from "@hokimiyat/shared/api";
import type { Initiative, InitiativeStatusChange } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge, INITIATIVE_STATUS_LABEL } from "../_components/StatusBadge";
import { InitiativeFormDialog } from "../_components/InitiativeFormDialog";
import { FileUploadZone } from "../_components/FileUploadZone";
import { DecideDialog } from "../_components/DecideDialog";
import { SharePanel } from "../_components/SharePanel";
import { ConfirmDeleteButton } from "../_components/ConfirmDeleteButton";
import { useHasPermission } from "@/hooks/use-permissions";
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

export default function InitiativeDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const { user } = useAuthStore();

  const [showEdit, setShowEdit] = useState(false);
  const [showDecide, setShowDecide] = useState(false);

  const { data: initiative, isLoading, isError } = useQuery({
    queryKey: ["initiative", params.id],
    queryFn: () =>
      initiativesApi.get(params.id).then((r) => r.data as Initiative),
    enabled: !!params.id,
  });

  const canApprove = useHasPermission("initiative:approve");
  const canShare = useHasPermission("initiative:share");
  const canManageFiles = useHasPermission("initiative:manage_files");

  const isCreator = !!user && !!initiative && initiative.creator_user_id === user.id;

  // Submit (draft → new): creator only
  const handleSubmit = async () => {
    if (!initiative) return;
    try {
      await initiativesApi.submit(initiative.id);
      qc.invalidateQueries({ queryKey: ["initiative", initiative.id] });
      qc.invalidateQueries({ queryKey: ["initiatives"] });
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      alert(axiosErr?.response?.data?.detail ?? "Xatolik yuz berdi.");
    }
  };

  // Delete: creator only, draft status
  const handleDelete = async () => {
    if (!initiative) return;
    try {
      await initiativesApi.remove(initiative.id);
      qc.invalidateQueries({ queryKey: ["initiatives"] });
      router.push("/initiatives");
    } catch {
      alert("O'chirishda xatolik yuz berdi.");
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

  if (isError || !initiative) {
    return (
      <div className="p-6 text-center">
        <p className="text-destructive text-lg">
          Tashabbus topilmadi yoki xatolik yuz berdi.
        </p>
        <Button
          variant="outline"
          className="mt-4"
          onClick={() => router.push("/initiatives")}
        >
          <MSIcon name="arrow_back" className="h-4 w-4 mr-1" />
          Orqaga
        </Button>
      </div>
    );
  }

  const isDraft = initiative.status === "draft";
  const isNew = initiative.status === "new";
  const isApproved = initiative.status === "approved";

  // Can edit: only creator when draft
  const canEdit = isCreator && isDraft;
  // Can delete: only creator when draft
  const canDelete = isCreator && isDraft;
  // Can submit: creator, draft status
  const canSubmit = isCreator && isDraft;
  // Can decide: dept head / approver permission, status=new
  const canDecide = canApprove && isNew;
  // Can share: share permission, status=approved
  const canShowSharePanel = canShare && isApproved;
  // Upload files: backend gates POST /files on `manage_files` alone — no
  // owner/draft requirement. Mirror that exactly so perm-holders get the UI.
  const canUploadFiles = canManageFiles;
  // Delete files: backend gates DELETE /files on owner + draft (no perm).
  const canDeleteFiles = isCreator && isDraft;

  return (
    <div className="max-w-4xl mx-auto px-6 py-6 space-y-8">
      {/* Back */}
      <Button
        variant="ghost"
        size="sm"
        onClick={() => router.push("/initiatives")}
      >
        <MSIcon name="arrow_back" className="h-4 w-4 mr-1" />
        Tashabbuslar
      </Button>

      {/* Header */}
      <div className="flex items-start gap-3">
        <div className="flex-1 min-w-0">
          <h1 className="text-2xl font-bold mb-2 break-words">
            {initiative.title}
          </h1>
          <div className="flex items-center gap-2 flex-wrap">
            <StatusBadge status={initiative.status} />
            {initiative.creator && (
              <span className="text-sm text-muted-foreground">
                {initiative.creator.full_name}
              </span>
            )}
            <span className="text-xs text-muted-foreground">
              {formatDate(initiative.created_at)}
            </span>
          </div>
        </div>

        {/* Action buttons */}
        <div className="flex gap-2 shrink-0 flex-wrap justify-end">
          {canSubmit && (
            <Button
              size="sm"
              onClick={handleSubmit}
              className="bg-blue-600 hover:bg-blue-700 text-white"
            >
              <MSIcon name="send" className="h-4 w-4 mr-1" />
              Ko&apos;rib chiqishga yuborish
            </Button>
          )}
          {canDecide && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => setShowDecide(true)}
            >
              <MSIcon name="gavel" className="h-4 w-4 mr-1" />
              Qaror qabul qilish
            </Button>
          )}
          {canEdit && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setShowEdit(true)}
            >
              <MSIcon name="edit" className="h-4 w-4 mr-1" />
              Tahrirlash
            </Button>
          )}
          {canDelete && (
            <ConfirmDeleteButton
              label="Tashabbusni o'chirish?"
              onConfirm={handleDelete}
            />
          )}
        </div>
      </div>

      {/* Body */}
      <section>
        <h2 className="text-lg font-semibold mb-2">Mazmun</h2>
        <p className="text-sm text-muted-foreground whitespace-pre-wrap leading-relaxed">
          {initiative.body}
        </p>
      </section>

      {/* Decide dialog (dept head action for status=new) */}
      {canDecide && (
        <DecideDialog
          open={showDecide}
          onOpenChange={setShowDecide}
          initiativeId={initiative.id}
        />
      )}

      {/* Share panel (dept head action for status=approved) */}
      {canShowSharePanel && (
        <section>
          <h2 className="text-lg font-semibold mb-3">Ulashish</h2>
          <SharePanel initiativeId={initiative.id} />
        </section>
      )}

      {/* Files */}
      <section>
        <h2 className="text-lg font-semibold mb-3">Fayllar</h2>
        <FileUploadZone
          initiativeId={initiative.id}
          existingFiles={initiative.files}
          canUpload={canUploadFiles}
          canDelete={canDeleteFiles}
        />
      </section>

      {/* Status history */}
      {initiative.status_changes.length > 0 && (
        <section>
          <h2 className="text-lg font-semibold mb-4">Status tarixi</h2>
          <StatusTimeline changes={initiative.status_changes} />
        </section>
      )}

      {/* Dialogs */}
      <InitiativeFormDialog
        open={showEdit}
        onOpenChange={setShowEdit}
        initiative={initiative}
      />
    </div>
  );
}

// ─── Status timeline ──────────────────────────────────────────────────────────

function StatusTimeline({
  changes,
}: {
  changes: InitiativeStatusChange[];
}) {
  return (
    <ol className="relative border-l border-border ml-3 space-y-6">
      {changes.map((change) => (
        <li key={change.id} className="ml-6">
          <span className="absolute flex items-center justify-center w-3 h-3 rounded-full -left-1.5 mt-1 bg-primary border-2 border-background" />
          <div className="text-sm">
            <p className="font-medium text-foreground">
              {change.from_status
                ? `${INITIATIVE_STATUS_LABEL[change.from_status] ?? change.from_status} → ${INITIATIVE_STATUS_LABEL[change.to_status] ?? change.to_status}`
                : `Yaratildi: ${INITIATIVE_STATUS_LABEL[change.to_status] ?? change.to_status}`}
            </p>
            {change.reason && (
              <p className="text-muted-foreground text-xs mt-0.5">
                {change.reason}
              </p>
            )}
            <p className="text-xs text-muted-foreground mt-1">
              {new Date(change.created_at).toLocaleDateString("uz-UZ", {
                year: "numeric",
                month: "short",
                day: "numeric",
                hour: "2-digit",
                minute: "2-digit",
              })}
            </p>
          </div>
        </li>
      ))}
    </ol>
  );
}
