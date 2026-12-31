// Shapes returned by the Takrar Mitra API (backend/app/schemas/*.py and backend/app/api/v1/*.py).
import type { Lang } from "@/lib/i18n";

export type StatusName =
  | "SUBMITTED" | "ROUTED" | "HUMAN_REVIEW" | "ASSIGNED" | "IN_PROGRESS" | "RESOLVED" | "CLOSED" | "REOPENED";

export const ALL_STATUSES: StatusName[] = [
  "SUBMITTED", "ROUTED", "HUMAN_REVIEW", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "CLOSED", "REOPENED",
];

// Allowed moves (mirror of policies/rego/transition.rego `moves`; OPA still decides on the server).
export const MOVES: Record<StatusName, StatusName[]> = {
  SUBMITTED: ["ROUTED", "HUMAN_REVIEW"],
  ROUTED: ["ASSIGNED", "HUMAN_REVIEW"],
  HUMAN_REVIEW: ["ROUTED", "ASSIGNED"],
  ASSIGNED: ["IN_PROGRESS", "HUMAN_REVIEW"],
  IN_PROGRESS: ["RESOLVED", "HUMAN_REVIEW"],
  RESOLVED: ["CLOSED", "REOPENED"],
  CLOSED: ["REOPENED"],
  REOPENED: ["ASSIGNED", "HUMAN_REVIEW"],
};

export type Role = "OFFICER" | "SENSITIVE_OFFICER" | "SUPERVISOR" | "ADMIN" | "AI_SYSTEM";

export interface OtherIssue {
  category_id: string;
  category: string | null;
  subcategory: string | null;
  department: string | null;
  summary: string;
}

export interface Draft {
  draft_id: string;
  label: string;
  category_id: string;
  category: string | null;
  subcategory: string | null;
  summary: string;
  taluka: string | null;
  locality: string | null;
  problem_since: string | null;
  missing: string[];
  urgency: number;
  sentiment: string;
  danger_words: string[];
  confidence: number;
  ai_available: boolean;
  needs_category_choice: boolean;
  /** The text does not say WHAT is wrong ("I have a problem"): ask what exactly the problem is before the letter. */
  needs_detail?: boolean;
  similar_cases_found: number;
  other_issues: OtherIssue[];
  /** Extension 01: answers to the district's questions, already given by voice (the citizen checks them). */
  answers?: Record<string, string | number | boolean>;
}

/** Extra data a voice draft carries: the spoken name (pre-fills the form) and the spoken read-back. */
export interface VoiceExtras {
  citizenName: string | null;
  readback: { text: string; audio_b64: string | null; fallback_url: string | null } | null;
}

export interface DraftConfirmIn {
  category_id?: string;
  taluka?: string;
  locality?: string;
  name: string;
  mobile: string;
  email: string;
  consent: true;
  keep_other_issues?: string[];
  answers?: Record<string, string | number | boolean>; // Extension 01: the active policy's intake questions
}

export interface LinkedPart {
  grievance_id: string;
  category: string | null;
  department: string | null;
  tracking_link: string | null;
}

export interface GrievanceCreated {
  grievance_id: string;
  status: StatusName;
  status_label: string;
  tracking_link: string | null;
  backup_pin: string | null;
  message: string;
  linked_parts: LinkedPart[];
}

export interface Category {
  category_id: string;
  category: string;
  subcategory: string;
  responsible_department_id: string;
  responsible_department: string;
  default_assignee: string;
  sla_days: number;
  sensitive: boolean;
  identity_hiding: boolean;
  default_priority: string;
  auto_resolution_allowed: boolean;
  policy_note: string;
}

export interface Department {
  department_id: string;
  department_name: string;
  service_scope: string;
  jurisdiction_type: string;
  jurisdiction_mapping: string;
}

export interface PublicLinkedTicket {
  grievance_id: string;
  department: string | null;
  status: StatusName;
  status_label: string;
  is_main: boolean;
}

export interface PublicView {
  grievance_id: string;
  status: StatusName;
  status_label: string;
  category: string | null;
  subcategory: string | null;
  department: string | null;
  submitted_at: string;
  sla_due_at: string | null;
  can_confirm_resolution: boolean;
  can_dispute: boolean;
  timeline: { status: StatusName; label: string; at: string }[];
  linked_tickets: PublicLinkedTicket[];
  overall_progress: string | null;
  /** Extension 01: questions the active local rules still need answered */
  questions?: import("@/components/citizen/PolicyQuestions").PolicyQuestion[];
}

