import type { MapData } from "@/components/maps/geo";

export interface StoryWords {
  say: string; listening: string; ask: string; yes: string; no: string; closed: string; dept: string;
  rows: [string, string][];
}
export interface StoryOptions {
  calm: boolean;
  ground: string;
  woman: unknown;
  geo: MapData;
  place(name: string): string;
  spots: [string, number, number, number][];
  lang(): string;
  text(): StoryWords;
  frame(s: number, point: unknown, info: { u: number }): void;
}
export interface Story {
  ready: Promise<void>;
  set(s: number): void;
  jump(s: number): void;
  on(): void;
  off(): void;
  lang(): void;
  dispose(): void;
}
export function start(canvas: HTMLCanvasElement, options: StoryOptions): Story;
