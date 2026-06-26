import type { Metadata } from "next";
import VirtualOfficeClient from "@/components/virtual-office/VirtualOfficeClient";

export const metadata: Metadata = {
  title: "Virtual ofis — Tarix",
  description: "Ovozli kotib seanslari tarixi",
};

export default function VirtualOfficeHistoryRoute() {
  return <VirtualOfficeClient view="history" />;
}
