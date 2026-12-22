import { useEffect, useRef } from "react";
import { type JobNow, useJobs } from "@/lib/engine";
import { finishAbout } from "@/lib/figures";
import { type Outside, showOutside } from "@/lib/taskbar";

/**
 * The running job, outside the window: its bar on the taskbar button (paused when it is), and its
 * words in the tray's tooltip ("Tatami · 36% · done Fri about 04:10"). Draws nothing itself, and
 * tells the shell only when what it shows changes.
 */
export function ProgressOutside() {
  const jobs = useJobs().data;
  const told = useRef<string | null>(null);
  const now = jobs ? jobs.now : undefined;
  const progress = now === undefined ? undefined : outside(now);
  const words = now ? wordsFor(now, new Date()) : null;
  useEffect(() => {
    if (progress === undefined) return; // not heard from the engine yet
    const said = JSON.stringify([progress, words]);
    if (said === told.current) return;
    told.current = said;
    showOutside(progress, words);
  }, [progress, words]);
  return null;
}

/** The taskbar button's bar for the job running, or none: paused (yellow) while the owner has
 * paused it, or it waits for something only they can sort (room on a drive, a drive connected). */
function outside(now: JobNow | null): Outside | null {
  if (!now) return null;
  const stuck = now.waitingFor !== null && !now.waitingFor.startsWith("the night");
  return { percent: Math.floor(now.progress * 100), paused: now.state === "paused" || stuck };
}

/** The tooltip's words after "Tatami": "36% · done Fri about 04:10". */
export function wordsFor(now: JobNow, clock: Date): string {
  const percent = `${Math.floor(now.progress * 100)}%`;
  if (now.state === "paused") return `paused at ${percent}`;
  if (now.waitingFor) return `${percent} · waiting for ${now.waitingFor}`;
  if (now.finish)
    return `${percent} · done ${finishAbout(now.finish, now.giveOrTake, clock, "short")}`;
  return percent;
}
