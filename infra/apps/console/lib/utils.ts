export function downloadCSV(rows: string[][], name: string): void {
  const csv = rows
    .map(r => r.map(c => `"${String(c).replace(/"/g, '""')}"`).join(","))
    .join("\n");
  const a = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8;" })),
    download: name,
  });
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

export function buildPath(
  data: number[],
  W: number,
  H: number,
  padX = 24,
  padY = 16,
): { line: string; area: string; xs: number[]; ys: number[] } {
  const max = Math.max(...data) || 1;
  const xs = data.map((_, i) => padX + (i / (data.length - 1)) * (W - padX * 2));
  const ys = data.map(v => padY + (H - padY * 2) * (1 - v / max));
  const line = xs
    .map((x, i) => {
      if (i === 0) return `M ${x.toFixed(1)} ${ys[i].toFixed(1)}`;
      const c = ((xs[i - 1] + x) / 2).toFixed(1);
      return `C ${c} ${ys[i - 1].toFixed(1)} ${c} ${ys[i].toFixed(1)} ${x.toFixed(1)} ${ys[i].toFixed(1)}`;
    })
    .join(" ");
  const BL = padY + H - padY * 2;
  return {
    line,
    area: `${line} L ${xs[xs.length - 1].toFixed(1)} ${BL} L ${xs[0].toFixed(1)} ${BL} Z`,
    xs,
    ys,
  };
}
