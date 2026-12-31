import type { Metadata } from "next";
import TokenTracker from "@/components/citizen/TokenTracker";
import CitizenShell from "@/components/citizen/CitizenShell";
import TrackHeading from "@/components/citizen/TrackHeading";

// Tracking pages are private to whoever holds the link: never index them, never send the link onwards.
export const metadata: Metadata = { robots: { index: false, follow: false }, referrer: "no-referrer" };

export default async function TrackTokenPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const valid = /^[A-Za-z0-9_-]{16,64}$/.test(token);
  return (
    <CitizenShell>
      <div className="space-y-4">
        <TrackHeading />
        {valid ? <TokenTracker token={token} /> : <TrackHeading invalid />}
      </div>
    </CitizenShell>
  );
}
