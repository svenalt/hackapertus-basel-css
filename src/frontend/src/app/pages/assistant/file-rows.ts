/**
 * How many chips of a wrapping row fit in `rows` rows, when those that do not fit are
 * replaced by one "+N" chip of width `more` at the end. Lays the chips out as flex-wrap
 * does: a chip goes to the next row when it does not fit next to the ones before it.
 */
export function chipsThatFit(widths: number[], more: number, width: number, gap: number, rows: number): number {
  const fits = (items: number[]): boolean => {
    let row = 1;
    let used = 0;
    for (const w of items) {
      const need = used ? used + gap + w : w;
      // Half a pixel of slack: the browser rounds widths too.
      if (used && need > width + 0.5) {
        row++;
        used = w;
      } else {
        used = need;
      }
    }
    return row <= rows;
  };
  if (fits(widths)) return widths.length;
  for (let k = widths.length - 1; k > 0; k--) {
    if (fits([...widths.slice(0, k), more])) return k;
  }
  return 0;
}
