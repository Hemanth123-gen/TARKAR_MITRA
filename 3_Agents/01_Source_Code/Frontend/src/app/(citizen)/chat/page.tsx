import OfficerDesk from "@/components/citizen/OfficerDesk";
import RequireCitizen from "@/components/citizen/RequireCitizen";

// Raising a complaint needs a citizen account (create it first, then log in).
export default function ChatPage() {
  return (
    <RequireCitizen>
      <OfficerDesk />
    </RequireCitizen>
  );
}
