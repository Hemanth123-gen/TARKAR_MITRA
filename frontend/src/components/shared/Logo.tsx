export default function Logo({ size = 40 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden="true" focusable="false" className="shrink-0">
      <rect width="40" height="40" rx="10" fill="#a11d57" />
      <path d="M8 17v6M14 12v16M20 8v24M26 13v14M32 17v6" stroke="#fff" strokeWidth="3.5" strokeLinecap="round" />
    </svg>
  );
}
