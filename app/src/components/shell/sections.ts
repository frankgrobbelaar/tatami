import { ChartNoAxesGantt, type LucideIcon, Minimize, Sun } from "lucide-react";

export interface Section {
  path: string;
  label: string;
  icon: LucideIcon;
  /** Its icon's line, where the boards draw it bolder than the rest's 1.8. */
  stroke?: number;
  /** Kept apart at the rail's far end, as the boards draw Settings. */
  apart?: boolean;
}

/** The places in Tatami, in nav rail order: Shrink and Jobs, and Settings at its foot. The icons
 * are lucide's nearest to the boards' own. */
export const sections: Section[] = [
  { path: "/", label: "Shrink", icon: Minimize },
  { path: "/jobs", label: "Jobs", icon: ChartNoAxesGantt, stroke: 2.2 },
  { path: "/settings", label: "Settings", icon: Sun, apart: true },
];

/** The section a page sits in, whose tile stays lit while it's open: its address's first part. */
export function sectionOf(pathname: string): string {
  const [, first = ""] = pathname.split("/");
  return `/${first}`;
}
