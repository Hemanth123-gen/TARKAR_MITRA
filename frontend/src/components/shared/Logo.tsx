/** A speech bubble with a voice inside. `light` is for dark bars (staff pages). */
export default function Logo({ size, light = false }: { size?: number; light?: boolean }) {
  return (
    <svg className="mk shrink-0" width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <path className="bub" d="M4 3h24a3 3 0 0 1 3 3v15a3 3 0 0 1-3 3H14l-7 6v-6H4a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3z" fill={light ? "#fff" : "#6a3fb0"} />
      <g stroke={light ? "#6a3fb0" : "#fff"} strokeWidth="2.2" strokeLinecap="round">
        <path d="M9 11.5v4" /><path d="M13.7 8.5v10" /><path d="M18.3 10.5v6" /><path d="M23 12.5v2" />
      </g>
    </svg>
  );
}
