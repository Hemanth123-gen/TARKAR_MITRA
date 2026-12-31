/** Moves the drawn officer (components/site/OfficerDrawing.tsx): blinking, looking around, and lips that follow the text. */
interface Mouth { open: number; wide: number; round: number }

function shapeOf(c: string): Mouth {
  if (/[mbpMBPमबपफभ]/.test(c)) return { open: 0, wide: 0, round: 0 };
  if (/[aAअआाॉऑ]/.test(c)) return { open: 1, wide: 0.15, round: 0 };
  if (/[oOuUwWओऔउऊोौुूव]/.test(c)) return { open: 0.6, wide: -0.2, round: 1 };
  if (/[eEiIyYएऐइईेैिीय]/.test(c)) return { open: 0.42, wide: 0.7, round: 0 };
  if (/[\s.,!?।]/.test(c)) return { open: 0.04, wide: 0, round: 0 };
  if (/[fvFVlLनतदलर]/.test(c)) return { open: 0.26, wide: 0.25, round: 0 };
  return { open: 0.4, wide: 0.1, round: 0 };
}
const ease = (a: number, b: number, k: number) => a + (b - a) * (1 - Math.exp(-k));
const CLOSED: Mouth = { open: 0, wide: 0, round: 0 };

export class OfficerFace {
  talking = false;
  mouth: Mouth = { ...CLOSED };
  private want: Mouth = CLOSED;
  private lid = 1;
  private nextBlink = 1.6;
  private blink = -1;
  private gaze = { x: 0, y: 0, toX: 0, toY: 0, wait: 2 };
  private time = 0;
  private parts = new Map<string, Element | null>();

  constructor(readonly svg: SVGSVGElement) {
    this.draw();
  }

  say(char: string) {
    this.want = shapeOf(char);
  }

  rest() {
    this.want = CLOSED;
  }

  step(dt: number) {
    this.time += dt;
    for (const k of ["open", "wide", "round"] as const) this.mouth[k] = ease(this.mouth[k], this.want[k], dt * (this.talking ? 22 : 9));
    this.nextBlink -= dt;
    if (this.nextBlink < 0 && this.blink < 0) { // blink every 2 to 5 seconds
      this.blink = 0;
      this.nextBlink = 2.2 + Math.random() * 3.2;
    }
    if (this.blink >= 0) {
      this.blink += dt / 0.19;
      this.lid = Math.abs(1 - this.blink * 2);
      if (this.blink >= 1) {
        this.blink = -1;
        this.lid = 1;
        if (Math.random() < 0.16) this.nextBlink = 0.12;
      }
    }
    const g = this.gaze;
    g.wait -= dt;
    if (g.wait < 0) {
      g.wait = 1.2 + Math.random() * 2.4;
      g.toX = (Math.random() - 0.5) * (this.talking ? 3 : 4.5);
      g.toY = (Math.random() - 0.5) * 2;
    }
    g.x = ease(g.x, g.toX, dt * 14);
    g.y = ease(g.y, g.toY, dt * 14);
    this.draw();
  }

  private set(selector: string, attribute: string, value: string) {
    if (!this.parts.has(selector)) this.parts.set(selector, this.svg.querySelector(selector));
    this.parts.get(selector)?.setAttribute(attribute, value);
  }

