"use client";
import { useStaffText } from "@/lib/staff-text";
// Read-only explanation of the OPA policies (policies/rego/*.rego). There is no policy-edit API by design:
// policies change only through code review + tests, never from a web form.

const PACKAGES: { name: string; title: string; summary: string; rules: [string, string][] }[] = [
  {
    name: "takrar.route",
    title: "Routing gate: AI route or officer review",
    summary: "The AI only supplies inputs (category guess, confidence, danger words). This policy decides. AI_ROUTE needs positive proof; anything unknown goes to HUMAN_REVIEW. Confidence threshold 0.80.",
    rules: [
      ["R-UNKNOWN-CATEGORY", "Category not in the official master → officer review"],
      ["R-SENSITIVE", "Sensitive category → officer review"],
      ["R-IDENTITY-HIDING", "Category where the complainant's identity must be hidden → officer review"],
      ["R-AUTO-NOT-ALLOWED", "Category does not allow automatic routing → officer review"],
      ["R-LOW-CONFIDENCE", "Missing or low AI confidence (< 0.80) → officer review"],
      ["R-DANGER-WORDS", "Danger words found (e.g. electric shock, fire) → officer review first"],
    ],
  },
  {
    name: "takrar.transition",
    title: "Status changes",
    summary: "Who may move a ticket to which status. Deny wins; every denial has a rule ID. There is no 'rejected' status at all.",
    rules: [
      ["T-INVALID-MOVE", "Only the allowed moves (e.g. ASSIGNED → IN_PROGRESS → RESOLVED)"],
      ["T-NO-REJECT", "Nothing can ever be rejected"],
      ["T-CLOSE-NEEDS-CITIZEN-YES", "A ticket closes only after the citizen confirms it is fixed"],
      ["T-DISPUTE-REOPENS", "Citizens can only confirm, or reopen by disputing"],
      ["T-AI-MOVE-NOT-ALLOWED", "The AI may only route, send to review, or close after a citizen's yes"],
      ["T-AI-NEVER-CLOSE-SENSITIVE", "The AI never resolves or closes a sensitive case"],
      ["T-SENSITIVE-OFFICER-ONLY", "Only the sensitive-case officer changes a sensitive ticket"],
      ["T-OWN-DEPARTMENT-ONLY", "Officers act only on their own department's tickets"],
      ["T-ADMIN-NO-CASEWORK", "Administrators do no casework"],
      ["T-UNKNOWN-ACTOR", "Unknown roles are refused"],
    ],
  },
  {
    name: "takrar.access",
    title: "Who sees what",
    summary: "FULL (with identity), MASKED_IDENTITY (content, no name/phone), TICKET_ONLY (number, status, category, deadline) or NONE.",
    rules: [
      ["A-SENSITIVE-OFFICER-ONLY", "Only the sensitive-case officer sees a sensitive complaint's content"],
      ["A-SUPERVISOR-TICKET-ONLY", "Supervisors see only ticket + deadline for sensitive cases"],
      ["A-IDENTITY-HIDDEN", "Content shown with the complainant's name and phone masked (identity-hiding categories, AI)"],
      ["A-ADMIN-NO-CONTENT", "Administrators configure the system and never read complaints"],
      ["A-NOT-YOUR-TICKET", "Nothing is shown (e.g. another department's ticket); the API answers 404 as if it did not exist"],
    ],
  },
  {
    name: "takrar.notify",
    title: "Notifications",
    summary: "What a message may contain and where it may go.",
    rules: [
      ["N-SENSITIVE-NO-DETAILS", "Alerts about sensitive cases carry no complaint details"],
      ["N-NO-DATASET-CONTACTS", "Never contact the dataset's placeholder e-mails / webhook IDs"],
      ["N-NO-RECIPIENT", "No valid recipient → nothing is sent"],
    ],
  },
  {
    name: "takrar.features",
    title: "Feature flags",
    summary: "Flags switch optional features on or off. They are never read by the route, transition, access or notify policies, so a flag can never weaken a safety rule.",
    rules: [["F-FLAG-ON", "Feature is available only while its flag is ON"]],
  },
];

export default function PoliciesPage() {
  const { x } = useStaffText();
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">{x("Policies (OPA)")}</h1>
        <p className="mt-1 rounded-lg bg-saffron-50 p-3 text-sm">
          <strong>{x("Read-only.")}</strong> {x("There is no policy-edit API: rules live in")} <code>policies/rego/*.rego</code>
          {x(", are covered by automated tests, and change only through code review. Every decision is written to the audit log with its rule IDs and policy version.")}
        </p>
      </div>
      {PACKAGES.map((p) => (
        <section key={p.name} className="card space-y-2" aria-labelledby={p.name}>
          <h2 id={p.name} className="text-lg font-bold">{x(p.title)} <code className="text-sm font-normal text-muted">{p.name}</code></h2>
          <p>{x(p.summary)}</p>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th scope="col">{x("Rule ID")}</th><th scope="col">{x("Meaning")}</th></tr></thead>
              <tbody>
                {p.rules.map(([id, text]) => (
                  <tr key={id}><td className="font-mono whitespace-nowrap">{id}</td><td>{x(text)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </div>
  );
}
