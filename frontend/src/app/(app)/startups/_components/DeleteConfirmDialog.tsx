"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { startupsApi } from "@hokimiyat/shared/api";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";

interface DeleteConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  startupId: string;
  startupTitle: string;
  /** If true, redirects to /startups after delete (used from detail view) */
  redirectAfterDelete?: boolean;
  onDeleted?: () => void;
}

export function DeleteConfirmDialog({
  open,
  onOpenChange,
  startupId,
  startupTitle,
  redirectAfterDelete,
  onDeleted,
}: DeleteConfirmDialogProps) {
  const qc = useQueryClient();
  const router = useRouter();
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleDelete = async () => {
    setDeleting(true);
    setError(null);
    try {
      await startupsApi.remove(startupId);
      qc.invalidateQueries({ queryKey: ["startups"] });
      qc.removeQueries({ queryKey: ["startup", startupId] });
      onOpenChange(false);
      onDeleted?.();
      if (redirectAfterDelete) {
        router.push("/startups");
      }
    } catch {
      setError("O'chirishda xatolik yuz berdi.");
      setDeleting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>Startapni o&apos;chirish</DialogTitle>
        </DialogHeader>
        <p className="text-sm text-muted-foreground">
          <strong>&ldquo;{startupTitle}&rdquo;</strong> startapini o&apos;chirmoqchimisiz?
          Bu amalni bekor qilib bo&apos;lmaydi.
        </p>
        {error && <p className="text-sm text-destructive">{error}</p>}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={deleting}>
            Bekor qilish
          </Button>
          <Button variant="destructive" onClick={handleDelete} disabled={deleting}>
            {deleting ? "O'chirilmoqda..." : "O'chirish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
