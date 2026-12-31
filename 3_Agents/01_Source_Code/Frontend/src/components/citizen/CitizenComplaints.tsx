"use client";
import { ComplaintList } from "@/components/citizen/MyComplaints";
import { useSite } from "@/lib/site-text";

export default function CitizenComplaints() {
  const { s } = useSite();
  return (
    <>
      <h1>{s("nMine")}</h1>
      <p className="lead">{s("mineP")}</p>
      <ComplaintList newest={null} />
    </>
  );
}
