"use client";
import Link from "next/link";
import { use } from "react";
import ComplaintDetail from "@/components/complaints/ComplaintDetail";

export default function ComplaintDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const valid = /^GRV-\d{5,}$/.test(id);
  return (
    <div className="space-y-4">
      <Link href="/complaints" className="btn-ghost btn-sm px-0">← Back to queue</Link>
      {valid ? <ComplaintDetail key={id} id={id} /> : <p role="alert" className="card">Not a valid ticket number.</p>}
    </div>
  );
}
