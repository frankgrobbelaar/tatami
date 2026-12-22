import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow, type ProgressBarStatus } from "@tauri-apps/api/window";

/** How far the running job has got, as the taskbar button shows it: out of 100, or paused. */
export interface Outside {
  percent: number;
  paused: boolean;
}

/** The taskbar button's states, as Tauri names them (its `ProgressBarStatus`). */
const STATUS = {
  none: "none" as ProgressBarStatus,
  normal: "normal" as ProgressBarStatus,
  paused: "paused" as ProgressBarStatus,
};

/**
 * Shows the running job outside the window: on the taskbar button (its bar, paused when the job
 * is), and in the tray's tooltip ("Tatami · 36% · done Fri about 04:10"; the shell writes the
 * "Tatami"). Nothing running clears both. A window that can't show it (none, in a test) is let be.
 */
export function showOutside(progress: Outside | null, words: string | null) {
  try {
    getCurrentWindow()
      .setProgressBar(
        progress
          ? {
              status: progress.paused ? STATUS.paused : STATUS.normal,
              progress: Math.min(100, Math.max(0, Math.floor(progress.percent))),
            }
          : { status: STATUS.none },
      )
      .catch(() => undefined);
  } catch {
    // no taskbar button to show it on
  }
  void Promise.resolve()
    .then(() => invoke("set_tray_tooltip", { words }))
    .catch(() => undefined);
}
