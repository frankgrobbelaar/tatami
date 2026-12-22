import { focusManager } from "@tanstack/react-query";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { useEffect } from "react";

/**
 * Screens ask again as Tatami's window gets the focus: back from File Explorer, Shrink's tree has
 * what changed there. TanStack Query asks again when the page becomes visible, which never happens
 * when the owner comes back from File Explorer beside Tatami (the window stays visible), so the
 * window's own focus (Tauri's focus event) is another reason to ask, beside the page becoming
 * visible. The focus going is never said as the page being away: TanStack would stop what's asked
 * every so often (a job's progress) while it thinks the page is, and that must go on while File
 * Explorer has the focus. Asked once, for the whole window. Mado's way (its lib/focus.ts).
 */
export function useWindowFocus() {
  useEffect(() => {
    focusManager.setEventListener((focus) => {
      // `focus()` with nothing says to look again: focused as the page's visibility says.
      const visible = () => focus();
      window.addEventListener("visibilitychange", visible, false);
      let stop: (() => void) | null = null;
      let over = false;
      try {
        getCurrentWindow()
          .onFocusChanged(({ payload }) => {
            if (payload) focus();
          })
          .then((unlisten) => {
            if (over) unlisten();
            else stop = unlisten;
          })
          .catch(() => undefined); // no window to follow: the page's visibility alone
      } catch {
        // no Tauri window at all (the screens' pictures, say): the same
      }
      return () => {
        over = true;
        window.removeEventListener("visibilitychange", visible);
        stop?.();
      };
    });
  }, []);
}
