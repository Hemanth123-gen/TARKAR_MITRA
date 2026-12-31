import { redirect } from "next/navigation";

export default function AdminIndex() {
  redirect("/admin/feature-flags");
}
