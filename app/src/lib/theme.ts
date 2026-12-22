import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { invoke } from "@tauri-apps/api/core";

/**
 * Tatami's theme: its whole look, colours, type and shapes, each in light and dark. Sumi is the
 * default. The shell keeps the choice, and its script puts it on the page before the first frame
 * (theme-script.js): the page wears it as `data-theme` on <html>, and styles/tokens.css does the
 * rest. Mirrors `Theme` in src-tauri/src/look.rs.
 */
export type Theme = "sumi" | "igusa" | "heri";

export const THEMES: readonly { value: Theme; label: string }[] = [
  { value: "sumi", label: "Sumi" },
  { value: "igusa", label: "Igusa" },
  { value: "heri", label: "Heri" },
];

declare global {
  interface Window {
    /** The theme to start in, as the shell's script leaves it before anything else runs: the one
     * the shell keeps, or the newest chosen since, should the page have been reloaded. */
    __TATAMI_THEME__?: string;
  }
}

const KEY = ["shell", "theme"];
/** Where the session keeps the theme the page wears, so a reload starts in the newest choice.
 * The shell's script reads it (theme-script.js). */
const WORN = "tatami-theme";

function isTheme(value: unknown): value is Theme {
  return THEMES.some((each) => each.value === value);
}

/** The theme to start in: the one the shell's script put on the page, else Sumi. */
export function startingTheme(): Theme {
  const told = window.__TATAMI_THEME__;
  return isTheme(told) ? told : "sumi";
}

/**
 * Puts a theme on the page, and a reload starts in it. The whole window changes at once and fades
 * in as one, a view transition whose time and curve are in styles/tokens.css, once the theme's
 * fonts are in, so nothing changes after the rest. With Windows' animation effects off, it
 * changes without fading.
 */
export function showTheme(theme: Theme) {
  const root = document.documentElement;
  const wear = () => {
    root.dataset.theme = theme;
  };
  const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  if (root.dataset.theme !== theme && !still && document.startViewTransition) {
    document.startViewTransition(async () => {
      wear();
      void root.offsetHeight; // the page in its new theme, which asks for the theme's fonts
      await document.fonts?.ready;
    });
  } else {
    wear();
  }
  try {
    sessionStorage.setItem(WORN, theme);
  } catch {
    // The session keeps nothing: a reload starts in the one the shell keeps.
  }
}

/** The theme the page wears now. */
function wornTheme(): Theme | undefined {
  const worn = document.documentElement.dataset.theme;
  return isTheme(worn) ? worn : undefined;
}

/** The theme chosen, as the shell keeps it. */
export function useTheme() {
  return useQuery({ queryKey: KEY, queryFn: () => invoke<Theme>("theme") });
}

/** Chooses the theme, from now and at every start: the page wears it at once, and goes back to
 * the one the shell keeps (else the one it wore) should the shell not keep it. */
export function useSetTheme() {
  const queries = useQueryClient();
  return useMutation({
    mutationFn: (theme: Theme) => invoke<Theme>("set_theme", { theme }),
    onMutate: (theme) => {
      const worn = wornTheme();
      showTheme(theme);
      return worn;
    },
    onSuccess: (theme) => queries.setQueryData(KEY, theme),
    onError: (_error, _theme, worn) => {
      // The shell didn't keep it: back to the one it has.
      showTheme(queries.getQueryData<Theme>(KEY) ?? worn ?? startingTheme());
    },
  });
}
