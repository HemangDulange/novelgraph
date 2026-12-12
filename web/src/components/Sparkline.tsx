interface Props {
  values: number[];
  current: number; // 1-based chapter
  width?: number;
  height?: number;
}

export function Sparkline({ values, current, width = 240, height = 44 }: Props) {
  const max = Math.max(...values, 1e-9);
  const n = values.length;
  const x = (i: number) => (n <= 1 ? width / 2 : (i / (n - 1)) * (width - 6) + 3);
  const y = (v: number) => height - 4 - (v / max) * (height - 10);
  const pts = values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const ci = Math.min(n, Math.max(1, current)) - 1;
  return (
    <svg className="sparkline" width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      <line x1={x(ci)} x2={x(ci)} y1={2} y2={height - 2} className="spark-now" />
      <polyline points={`${x(0)},${height - 4} ${pts} ${x(n - 1)},${height - 4}`} className="spark-area" />
      <polyline points={pts} className="spark-line" />
      <circle cx={x(ci)} cy={y(values[ci] ?? 0)} r={3} className="spark-dot" />
    </svg>
  );
}