  private draw() {
    const d = (part: string, value: string) => this.set(`[data-${part}]`, "d", value);
    const t = this.time;
    const lid = Math.max(0, Math.min(1, this.lid));
    for (const k of [0, 1]) {
      const x = k ? 231 : 169, i = k ? -1 : 1, a = x - 18 * i, b = x + 17 * i;
      const up = 203 - 19 * lid + 6 * (1 - lid), low = 213, ay = 204, by = 203.5;
      const top = `M${a} ${ay}Q${x - 2 * i} ${up} ${b} ${by}`, eye = `${top}Q${x + i} ${low} ${a} ${ay}z`;
      d(`lid="${k}"`, eye);
      d(`white="${k}"`, eye);
      d(`shade="${k}"`, top);
      d(`low="${k}"`, `M${b} ${by}Q${x + i} ${low} ${a} ${ay}`);
      d(`lash="${k}"`, `M${a - 3 * i} ${ay - 1}${top.slice(top.indexOf("Q"))}`);
      d(`crease="${k}"`, `M${a - i} ${ay - 9}Q${x - 2 * i} ${up - 7 + 3 * (1 - lid)} ${b - i} ${by - 7}`);
    }
    this.svg.querySelectorAll("[data-iris]").forEach((e) => e.setAttribute("transform", `translate(${this.gaze.x} ${this.gaze.y})`));

    const { open: o, wide: w, round: r } = this.mouth;
    const cx = 200, y = 263, h = 24 + w * 5 - r * 9, gap = o * 15, corner = y - 1.7 * (1 - o * 0.6) * 3.2;
    const lipTop = y - 6.5 - r * 2 - o * 1.5, mid = y + 0.5, low = y + gap;
    const inside = `M${cx - h + 4} ${corner + 0.8}Q${cx - h * 0.4} ${mid - 0.6} ${cx} ${mid + 0.4}Q${cx + h * 0.4} ${mid - 0.6} ${cx + h - 4} ${corner + 0.8}Q${cx + h * 0.55} ${low + 2} ${cx} ${low + 1.5}Q${cx - h * 0.55} ${low + 2} ${cx - h + 4} ${corner + 0.8}z`;
    d("in", inside);
    d("in2", inside);
    d("teeth", `M${cx - h} ${y - 6}h${2 * h}v${7 + Math.min(5, gap * 0.36)}q${-h} 3 ${-2 * h} 0z`);
    d("tongue", `M${cx - h * 0.6} ${low + 4}Q${cx} ${low - 7} ${cx + h * 0.6} ${low + 4}z`);
    d("up", `M${cx - h} ${corner}Q${cx - h * 0.45} ${lipTop + 0.8} ${cx - 5} ${lipTop - 1}Q${cx} ${lipTop + 2} ${cx + 5} ${lipTop - 1}Q${cx + h * 0.45} ${lipTop + 0.8} ${cx + h} ${corner}Q${cx + h * 0.4} ${mid - 0.8} ${cx} ${mid + 0.6}Q${cx - h * 0.4} ${mid - 0.8} ${cx - h} ${corner}z`);
    d("dn", `M${cx - h} ${corner}Q${cx - h * 0.5} ${low + 1} ${cx} ${low + 1}Q${cx + h * 0.5} ${low + 1} ${cx + h} ${corner}Q${cx + h * 0.6} ${low + 11 + r * 2} ${cx} ${low + 11.5 + r * 2}Q${cx - h * 0.6} ${low + 11 + r * 2} ${cx - h} ${corner}z`);
    d("gl", `M${cx - 8} ${low + 7}q8 2 15 0`);
    d("cr", `M${cx - h - 3} ${corner - 2.5}q-1.5 2 0 5M${cx + h + 3} ${corner - 2.5}q1.5 2 0 5`);

    const n = this.talking ? 1 : 0;
    const turn = Math.sin(t * 0.9) * 0.8 + n * Math.sin(t * 2.6) * 1.1;
    const nod = Math.sin(t * 1.5) * 0.9 + n * Math.sin(t * 3.1) * 1.3 + o * 1.2;
    this.set("[data-head]", "transform", `translate(${Math.sin(t * 0.7) * 0.8} ${nod}) rotate(${turn} 200 300)`);
    this.set("[data-body]", "transform", `translate(0 ${Math.sin(t * 1.5) * 0.9})`);
    for (const k of [0, 1]) this.set(`[data-brow="${k}"]`, "transform", `translate(0 ${-n * (1 + Math.sin(t * 2.2) * 1.4)})`);
  }
}
