"use client";

import { useState, useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { X, Plus, Pencil } from "lucide-react";
import { startupsApi, usersApi } from "@hokimiyat/shared/api";
import type { StartupMember } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

interface UserOption {
  id: string;
  full_name: string;
  role: string;
}

interface MembersPanelProps {
  startupId: string;
  members: StartupMember[];
  canManage: boolean;
}

export function MembersPanel({ startupId, members, canManage }: MembersPanelProps) {
  const qc = useQueryClient();
  const [showAdd, setShowAdd] = useState(false);
  const [editTarget, setEditTarget] = useState<StartupMember | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleRemove = async (memberId: string) => {
    try {
      await startupsApi.removeMember(startupId, memberId);
      qc.invalidateQueries({ queryKey: ["startup", startupId] });
    } catch {
      setError("A'zoni o'chirishda xatolik.");
    }
  };

  return (
    <div className="space-y-3">
      {members.map((m) => (
        <div
          key={m.id}
          className="flex items-start gap-3 p-3 rounded-lg border bg-card"
        >
          <MemberAvatar name={m.user?.full_name || "?"} />
          <div className="flex-1 min-w-0">
            <p className="font-medium text-sm">{m.user?.full_name || m.user_id}</p>
            <p className="text-xs text-primary">{m.role_label}</p>
            {m.bio && <p className="text-xs text-muted-foreground mt-1 line-clamp-2">{m.bio}</p>}
          </div>
          {canManage && (
            <div className="flex gap-1 shrink-0">
              <Button
                variant="ghost"
                size="sm"
                className="h-7 w-7 p-0"
                onClick={() => setEditTarget(m)}
              >
                <Pencil className="h-3 w-3" />
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="h-7 w-7 p-0 text-destructive hover:text-destructive"
                onClick={() => handleRemove(m.id)}
              >
                <X className="h-3 w-3" />
              </Button>
            </div>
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
          A&apos;zo qo&apos;shish
        </Button>
      )}

      {error && <p className="text-sm text-destructive">{error}</p>}

      {/* Add member dialog */}
      <AddMemberDialog
        open={showAdd}
        onOpenChange={setShowAdd}
        startupId={startupId}
        existingUserIds={members.map((m) => m.user_id)}
        onSuccess={() => qc.invalidateQueries({ queryKey: ["startup", startupId] })}
      />

      {/* Edit member dialog */}
      {editTarget && (
        <EditMemberDialog
          open={!!editTarget}
          onOpenChange={(o) => { if (!o) setEditTarget(null); }}
          startupId={startupId}
          member={editTarget}
          onSuccess={() => {
            qc.invalidateQueries({ queryKey: ["startup", startupId] });
            setEditTarget(null);
          }}
        />
      )}
    </div>
  );
}

function MemberAvatar({ name }: { name: string }) {
  const initials = name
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

function AddMemberDialog({
  open,
  onOpenChange,
  startupId,
  existingUserIds,
  onSuccess,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  startupId: string;
  existingUserIds: string[];
  onSuccess: () => void;
}) {
  const [users, setUsers] = useState<UserOption[]>([]);
  const [selectedUserId, setSelectedUserId] = useState("");
  const [roleLabel, setRoleLabel] = useState("");
  const [bio, setBio] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    usersApi
      .list({ is_active: true })
      .then((r) => {
        const all = (r.data as UserOption[]).filter(
          (u) => !existingUserIds.includes(u.id),
        );
        setUsers(all);
      })
      .catch(() => {});
    setSelectedUserId("");
    setRoleLabel("");
    setBio("");
    setError(null);
  }, [open, existingUserIds]);

  const handleSubmit = async () => {
    if (!selectedUserId || !roleLabel.trim()) {
      setError("Foydalanuvchi va lavozim majburiy");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await startupsApi.addMember(startupId, {
        user_id: selectedUserId,
        role_label: roleLabel.trim(),
        bio: bio.trim() || null,
      });
      onSuccess();
      onOpenChange(false);
    } catch {
      setError("A'zo qo'shishda xatolik yuz berdi.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>A&apos;zo qo&apos;shish</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-1">
            <Label>Foydalanuvchi *</Label>
            <Select value={selectedUserId} onValueChange={setSelectedUserId}>
              <SelectTrigger>
                <SelectValue placeholder="Foydalanuvchini tanlang" />
              </SelectTrigger>
              <SelectContent>
                {users.map((u) => (
                  <SelectItem key={u.id} value={u.id}>
                    {u.full_name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1">
            <Label htmlFor="am-role">Lavozim (masalan: CTO) *</Label>
            <Input
              id="am-role"
              value={roleLabel}
              onChange={(e) => setRoleLabel(e.target.value)}
              placeholder="Dizayner, Dasturchi, ..."
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="am-bio">Bio (ixtiyoriy)</Label>
            <Textarea
              id="am-bio"
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              rows={2}
              placeholder="Qisqacha ma'lumot..."
            />
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>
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

function EditMemberDialog({
  open,
  onOpenChange,
  startupId,
  member,
  onSuccess,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  startupId: string;
  member: StartupMember;
  onSuccess: () => void;
}) {
  const [roleLabel, setRoleLabel] = useState(member.role_label);
  const [bio, setBio] = useState(member.bio ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    setSaving(true);
    setError(null);
    try {
      await startupsApi.updateMember(startupId, member.id, {
        role_label: roleLabel.trim() || undefined,
        bio: bio.trim() || null,
      });
      onSuccess();
      onOpenChange(false);
    } catch {
      setError("Tahrirlashda xatolik yuz berdi.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>A&apos;zoni tahrirlash</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-1">
            <Label htmlFor="em-role">Lavozim</Label>
            <Input
              id="em-role"
              value={roleLabel}
              onChange={(e) => setRoleLabel(e.target.value)}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="em-bio">Bio</Label>
            <Textarea
              id="em-bio"
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              rows={2}
            />
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>
            Bekor qilish
          </Button>
          <Button onClick={handleSubmit} disabled={saving}>
            {saving ? "Saqlanmoqda..." : "Saqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
