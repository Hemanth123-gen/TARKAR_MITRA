import type { IconName } from "@/components/site/Icon";

/** The five everyday problems on the landing page. Colours are [text, tint]; each belongs to one department. */
export const PROBLEMS = {
  water: { color: ["#1f6fb2", "#e2effa"], icon: "water", dept: "D2", days: 2, category: "C005" },
  road: { color: ["#ad4f27", "#fbe9e0"], icon: "road", dept: "D1", days: 5, category: "C001" },
  light: { color: ["#8a5f00", "#fff1cf"], icon: "light", dept: "D5", days: 5, category: "C009" },
  garbage: { color: ["#2b7549", "#e1f2e7"], icon: "bin", dept: "D3", days: 2, category: "C006" },
  safe: { color: ["#a92c69", "#fbe3ed"], icon: "lock", dept: "D17", days: 1, category: "C017" },
} as const satisfies Record<string, { color: readonly [string, string]; icon: IconName; dept: string; days: number; category: string }>;
export type Problem = keyof typeof PROBLEMS;
export const PROBLEM_KEYS = Object.keys(PROBLEMS) as Problem[];

const BY_CATEGORY: Record<string, Problem> = {
  "Water Supply": "water", "Roads and Infrastructure": "road", "Street Lighting and Electricity": "light",
  "Sanitation and Waste": "garbage", "Drainage and Flooding": "garbage",
  "Women and Child Welfare": "safe", "Public Safety": "safe",
};
/** Icon and colours for a complaint card; other categories get the plain lavender paper. */
export function lookOf(category: string | null): { color: readonly [string, string]; icon: IconName } {
  const p = category ? BY_CATEGORY[category] : undefined;
  return p ? PROBLEMS[p] : { color: ["#6a3fb0", "#ede4f8"], icon: "paper" };
}

// The problem chosen on the landing page, carried to the officer page (memory only).
let chosen: Problem | null = null;
export const chooseProblem = (p: Problem | null) => { chosen = p; };
export const chosenProblem = () => chosen;
