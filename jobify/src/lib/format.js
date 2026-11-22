/**
 * One number format for the whole interface: grouped with commas, en-US, like every figure in data/plans.js and the
 * policy pages ("1,500 AI credits", "43 roles"). Do not call toLocaleString() without a locale (it follows the browser,
 * so 100,000 becomes 1,00,000 for one visitor) and do not print a raw number next to a unit.
 */
const grouped = new Intl.NumberFormat("en-US");

/** 1500 -> "1,500". Anything that is not a finite number prints as "0". */
export const fmtNumber = (n) => grouped.format(Number.isFinite(Number(n)) ? Number(n) : 0);
