import { redirect } from "next/navigation";

// "My complaints" now lives in the citizen dashboard (old links and bookmarks still work).
export default function MyComplaintsPage() {
  redirect("/citizen/complaints");
}
