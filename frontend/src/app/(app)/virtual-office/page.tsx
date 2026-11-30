import type { Metadata } from "next";
import VirtualOfficeClient from "@/components/virtual-office/VirtualOfficeClient";

export const metadata: Metadata = {
  title: "Virtual ofis — Hokimiyat",
  description: "Ovozli kotib — ovoz/chat orqali topshiriqlarni tizim xodimlariga yetkazish",
};

export default function VirtualOfficeRoute() {
  return <VirtualOfficeClient view="office" />;
}
