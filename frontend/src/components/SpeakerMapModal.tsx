/**
 * SpeakerMapModal — map diarized speaker IDs to system users.
 * Opens from the review page when a session has multiple speakers.
 * Projects: projects-c299
 */
"use client";

import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { AssigneeAutocomplete } from "@/components/AssigneeAutocomplete";
import { mapSpeakers } from "@/lib/reviewApi";
import type { User } from "@hokimiyat/shared/types";

interface SpeakerMapModalProps {
  sessionId: string;
  speakerIds: string[];
  open: boolean;
  onClose: () => void;
  onSaved: (mapping: Record<string, string>) => void;
}

export function SpeakerMapModal({
  sessionId,
  speakerIds,
  open,
  onClose,
  onSaved,
}: SpeakerMapModalProps) {
  const [selections, setSelections] = useState<Record<string, User | null>>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function setUser(speakerId: string, user: User | null) {
    setSelections((prev) => ({ ...prev, [speakerId]: user }));
  }

  async function handleSave() {
    setSaving(true);
    setError(null);
    try {
      const mappings = speakerIds.map((sid) => ({
        speaker_id: sid,
        user_id: selections[sid]?.id ?? null,
        custom_name: null,
      }));
      await mapSpeakers(sessionId, mappings);
      const nameMap: Record<string, string> = {};
      for (const sid of speakerIds) {
        const u = selections[sid];
        if (u) nameMap[sid] = u.full_name;
      }
      onSaved(nameMap);
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Spikerni aniqlash</DialogTitle>
        </DialogHeader>

        <div className="space-y-4 py-2">
          <p className="text-xs text-muted-foreground">
            Har bir spikerni tizim foydalanuvchisiga bog&apos;lang.
          </p>
          {speakerIds.map((sid) => (
            <div key={sid} className="space-y-1">
              <p className="text-sm font-medium">{sid}</p>
              <AssigneeAutocomplete
                value={selections[sid] ?? null}
                onChange={(u) => setUser(sid, u)}
                placeholder="Foydalanuvchi qidirish..."
              />
            </div>
          ))}
          {error && <p className="text-xs text-destructive">{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={saving}>
            Bekor qilish
          </Button>
          <Button onClick={handleSave} disabled={saving}>
            {saving ? "Saqlanmoqda..." : "Saqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
