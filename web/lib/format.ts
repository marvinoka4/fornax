/** British English number formatting. No dashes other than the plain minus sign. */

const nf = (digits: number) => new Intl.NumberFormat("en-GB", { minimumFractionDigits: digits, maximumFractionDigits: digits });

export function formatNumber(x: number, digits = 1): string {
  return nf(digits).format(x);
}
export const formatKw = (x: number, digits = 0) => `${formatNumber(x, digits)} kW`;
export const formatPercent = (x: number, digits = 1) => `${formatNumber(x, digits)} %`;
export const formatUsd = (x: number) => `USD ${formatNumber(Math.round(x), 0)}`;
export function formatYears(x: number | null, digits = 1): string {
  return x === null ? "No payback" : `${formatNumber(x, digits)} years`;
}
export function formatScientific(x: number, digits = 2): string {
  if (x === 0) return "0";
  return x.toExponential(digits).replace("e", " x 10^").replace("^+", "^");
}

/** Engineering notation for residuals, for example 3.55e-15. */
export function formatExp(x: number, digits = 2): string {
  return x === 0 ? "0" : x.toExponential(digits);
}
