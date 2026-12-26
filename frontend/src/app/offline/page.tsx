import type { Metadata } from "next";
import CitizenShell from "@/components/citizen/CitizenShell";
import OfflineText from "@/components/citizen/OfflineText";

export const metadata: Metadata = { title: "Offline", robots: { index: false } };

export default function OfflinePage() {
  return (
    <CitizenShell>
      <OfflineText />
    </CitizenShell>
  );
}
