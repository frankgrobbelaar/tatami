import { invoke } from "@tauri-apps/api/core";

/** Asks for a folder with Windows' folder picker. Null when it's cancelled. */
export function pickFolder(title: string) {
  return invoke<string | null>("pick_folder", { title });
}

/** Asks for one or more folders with Windows' folder picker. Null when it's cancelled. */
export function pickFolders(title: string) {
  return invoke<string[] | null>("pick_folders", { title });
}

/** Asks for one or more videos with Windows' file picker. Null when it's cancelled. */
export function pickVideos(title: string) {
  return invoke<string[] | null>("pick_videos", { title });
}

/** Asks for a Tatami export (its zip) with Windows' file picker. Null when it's cancelled. */
export function pickExport(title: string) {
  return invoke<string | null>("pick_export", { title });
}
