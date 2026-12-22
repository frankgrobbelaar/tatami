// What Tatami's window runs before the page, once the shell has told it the theme it keeps
// (`window.__TATAMI_THEME__ = "igusa";`, app/src-tauri/src/look.rs, which embeds this file as it
// is): puts the theme on <html> before the first frame, so the page never shows another first.
// A page loaded again in the same session starts in the newest theme chosen (lib/theme.ts keeps
// it there), not the one the window was made with. It runs before the page is read, while there's
// no <html> yet: then it waits for one, and wears the theme as it comes.
(() => {
  const themes = ["sumi", "igusa", "heri"]; // as `Theme` in lib/theme.ts
  let theme = window.__TATAMI_THEME__;
  try {
    const newest = window.sessionStorage.getItem("tatami-theme");
    if (themes.includes(newest)) theme = newest;
  } catch {
    // The session keeps nothing: the shell's theme stands.
  }
  if (!themes.includes(theme)) return;
  window.__TATAMI_THEME__ = theme;
  const wear = () => {
    const root = document.documentElement;
    if (root) root.dataset.theme = theme;
    return root !== null;
  };
  if (wear()) return;
  const watch = new MutationObserver(() => {
    if (wear()) watch.disconnect();
  });
  watch.observe(document, { childList: true });
})();
