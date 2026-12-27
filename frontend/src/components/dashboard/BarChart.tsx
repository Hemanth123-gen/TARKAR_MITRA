/** Small accessible horizontal bar chart (inline SVG, no chart library). A data table is the text equivalent. */
export default function BarChart({ title, data, color = "#0b6e6a" }: {
  title: string; data: { label: string; value: number }[]; color?: string;
}) {
  const max = Math.max(1, ...data.map((d) => d.value));
  const rowH = 30;
  const labelW = 130;
  const width = 420;
  const height = Math.max(rowH, data.length * rowH);
  return (
    <figure className="card">
      <figcaption className="mb-2 font-bold">{title}</figcaption>
      <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full" role="img"
           aria-label={`${title}: ${data.map((d) => `${d.label} ${d.value}`).join(", ")}`}>
        {data.map((d, i) => {
          const w = ((width - labelW - 50) * d.value) / max;
          const y = i * rowH;
          return (
            <g key={d.label}>
              <text x={labelW - 8} y={y + rowH / 2 + 5} textAnchor="end" fontSize="13" fill="#1b1f24">{d.label}</text>
              <rect x={labelW} y={y + 6} width={Math.max(2, w)} height={rowH - 12} rx="3" fill={color} />
              <text x={labelW + Math.max(2, w) + 6} y={y + rowH / 2 + 5} fontSize="13" fill="#1b1f24" fontWeight="600">{d.value}</text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}
