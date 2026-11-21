import { clsx } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// The type scale in styles/globals.css (@theme --text-*). tailwind-merge has to know these are font SIZES: left to its
// defaults it reads `text-small` as a text COLOUR and drops it whenever a colour class (text-muted ...) sits beside it.
export const TEXT_SIZES = ["caption", "small", "ui", "body", "body-lg", "lead", "title", "heading", "figure", "display"];

const twMerge = extendTailwindMerge({ extend: { theme: { text: TEXT_SIZES } } });

/**
 * Combines conditional classes and merges conflicting Tailwind classes.
 * @param {...any} inputs - Class names, conditionals, objects, or arrays.
 * @returns {string} Merged class names string.
 */
export function cn(...inputs) {
  return twMerge(clsx(inputs));
}
