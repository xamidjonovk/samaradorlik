"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Plus, X } from "lucide-react";
import { startupsApi } from "@hokimiyat/shared/api";
import type { StartupLink } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";

interface LinksPanelProps {
  startupId: string;
  links: StartupLink[];
  canManage: boolean;
}

export function LinksPanel({ startupId, links, canManage }: LinksPanelProps) {
  const qc = useQueryClient();
  const [showAdd, setShowAdd] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleRemove = async (linkId: string) => {
    try {
      await startupsApi.removeLink(startupId, linkId);
      qc.invalidateQueries({ queryKey: ["startup", startupId] });
    } catch {
      setError("Havolani o'chirishda xatolik.");
    }
  };

  return (
    <div className="space-y-2">
      {links.length === 0 && !canManage && (
        <p className="text-sm text-muted-foreground">Havolalar yo&apos;q.</p>
      )}

      {links.map((link) => (
        <div
          key={link.id}
          className="flex items-center gap-2 p-2 rounded-lg border bg-card"
        >
          <ExternalLink className="h-4 w-4 text-primary shrink-0" />
          <a
            href={link.url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex-1 text-sm text-primary hover:underline truncate"
          >
            {link.label || link.url}
          </a>
          {canManage && (
            <Button
              variant="ghost"
              size="sm"
              className="h-7 w-7 p-0 text-destructive hover:text-destructive shrink-0"
              onClick={() => handleRemove(link.id)}
            >
              <X className="h-3 w-3" />
            </Button>
          )}
        </div>
      ))}

      {canManage && (
        <Button
          variant="outline"
          size="sm"
          onClick={() => setShowAdd(true)}
          className="w-full"
        >
          <Plus className="h-4 w-4 mr-1" />
          Havola qo&apos;shish
        </Button>
      )}

      {error && <p className="text-sm text-destructive">{error}</p>}

      <AddLinkDialog
        open={showAdd}
        onOpenChange={setShowAdd}
        startupId={startupId}
        onSuccess={() => qc.invalidateQueries({ queryKey: ["startup", startupId] })}
      />
    </div>
  );
}

function AddLinkDialog({
  open,
  onOpenChange,
  startupId,
  onSuccess,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  startupId: string;
  onSuccess: () => void;
}) {
  const [url, setUrl] = useState("");
  const [label, setLabel] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reset = () => {
    setUrl("");
    setLabel("");
    setError(null);
  };

  const handleOpenChange = (o: boolean) => {
    if (!o) reset();
    onOpenChange(o);
  };

  const handleSubmit = async () => {
    const trimmed = url.trim();
    if (!trimmed) {
      setError("Havola URL majburiy");
      return;
    }
    try {
      new URL(trimmed);
    } catch {
      setError("To'g'ri URL kiriting (https://...)");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await startupsApi.addLink(startupId, {
        url: trimmed,
        label: label.trim() || null,
      });
      onSuccess();
      handleOpenChange(false);
    } catch (e: unknown) {
      const err = e as { response?: { status?: number; data?: { detail?: string } } };
      const detail = err?.response?.data?.detail;
      setError(
        err?.response?.status === 403
          ? "Sizda havola qo'shish huquqi yo'q."
          : typeof detail === "string"
            ? detail
            : "Xatolik yuz berdi. Qayta urinib ko'ring.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Havola qo&apos;shish</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-1">
            <Label htmlFor="al-url">URL *</Label>
            <Input
              id="al-url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://github.com/..."
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="al-label">Nomi (ixtiyoriy)</Label>
            <Input
              id="al-label"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="GitHub repo"
            />
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => handleOpenChange(false)} disabled={saving}>
            Bekor qilish
          </Button>
          <Button onClick={handleSubmit} disabled={saving}>
            {saving ? "Qo'shilmoqda..." : "Qo'shish"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
