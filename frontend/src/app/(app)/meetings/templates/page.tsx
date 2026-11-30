"use client";

/**
 * /meetings/templates — CRUD for recurring meeting templates.
 * Projects: projects-asi3
 */

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  listMeetingTemplates,
  createMeetingTemplate,
  deleteMeetingTemplate,
  type MeetingTemplateDTO,
} from "@/lib/audioApi";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

const MEETING_TYPE_LABELS: Record<string, string> = {
  weekly_planning: "Haftalik rejalashtirish",
  monthly_review: "Oylik ko'rib chiqish",
  daily_standup: "Kundalik standup",
  custom: "Maxsus",
};

function TemplateCard({
  template,
  onDelete,
}: {
  template: MeetingTemplateDTO;
  onDelete: (id: string) => void;
}) {
  const [deleting, setDeleting] = useState(false);

  const handleDelete = async () => {
    if (!confirm(`"${template.name}" shablonini o'chirasizmi?`)) return;
    setDeleting(true);
    try {
      await deleteMeetingTemplate(template.id);
      onDelete(template.id);
    } catch {
      setDeleting(false);
    }
  };

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-start justify-between gap-2">
          <CardTitle className="text-base">{template.name}</CardTitle>
          <Badge variant="secondary" className="text-xs shrink-0">
            {MEETING_TYPE_LABELS[template.meeting_type] ?? template.meeting_type}
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-2">
        {template.agenda_structure && (
          <p className="text-sm text-muted-foreground line-clamp-2">
            {template.agenda_structure}
          </p>
        )}
        {Array.isArray(template.expected_participants) &&
          template.expected_participants.length > 0 && (
            <p className="text-xs text-muted-foreground">
              Qatnashchilar:{" "}
              {(template.expected_participants as Array<{ name?: string } | string>)
                .map((p) => (typeof p === "object" && p?.name ? p.name : String(p)))
                .join(", ")}
            </p>
          )}
        {Array.isArray(template.typical_task_types) &&
          template.typical_task_types.length > 0 && (
            <p className="text-xs text-muted-foreground">
              Vazifa turlari: {(template.typical_task_types as string[]).join(", ")}
            </p>
          )}
        <div className="pt-1">
          <Button
            variant="ghost"
            size="sm"
            className="text-xs text-destructive hover:text-destructive"
            onClick={handleDelete}
            loading={deleting}
          >
            {deleting ? "O'chirilmoqda…" : "O'chirish"}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

interface CreateFormState {
  name: string;
  meeting_type: string;
  agenda_structure: string;
  typical_task_types: string;
}

const EMPTY_FORM: CreateFormState = {
  name: "",
  meeting_type: "custom",
  agenda_structure: "",
  typical_task_types: "",
};

export default function MeetingTemplatesPage() {
  const [templates, setTemplates] = useState<MeetingTemplateDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState<CreateFormState>(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    listMeetingTemplates()
      .then((res) => setTemplates(res.data))
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleDelete = useCallback((id: string) => {
    setTemplates((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const taskTypes = form.typical_task_types
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const created = await createMeetingTemplate({
        name: form.name.trim(),
        meeting_type: form.meeting_type,
        expected_participants: null,
        agenda_structure: form.agenda_structure.trim() || null,
        typical_task_types: taskTypes.length > 0 ? taskTypes : null,
      });
      setTemplates((prev) => [created, ...prev]);
      setForm(EMPTY_FORM);
    } catch (e) {
      setError(String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto w-full max-w-3xl p-4 md:p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Link href="/meetings">
          <Button variant="ghost" size="sm">
            ← Yig&apos;ilishlar
          </Button>
        </Link>
        <h1 className="text-xl font-bold">Yig&apos;ilish shablonlari</h1>
      </div>

      <p className="text-sm text-muted-foreground">
        Takrorlanuvchi yig&apos;ilish turlari uchun shablon yarating. Sessiyani shablon
        bilan belgilash AI tahlilni yaxshilaydi — kutilayotgan qatnashchilar,
        kun tartibi va vazifa turlari Gemini so&apos;roviga qo&apos;shiladi.
      </p>

      {/* Create form */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">Yangi shablon</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="space-y-3">
            <div>
              <label className="text-xs text-muted-foreground">
                Nomi *
              </label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
                placeholder="Haftalik rejalashtirish yig'ilishi"
                value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                required
              />
            </div>
            <div>
              <label className="text-xs text-muted-foreground">
                Yig&apos;ilish turi
              </label>
              <select
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
                value={form.meeting_type}
                onChange={(e) => setForm((f) => ({ ...f, meeting_type: e.target.value }))}
              >
                <option value="custom">Maxsus</option>
                <option value="weekly_planning">Haftalik rejalashtirish</option>
                <option value="monthly_review">Oylik ko'rib chiqish</option>
                <option value="daily_standup">Kundalik standup</option>
              </select>
            </div>
            <div>
              <label className="text-xs text-muted-foreground">
                Kun tartibi tuzilishi
              </label>
              <textarea
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
                rows={3}
                placeholder="1. O'tgan hafta natijalari\n2. Yangi vazifalar\n3. Muammolar"
                value={form.agenda_structure}
                onChange={(e) => setForm((f) => ({ ...f, agenda_structure: e.target.value }))}
              />
            </div>
            <div>
              <label className="text-xs text-muted-foreground">
                Odatdagi vazifa turlari (vergul bilan ajrating)
              </label>
              <input
                className="mt-1 w-full rounded-md border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
                placeholder="hisobot tayyorlash, muammo hal qilish, tekshirish"
                value={form.typical_task_types}
                onChange={(e) => setForm((f) => ({ ...f, typical_task_types: e.target.value }))}
              />
            </div>
            {error && (
              <p className="text-xs text-destructive">{error}</p>
            )}
            <Button type="submit" loading={saving} disabled={!form.name.trim()} size="sm">
              {saving ? "Saqlanmoqda…" : "Saqlash"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* Template list */}
      {loading && (
        <p className="text-sm text-muted-foreground text-center">Yuklanmoqda…</p>
      )}
      {!loading && templates.length === 0 && (
        <p className="text-sm text-muted-foreground text-center">
          Hali shablonlar yo&apos;q.
        </p>
      )}
      <div className="grid gap-4">
        {templates.map((t) => (
          <TemplateCard key={t.id} template={t} onDelete={handleDelete} />
        ))}
      </div>
    </div>
  );
}
