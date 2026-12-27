/** Lines around the officer's photo that answer to the voice. Drawn on a 520 x 600 sheet. */
export type OfficerMode = "speak" | "listen" | "think" | "";

const W = 300, H = 372, R = 36, CX = 260, CY = 300, COUNT = 132;
const ARC = (Math.PI / 2) * R;
const SIDES = [W - 2 * R, ARC, H - 2 * R, ARC, W - 2 * R, ARC, H - 2 * R, ARC];
const LENGTH = SIDES.reduce((a, b) => a + b, 0);

/** Point on the rounded photo frame, and the direction that points away from it. */
function onFrame(d: number): [number, number, number, number] {
  let side = 0;
  while (d > SIDES[side] && side < 7) d -= SIDES[side++];
  const x = W / 2, y = H / 2;
  if (side === 0) return [-x + R + d, -y, 0, -1];
  if (side === 2) return [x, -y + R + d, 1, 0];
  if (side === 4) return [x - R - d, y, 0, 1];
  if (side === 6) return [-x, y - R - d, -1, 0];
  const a = ((side - 3) / 2) * (Math.PI / 2) + d / R; // corners 1, 3, 5, 7
  const ox = side < 4 ? x - R : -x + R, oy = side === 1 || side === 7 ? -y + R : y - R;
  return [ox + R * Math.cos(a), oy + R * Math.sin(a), Math.cos(a), Math.sin(a)];
}

export function voiceRays(svg: SVGSVGElement) {
  const points = Array.from({ length: COUNT }, (_, i) => onFrame((LENGTH * i) / COUNT));
  const lines = points.map(() => document.createElementNS("http://www.w3.org/2000/svg", "line"));
  svg.replaceChildren(...lines);
  let time = 0, level = 0;
  return (dt: number, mouthOpen: number, mode: OfficerMode) => {
    time += dt;
    const to = mode === "speak" ? 0.3 + mouthOpen * 0.8
      : mode === "listen" ? 0.45 + 0.4 * Math.abs(Math.sin(time * 5.3) * Math.sin(time * 2.1)) : mode === "think" ? 0.22 : 0.1;
    level += (to - level) * (1 - Math.exp(-dt * 12));
    lines.forEach((line, i) => {
      const [x, y, nx, ny] = points[i];
      const u = (i / COUNT) * Math.PI * 2;
      const wave = mode === "think" ? Math.max(0, Math.sin(u * 2 - time * 5)) * 1.6
        : 0.35 + 0.65 * Math.abs(Math.sin(u * 7 + time * 2.4) * Math.cos(u * 4 - time * 1.7));
      const from = 14, till = from + 5 + level * wave * 62;
      line.setAttribute("x1", String(CX + x + nx * from));
      line.setAttribute("y1", String(CY + y + ny * from));
      line.setAttribute("x2", String(CX + x + nx * till));
      line.setAttribute("y2", String(CY + y + ny * till));
    });
  };
}
