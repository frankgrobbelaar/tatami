import { invoke } from "@tauri-apps/api/core";

/**
 * Opens the downloads page in the browser: every version, newest first, with what changed.
 * The shell holds the address (src-tauri/src/links.rs), so the window can't open anything else.
 */
export function openDownloadsPage() {
  return invoke<void>("open_downloads_page");
}

/**
 * Opens THIRD-PARTY-NOTICES.txt, which comes with Tatami and lists everything inside it with its
 * licence, in the PC's text editor. The shell knows where it is (src-tauri/src/links.rs); a
 * development build has none, and says so.
 */
export function openNotices() {
  return invoke<void>("open_notices");
}
