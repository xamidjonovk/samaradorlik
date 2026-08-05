"use client";

/**
 * Hisobot kategoriyasini tanlash — ichida «yangi kategoriya» qatori bilan.
 *
 * Admin boshqaruv oynasida ham, xodimning «Rahbar dashboardiga» formasida ham
 * AYNAN shu komponent ishlaydi: ro'yxat bir joydan o'qiladi, shuning uchun
 * ikkalasida bir xil kategoriyalar turadi.
 *
 * Ro'yxat kelmasa jimgina bo'sh qolmaydi — sabab ko'rsatiladi va «qayta
 * urinish» tugmasi chiqadi. Ilgari server javob bermasa forma faqat
 * «Kategoriyasiz» ni ko'rsatib turardi, buni xato deb tushunish oson emasdi.
 */

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type { DashboardItemCategory } from "@hokimiyat/shared/types";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

//: Radix Select bo'sh qiymatni ushlay olmaydi — «kategoriyasiz» va «yangi
//: qo'shish» qatorlari uchun belgi.
export const NO_CATEGORY = "__none__";
const NEW_CATEGORY = "__new__";

function errorDetail(e: unknown): string {
  return (
    (e as { response?: { data?: { detail?: string } } })?.response?.data
      ?.detail ?? "Xatolik yuz berdi"
  );
}

/** Kategoriyalar ro'yxati — bitta kalit, hamma joyda bir xil kesh. */
export function useCategories() {
  return useQuery({
    queryKey: ["dashboard-file-categories"],
    queryFn: () =>
      dashboardFilesApi
        .listCategories()
        .then((r) => r.data as DashboardItemCategory[]),
  });
}

export default function CategoryPicker({
  value,
  onChange,
}: {
  value: string;
  onChange: (v: string) => void;
}) {
  const qc = useQueryClient();
  const { data: categories, isLoading, isError, refetch } = useCategories();
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: () =>
      dashboardFilesApi
        .createCategory({ name: name.trim() })
        .then((r) => r.data as DashboardItemCategory),
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ["dashboard-file-categories"] });
      onChange(created.id);
      setName("");
      setAdding(false);
      setErr(null);
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  return (
    <div className="space-y-2">
      <Select
        value={value}
        onValueChange={(v) => {
          if (v === NEW_CATEGORY) {
            setAdding(true);
            return;
          }
          onChange(v);
        }}
      >
        <SelectTrigger>
          <SelectValue placeholder="Kategoriya (ixtiyoriy)" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={NO_CATEGORY}>Kategoriyasiz</SelectItem>
          {(categories ?? []).map((c) => (
            <SelectItem key={c.id} value={c.id}>
              {c.name}
            </SelectItem>
          ))}
          <SelectItem value={NEW_CATEGORY}>+ Yangi kategoriya</SelectItem>
        </SelectContent>
      </Select>

      {isLoading && (
        <p className="text-[11px] text-muted-foreground">
          Kategoriyalar yuklanmoqda...
        </p>
      )}
      {isError && (
        <p className="text-[11px] text-destructive">
          Kategoriyalar ro&apos;yxati yuklanmadi.{" "}
          <button
            type="button"
            className="underline"
            onClick={() => void refetch()}
          >
            Qayta urinish
          </button>
        </p>
      )}

      {adding && (
        <div className="flex gap-2">
          <Input
            autoFocus
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Yangi kategoriya nomi"
          />
          <Button
            type="button"
            size="sm"
            disabled={!name.trim() || create.isPending}
            onClick={() => create.mutate()}
          >
            Qo&apos;shish
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            onClick={() => {
              setAdding(false);
              setErr(null);
            }}
          >
            Bekor
          </Button>
        </div>
      )}
      {err && <p className="text-xs text-destructive">{err}</p>}
    </div>
  );
}
