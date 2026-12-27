/** Landing page 1: complaint papers on a canvas. They pile up, then regroup into charts as the visitor scrolls. */
export interface Group<K extends string> { papers: number; color: string; label?: K; value?: number }
export interface Scene<K extends string> { background: string; groups: Group<K>[] }
export interface Tag<K extends string> { x: number; top: number; bottom: number; width: number; color: string; label: K; value: string }

interface Paper {
  x: number; y: number; turn: number; alpha: number; color: string;
  toX: number; toY: number; toTurn: number; toAlpha: number;
  speed: number; r1: number; r2: number; r3: number; spread: number;
}
const HEAP = ["#8f72c8", "#a78bd6", "#7c5cbb", "#c3aee6"];

/** Same "random" numbers on every visit. */
function numbers(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let z = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    z = (z + Math.imul(z ^ (z >>> 7), 61 | z)) ^ z;
    return ((z ^ (z >>> 14)) >>> 0) / 4294967296;
  };
}

export class PaperHeap<K extends string> {
  private papers: Paper[];
  private pen: CanvasRenderingContext2D | null;
  private width = 0;
  private height = 0;
  private scene = -1;
  private started = false;
  private size = 0; // paper width now
  private toSize = 0;
  private raf = 0;
  private cursor = { x: -999, y: -999 };

  constructor(private canvas: HTMLCanvasElement, private scenes: Scene<K>[], private calm: boolean, private onTags: (tags: Tag<K>[]) => void) {
    this.pen = canvas.getContext("2d");
    const next = numbers(7);
    const most = Math.max(...scenes.map((s) => s.groups.reduce((n, g) => n + g.papers, 0)));
    this.papers = Array.from({ length: most }, () => ({
      x: 0, y: -60, turn: 0, alpha: 0, color: HEAP[1], toX: 0, toY: 0, toTurn: 0, toAlpha: 0,
      speed: 0.05 + next() * 0.055, r1: next(), r2: next(), spread: next() + next() - 1, r3: next(),
    }));
    this.resize();
  }

  resize() {
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    this.width = this.canvas.clientWidth;
    this.height = this.canvas.clientHeight;
    this.canvas.width = this.width * ratio;
    this.canvas.height = this.height * ratio;
    this.pen?.setTransform(ratio, 0, 0, ratio, 0, 0);
    if (this.scene >= 0) this.show(this.scene, true);
  }

  point(x: number, y: number) {
    this.cursor = { x, y };
    this.run();
  }

  dispose() {
    cancelAnimationFrame(this.raf);
    this.raf = -1;
  }

  private area() {
    const { width: w, height: h } = this;
    return w <= 820 ? { x: 20, w: w - 40, y: h * 0.6, h: h * 0.31 }
      : { x: Math.max(w * 0.47, w / 2 + 20), w: Math.min(w * 0.49, 560), y: 96, h: h - 188 };
  }

