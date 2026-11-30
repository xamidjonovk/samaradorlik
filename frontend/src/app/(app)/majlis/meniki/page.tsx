"use client";

/**
 * `Mening majlislarim` — foydalanuvchi O'ZI belgilagan majlislar.
 *
 * Kalendar «men qatnashadigan hamma narsa» ni ko'rsatadi; bu sahifa esa
 * tashkilotchi nuqtayi nazari. Ishtirokchisiz yaratilgan majlisni setkadan
 * qidirib topish eng qiyin holat edi — bu yerda u birinchi qatorda turadi.
 */

import { useState } from "react";

import { MajlisListView } from "@/components/majlis/MajlisListView";
import { M } from "@/components/majlis/strings";
import { listMine } from "@/lib/majlisApi";

export default function MyMajlisPage() {
  const [closed, setClosed] = useState(false);

  return (
    <MajlisListView
      title={M.mineTitle}
      subtitle={M.mineSubtitle}
      emptyText={closed ? M.mineClosedEmpty : M.mineEmpty}
      queryKey={["majlis", "mine", closed]}
      fetchPage={(page, size) => listMine(page, size, closed)}
      toggle={{ value: closed, onChange: setClosed }}
    />
  );
}