export interface TokenOut {
  access_token: string;
  token_type: string;
  expires_in: number;
}

/** Citizen code check: a known number is logged in; a new number gets a 15-minute sign-up pass. */
export interface CitizenLoginOut {
  access_token: string | null;
  expires_in: number;
  needs_details: boolean;
}

export type Gender = "female" | "male" | "other" | "prefer_not";

export interface CitizenDetails {
  name: string;
  age: number | null;
  gender: Gender | null;
  language: "mr" | "hi" | "en";
  email?: string | null;
}

export interface CitizenMe {
  username: string | null;
  email: string | null;
  name: string;
  mobile: string; // masked
  age: number | null;
  gender: Gender | null;
  language: string;
  registered: boolean;
  needs_details: boolean;
  full_mobile: string | null;
}

export interface LoginStep {
  /** "done" = the 2-step code is switched off: signed in, tokens included. */
  next_step: "totp" | "enroll" | "done";
  step_token: string;
  access_token?: string | null;
  expires_in?: number;
}

export interface Me {
  id: string;
  role: Role;
  department_id: string | null;
}

export type ViewLevel = "FULL" | "MASKED_IDENTITY" | "TICKET_ONLY";

export interface StaffView {
  grievance_id: string;
  status: StatusName;
  priority: string;
  category_id: string;
  category: string | null;
  department_id: string | null;
  sla_due_at: string | null;
  escalation_level: number;
  sensitive: boolean;
  version: number;
  view_level: ViewLevel;
  access_rules: string[];
  parent_grievance_id: string | null;
  linked_ticket_ids: string[];
  // present unless TICKET_ONLY
  subcategory?: string | null;
  complaint_text?: string;
  summary?: string | null;
  language?: Lang;
  channel?: string;
  taluka?: string | null;
  locality?: string | null;
  sentiment?: string | null;
  confidence?: number | null;
  priority_score?: number | null;
  danger_words?: string[];
  route_decision?: string | null;
  route_reasons?: string[] | null;
  policy_version?: string | null;
  assigned_to?: string | null;
  created_at?: string;
  ai_label?: string | null;
  similar_cases?: Record<string, unknown>[] | null;
  injection_flags?: string[];
  duplicate_candidates?: (Record<string, unknown> | string)[] | null;
  rag_agreement?: number | null;
  keyword_fit?: number | null;
  llm_confidence?: number | null;
  delay_risk?: number | null;
  delay_risk_basis?: string | null;
  recurrence?: boolean | null;
  trace_id?: string | null;
  trace_url?: string | null;
  trace_public?: boolean;
  complainant?: { name: string | null; mobile: string };
}

export interface TimelineRow {
  from: StatusName | null;
  to: StatusName;
  actor_type: string;
  reason: string | null;
  rules: string[] | null;
  at: string;
}

export interface AlertRow {
  id: number;
  grievance_id: string;
  kind: string;
  level: number;
  audience: string;
  department_id: string | null;
  message: string;
  created_at: string;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
}

export interface DuplicatesOut {
  grievance_id: string;
  candidates: (Record<string, unknown> | string)[] | null;
  groups: { group_id: number; status: string; top_similarity: number | null }[];
}

export interface IncidentGroup {
  group_id: number;
  status: string;
  category_id: string | null;
  taluka: string | null;
  members: (StaffView & { member_status: string })[];
  hidden_members: number;
  pending_suggestions: number;
}

/** GET /insights/bottlenecks (supervisor only): exact district counts and where work is stuck. */
export interface Bottlenecks {
  as_of: string;
  summary: { open: number; late: number; near_deadline: number; escalated: number; sensitive_open: number };
  departments: {
    department_id: string | null; department: string | null; open: number; late: number; near_deadline: number;
    escalated: number; has_officer: boolean; average_wait_hours: number; main_cause: string | null; main_cause_text: string | null;
  }[];
}

/** GET /insights/hotspots: officers get their own department, supervisors and admins the whole district. */
export interface Hotspots {
  as_of: string;
  position: string;
  spots: {
    taluka: string; lat: number; lng: number; open: number; late: number; near_deadline: number;
    top_problems: { problem: string; open: number }[];
  }[];
}

export interface FeatureFlag {
  key: string;
  enabled: boolean;
  description: string | null;
  updated_by: string | null;
  updated_at: string | null;
}

export interface AiHealth {
  gpu_worker: "online" | "offline";
  cpu_backup: "ready" | "offline";
  mode: "gpu" | "cpu-backup" | "human-review-only";
}
