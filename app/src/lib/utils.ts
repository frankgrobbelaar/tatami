import { type ClassValue, clsx } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// Tatami's own scales (src/styles/tokens.css). tailwind-merge has to know them, or it would read
// text-13 as a colour and drop it next to text-muted.
export const fontSizes = [
  "9.5",
  "11",
  "11.5",
  "12",
  "12.5",
  "13",
  "13.5",
  "14",
  "14.5",
  "15",
  "18",
  "20",
  "22",
  "24",
  "26",
  "28",
  "30",
  "34",
];
export const radii = ["panel", "card", "field", "2", "4", "5"];

const twMerge = extendTailwindMerge({
  extend: { theme: { text: fontSizes, radius: radii } },
});

/** Joins class names; when two classes set the same thing, the later one wins. */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
