"use client";
import { memo, useId, type RefObject } from "react";

/** The officer, a passport photo drawn in code. lib/officer-face.ts moves the parts marked with data-*. */
function OfficerDrawing({ svg }: { svg: RefObject<SVGSVGElement | null> }) {
  const id = useId().replace(/\W/g, "");
  const u = (k: string) => `url(#${id}-${k})`;
  return (
    <svg ref={svg} viewBox="30 58 340 408" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">
      <defs>
      <linearGradient id={`${id}-oBg`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#f4effb" /><stop offset="1" stopColor="#d5c6ec" /></linearGradient>
      <linearGradient id={`${id}-oSk`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#d79a72" /><stop offset=".55" stopColor="#c88660" /><stop offset="1" stopColor="#ac6a48" /></linearGradient>
      <linearGradient id={`${id}-oNk`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#8e5237" /><stop offset=".45" stopColor="#b87651" /><stop offset="1" stopColor="#c28059" /></linearGradient>
      <linearGradient id={`${id}-oHr`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#3a2b33" /><stop offset=".5" stopColor="#1f161c" /><stop offset="1" stopColor="#150e13" /></linearGradient>
      <linearGradient id={`${id}-oSr`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#b79be0" /><stop offset="1" stopColor="#8a67c4" /></linearGradient>
      <linearGradient id={`${id}-oBl`} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#6a4496" /><stop offset="1" stopColor="#4a2c70" /></linearGradient>
      <radialGradient id={`${id}-oIr`}><stop offset="0" stopColor="#2a1610" /><stop offset=".55" stopColor="#4a2817" /><stop offset="1" stopColor="#24120c" /></radialGradient>
      <radialGradient id={`${id}-oCh`}><stop offset="0" stopColor="#c9614c" stopOpacity=".34" /><stop offset="1" stopColor="#c9614c" stopOpacity="0" /></radialGradient>
      <radialGradient id={`${id}-oLt`}><stop offset="0" stopColor="#f3c39c" stopOpacity=".62" /><stop offset="1" stopColor="#f3c39c" stopOpacity="0" /></radialGradient>
      <filter id={`${id}-oB3`} x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="3" /></filter><filter id={`${id}-oB7`} x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="7" /></filter>
      <clipPath id={`${id}-oFc`}><path d="M134 186C131 128 160 102 200 102s69 26 66 84c-1 40-11 68-31 92-13 16-24 23-35 23s-22-7-35-23c-20-24-30-52-31-92z" /></clipPath>
      <clipPath id={`${id}-eye0`}><path data-lid={0} /></clipPath><clipPath id={`${id}-eye1`}><path data-lid={1} /></clipPath><clipPath id={`${id}-mouth`}><path data-in /></clipPath></defs>
      <rect width="400" height="480" fill={u("oBg")} />
      <g data-body>
      <ellipse cx="200" cy="178" rx="84" ry="92" fill={u("oHr")} /><path d="M122 200c-4 44 2 74 20 92 14 12 100 12 116 0 18-18 24-48 20-92z" fill="#1b1218" /><ellipse cx="254" cy="276" rx="30" ry="32" fill={u("oHr")} /><path d="M236 262c10-10 28-10 38 2M234 274c12-10 32-10 44 3M238 288c12-8 26-8 38 1" stroke="#4a3942" strokeWidth="1.6" fill="none" />
      <path d="M14 480c2-70 38-98 98-116 34-10 52-18 56-34l64 0c4 16 22 24 56 34 60 18 96 46 98 116z" fill={u("oBl")} />
      <path d="M166 262h68c0 38 2 64 14 82 4 8 12 14 20 18-14 42-42 62-68 62s-54-20-68-62c8-4 16-10 20-18 12-18 14-44 14-82z" fill={u("oNk")} /><path d="M166 284c10 18 22 26 34 26s24-8 34-26v20c-8 18-20 28-34 28s-26-10-34-28z" fill="#6f3d28" opacity=".5" filter={u("oB3")} />
      <path d="M152 366c14 8 30 12 48 12s34-4 48-12" stroke="#a5653f" strokeWidth="2" fill="none" opacity=".5" />
      <path d="M150 352c4 34 24 58 50 58s46-24 50-58" fill="none" stroke="#d8ab4e" strokeWidth="2.4" /><circle cx="200" cy="412" r="5" fill="#d8ab4e" />
      <path d="M112 364c30 46 60 82 88 116H14c2-70 38-98 98-116z" fill={u("oBl")} /><path d="M130 358c22 52 50 90 82 122h-28c-34-34-60-70-78-114z" fill="#3d2360" opacity=".55" />
      <path d="M276 356c40 10 74 24 92 50 12 18 18 42 18 74H120c70-20 128-62 156-124z" fill={u("oSr")} /><path d="M276 356c-28 62-86 104-156 124h34c66-22 116-62 142-118z" fill="#5b3590" /><path d="M280 361c-26 58-78 98-142 118" stroke="#e3c06c" strokeWidth="2.6" fill="none" /><path d="M290 362c-26 58-74 98-134 118" stroke="#e3c06c" strokeWidth="1.2" fill="none" />
      <path d="M314 374c-14 44-50 82-92 106M340 388c-12 38-38 70-68 92M364 412c-8 28-24 52-42 68" stroke="#6f4bab" strokeWidth="3" fill="none" opacity=".45" filter={u("oB3")} />
      <g transform="translate(66 420) rotate(-5)"><rect width="66" height="44" rx="5" fill="#fff" /><rect x="6" y="8" width="17" height="21" rx="2.5" fill="#cdbce8" /><path d="M29 12h30M29 19h24M29 26h28" stroke="#6a3fb0" strokeWidth="3" /><path d="M6 36h52" stroke="#d9cdeb" strokeWidth="3" /><path d="M27 0v-6h12v6" fill="none" stroke="#b9b2c4" strokeWidth="3" /></g>
      </g>
      <g data-head>
      <ellipse cx="133" cy="212" rx="11" ry="21" fill="#b9754f" /><ellipse cx="267" cy="212" rx="11" ry="21" fill="#a4623f" /><path d="M129 204c4 4 6 10 4 18M271 204c-4 4-6 10-4 18" stroke="#8d5034" strokeWidth="2" fill="none" /><circle cx="132" cy="236" r="4.5" fill="#e3c06c" /><circle cx="268" cy="236" r="4.5" fill="#d1a94f" />
      <path d="M134 186C131 128 160 102 200 102s69 26 66 84c-1 40-11 68-31 92-13 16-24 23-35 23s-22-7-35-23c-20-24-30-52-31-92z" fill={u("oSk")} />
      <g clipPath={u("oFc")}><path d="M270 150c-8 60-22 118-62 158h80z" fill="#8a4c31" opacity=".36" filter={u("oB7")} /><path d="M128 230c10 40 32 66 60 80h-70z" fill="#8a4c31" opacity=".24" filter={u("oB7")} /><ellipse cx="190" cy="150" rx="42" ry="24" fill={u("oLt")} /><ellipse cx="160" cy="240" rx="27" ry="21" fill={u("oCh")} /><ellipse cx="240" cy="240" rx="27" ry="21" fill={u("oCh")} /><ellipse cx="160" cy="226" rx="20" ry="11" fill={u("oLt")} /><ellipse cx="237" cy="226" rx="17" ry="9" fill={u("oLt")} opacity=".6" /><ellipse cx="199" cy="288" rx="16" ry="7" fill={u("oLt")} /><ellipse cx="168" cy="198" rx="24" ry="13" fill="#8d4f35" opacity=".28" filter={u("oB3")} /><ellipse cx="232" cy="198" rx="24" ry="13" fill="#8d4f35" opacity=".3" filter={u("oB3")} /><path d="M126 200c-2-60 26-84 72-86 48 2 78 26 74 86l12-60-84-60-86 60z" fill="#5a2f20" opacity=".45" filter={u("oB7")} /></g>
      <path d="M209 196c3 18 7 30 7 40 0 5-3 8-8 9" fill="none" stroke="#96583a" strokeWidth="2.4" strokeLinecap="round" opacity=".55" filter={u("oB3")} /><path d="M197 196c-1 16-2 28-2 40" stroke="#efbd96" strokeWidth="7" strokeLinecap="round" opacity=".5" filter={u("oB3")} />
      <path d="M184 240c1 6 6 7 9 5 4 3 10 3 14 0 3 2 8 1 9-5" fill="none" stroke="#8a4b30" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /><ellipse cx="199" cy="236" rx="6" ry="4" fill="#f5cba8" opacity=".55" filter={u("oB3")} /><circle cx="185.5" cy="240" r="1.7" fill="#f2d487" />
      <g data-brow={0}><path d="M147 182c8-10 23-14 40-9 1 2 0 4-1 5-15-3-27-2-39 4z" fill="#23171a" /></g><g data-brow={1}><path d="M253 182c-8-10-23-14-40-9-1 2 0 4 1 5 15-3 27-2 39 4z" fill="#1f1417" /></g>
      {[0, 1].map((k) => {
        const x = k ? 231 : 169;
        return (
          <g key={k}>
            <path data-white={k} fill="#fbf5f1" />
            <g clipPath={`url(#${id}-eye${k})`}>
              <g data-iris><circle cx={x} cy="203" r="9.2" fill={u("oIr")} /><circle cx={x} cy="203" r="4" fill="#0e0705" /><circle cx={x + 3} cy="199.5" r="2.5" fill="#fff" /><circle cx={x - 3} cy="206.5" r="1.2" fill="#fff" opacity=".55" /></g>
              <path data-shade={k} fill="none" stroke="#5c3326" strokeWidth="6" opacity=".3" />
            </g>
            <path data-low={k} fill="none" stroke="#7f4630" strokeWidth="1.4" />
            <path data-lash={k} fill="none" stroke="#160d0f" strokeWidth="3.6" strokeLinecap="round" />
            <path data-crease={k} fill="none" stroke="#8c4f35" strokeWidth="1.7" strokeLinecap="round" opacity=".8" />
          </g>
        );
      })}
      <ellipse cx="200" cy="170" rx="4.3" ry="4.8" fill="#a11d3f" />
      <path d="M199 98c-34 1-64 22-70 62-3 20-1 38 4 52 1-34 14-62 38-78 12-8 22-13 30-18 8 5 17 9 28 17 24 16 37 44 38 79 5-14 7-32 4-52-6-40-38-63-72-62z" fill={u("oHr")} /><path d="M200 102c-28 6-50 24-58 58M200 106c-22 8-42 24-50 50M202 104c28 6 48 24 56 58M203 108c22 8 38 24 47 48" stroke="#59454f" strokeWidth="1.5" fill="none" opacity=".8" /><path d="M200 98v17" stroke="#c88660" strokeWidth="1.8" />
      <path data-in2 fill="#3b1013" /><g clipPath={`url(#${id}-mouth)`}><path data-tongue fill="#b4504f" /><path data-teeth fill="#fdf8f2" /></g><path data-up fill="#a24a44" /><path data-dn fill="#b95d54" /><path data-gl fill="none" stroke="#eda694" strokeWidth="2.2" strokeLinecap="round" opacity=".5" /><path data-cr fill="none" stroke="#8a4b30" strokeWidth="1.7" strokeLinecap="round" opacity=".6" />
      </g>
    </svg>
  );
}
export default memo(OfficerDrawing);