  show(k: number, again = false) {
    if (k === this.scene && !again) return;
    this.scene = k;
    const { groups } = this.scenes[k];
    const a = this.area();
    const floor = a.y + a.h;
    const tags: Tag<K>[] = [];
    let i = 0;
    if (!groups[0].label) { // one loose heap
      const count = groups[0].papers;
      this.toSize = Math.sqrt((a.w * a.h) / count) * 0.74;
      for (; i < count; i++) {
        const p = this.papers[i];
        const u = p.spread * 0.5;
        const top = (a.h - this.toSize) * Math.max(0.02, 1 - Math.abs(u) * 2) ** 0.8;
        p.toX = Math.max(a.x, Math.min(a.x + a.w, a.x + a.w / 2 + u * a.w * 0.98));
        p.toY = floor - this.toSize * 0.5 - p.r3 * top;
        p.toTurn = (p.r2 - 0.5) * 1.9;
        p.toAlpha = 1;
        p.color = HEAP[i % 4];
      }
    } else { // neat columns, every paper still visible
      const n = groups.length;
      const most = Math.max(...groups.map((g) => g.papers));
      const space = a.w * (n > 3 ? 0.045 : 0.09);
      let cell = 0, across = 1;
      for (let c = 3; c < 40; c++) {
        const size = Math.min((a.w - space * (n - 1)) / (n * c), a.h / (Math.ceil(most / c) * 1.28));
        if (size > cell) [cell, across] = [size, c];
      }
      const column = across * cell;
      const left = a.x + (a.w - n * column - (n - 1) * space) / 2;
      groups.forEach((g, at) => {
        const x = left + at * (column + space);
        for (let q = 0; q < g.papers; q++, i++) {
          const p = this.papers[i];
          p.toX = x + ((q % across) + 0.5) * cell;
          p.toY = floor - (Math.floor(q / across) + 0.5) * cell * 1.28;
          p.toTurn = 0;
          p.toAlpha = 1;
          p.color = g.color;
        }
        const value = g.value ?? 0;
        tags.push({
          x: x + column / 2, top: floor - Math.ceil(g.papers / across) * cell * 1.28, bottom: floor, width: column + space * 0.9, color: g.color,
          label: g.label as K, value: n > 3 && this.width < 560 ? `${(value / 1000).toFixed(1)}k` : value.toLocaleString("en-IN"),
        });
      });
      this.toSize = cell * 0.8;
    }
    for (; i < this.papers.length; i++) {
      const p = this.papers[i];
      Object.assign(p, { toAlpha: 0, toX: this.width + 40, toY: a.y + p.r1 * a.h, toTurn: 0 });
    }
    if (!this.started) { // the first time the papers fall from above
      this.started = true;
      this.size = this.toSize;
      for (const p of this.papers) Object.assign(p, { x: p.toX || this.width, y: -40 - p.r1 * this.height * 1.4, turn: p.r2 * 6, alpha: 1 });
    }
    if (this.calm) for (const p of this.papers) Object.assign(p, { x: p.toX, y: p.toY, turn: p.toTurn, alpha: p.toAlpha });
    this.onTags(tags);
    this.run();
  }

  private run() {
    if (!this.raf && this.scene >= 0) this.raf = requestAnimationFrame(() => this.draw());
  }

  private draw() {
    this.raf = 0;
    const { pen, cursor, papers } = this;
    if (!pen) return;
    pen.clearRect(0, 0, this.width, this.height);
    this.size += (this.toSize - this.size) * (this.calm ? 1 : 0.12);
    const w = this.size, h = w * 1.22, reach = 74;
    let moving = 0;
    for (const p of papers) {
      let { toX, toY } = p;
      const dx = p.x - cursor.x, dy = p.y - cursor.y, d2 = dx * dx + dy * dy;
      if (p.toAlpha && d2 < reach * reach) { // papers step away from the cursor
        const d = Math.sqrt(d2) || 1, push = (reach - d) * 0.75;
        toX += (dx / d) * push;
        toY += (dy / d) * push;
      }
      const e = p.speed * 1.25;
      p.x += (toX - p.x) * e;
      p.y += (toY - p.y) * e;
      p.turn += (p.toTurn - p.turn) * e;
      p.alpha += (p.toAlpha - p.alpha) * 0.1;
      moving = Math.max(moving, Math.abs(toX - p.x), Math.abs(toY - p.y));
      if (p.alpha < 0.02 || p.y < -50) continue;
      pen.save();
      pen.globalAlpha = p.alpha;
      pen.translate(p.x, p.y);
      pen.rotate(p.turn);
      pen.fillStyle = p.color;
      pen.beginPath();
      pen.roundRect(-w / 2, -h / 2, w, h, w * 0.14);
      pen.fill();
      if (w > 7) {
        pen.fillStyle = "rgba(255,255,255,.62)";
        for (let i = 0; i < 3; i++) pen.fillRect(-w * 0.3, -h * 0.24 + i * h * 0.19, w * (i === 2 ? 0.36 : 0.6), Math.max(1, h * 0.07));
      }
      pen.restore();
    }
    if (moving > 0.4) this.run();
  }
}
