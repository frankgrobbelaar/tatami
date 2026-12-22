import { afterEach, describe, expect, it, vi } from "vitest";
import { showTheme, startingTheme, THEMES } from "./theme";
import script from "./theme-script.js?raw";

/** Runs what the shell runs before the page (app/src-tauri/src/look.rs): the theme it kept when
 * it made the window, then this script. */
function runShellScript(kept: string) {
  window.__TATAMI_THEME__ = kept;
  new Function(script)();
}

const root = document.documentElement;

describe("the theme before the first frame", () => {
  afterEach(() => {
    if (!document.documentElement) document.appendChild(root);
    delete window.__TATAMI_THEME__;
    delete root.dataset.theme;
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("is the one the shell keeps, on the page before anything else runs", () => {
    runShellScript("igusa");

    expect(root.dataset.theme).toBe("igusa");
    expect(startingTheme()).toBe("igusa");
  });

  it("waits for the page's root when the script runs before there is one", async () => {
    root.remove(); // as WebView2 runs it: before the page is read
    runShellScript("heri");
    expect(root.dataset.theme).toBeUndefined();

    document.appendChild(root);
    await Promise.resolve(); // what watches for it hears at once, before anything is painted

    expect(root.dataset.theme).toBe("heri");
  });

  it("is the newest chosen this session when the page is loaded again", () => {
    for (const { value } of THEMES) {
      showTheme(value); // chosen after the window was made with Igusa
      delete root.dataset.theme;

      runShellScript("igusa");

      expect(root.dataset.theme).toBe(value);
      expect(startingTheme()).toBe(value);
    }
  });

  it("is the shell's when the session can't be read", () => {
    showTheme("heri");
    delete root.dataset.theme;
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("Storage is switched off.", "SecurityError");
    });

    runShellScript("igusa");

    expect(root.dataset.theme).toBe("igusa");
  });

  it("is the shell's when the session holds no theme", () => {
    sessionStorage.setItem("tatami-theme", "neon");

    runShellScript("heri");

    expect(root.dataset.theme).toBe("heri");
  });

  it("is Sumi when the shell said nothing", () => {
    runShellScript("neon");

    expect(root.dataset.theme).toBeUndefined(); // the page's own: Sumi (styles/tokens.css)
    expect(startingTheme()).toBe("sumi");
  });
});

describe("showTheme", () => {
  /** Windows' animation effects: on (motion) or off. */
  function motion(on: boolean) {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: query === "(prefers-reduced-motion: reduce)" && !on,
    }));
  }

  /** A view transition as Edge runs it: the old page is kept on screen while `change` runs. */
  function viewTransitions() {
    const changes: Promise<void>[] = [];
    const start = vi.fn((change: () => Promise<void> | void) => {
      changes.push(Promise.resolve(change()));
      return {} as ViewTransition;
    });
    Object.defineProperty(document, "startViewTransition", { value: start, configurable: true });
    return { start, changed: () => Promise.all(changes) };
  }

  afterEach(() => {
    delete root.dataset.theme;
    // biome-ignore lint/suspicious/noExplicitAny: taking away what the test put on the document
    delete (document as any).startViewTransition;
    sessionStorage.clear();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("puts the theme on the page at once, and keeps it for a reload", () => {
    showTheme("heri");

    expect(root.dataset.theme).toBe("heri");
    expect(sessionStorage.getItem("tatami-theme")).toBe("heri");
  });

  it("still puts it on the page when the session keeps nothing", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("Storage is switched off.", "SecurityError");
    });

    showTheme("igusa");

    expect(root.dataset.theme).toBe("igusa");
  });

  it("fades the whole window into the new theme as one", async () => {
    motion(true);
    const transitions = viewTransitions();

    showTheme("igusa");
    await transitions.changed();

    expect(transitions.start).toHaveBeenCalledTimes(1);
    expect(root.dataset.theme).toBe("igusa");
  });

  it("changes without fading when Windows' animation effects are off", () => {
    motion(false);
    const transitions = viewTransitions();

    showTheme("heri");

    expect(transitions.start).not.toHaveBeenCalled();
    expect(root.dataset.theme).toBe("heri");
  });

  it("doesn't fade into the theme the page already wears", () => {
    motion(true);
    root.dataset.theme = "heri";
    const transitions = viewTransitions();

    showTheme("heri");

    expect(transitions.start).not.toHaveBeenCalled();
  });
});
