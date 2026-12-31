# App UI: guide for coding agents

The UI lives in `app/src`: React 19, TypeScript 7, Tailwind 4, built by Vite. The Rust shell in
`app/src-tauri` has [its own guide](src-tauri/AGENTS.md). Start with [../AGENTS.md](../AGENTS.md)
and [../CLAUDE.md](../CLAUDE.md).

## Where it stands

The window's frame and Tatami's screens: the title bar and the nav rail (Shrink, Jobs with the
running job's percentage, Settings), Shrink (what to shrink, where the copies go, the choices,
and what it comes to before it starts), Jobs (the job now, its nights, what's next and done, a
job's videos and a finished video's card), Setup's Tools step and its last, This PC, tested
there, Settings (General, Shrinking, This PC, Your data and About, with the updates), the update
card, the notes at the window's foot, the running job on the taskbar button and in the tray's
tooltip, and the way back from damaged records.

## Build to the design

- Every screen has a board on Tatami's design canvas, snapshotted in `docs/design/` (the Tatami
  Looks canvas as `docs/design/looks.html`). Match it: layout, spacing, copy, states. Its inline
  values map one to one to the tokens in `src/styles/tokens.css`.
- The look is chosen: three themes, Sumi the default, Igusa and Heri beside it, each whole (its
  colours, type, corners and a signature touch) in dark and light
  ([design.md](../docs/design.md#the-three-themes)). `src/styles/tokens.css` holds them: each
  token named for its job (`bg-panel`, `text-muted`, `rounded-card`), each theme's value under it.
  Use only tokens: Tailwind's own palette and scales are switched off on purpose; if a value isn't
  a token, ask the owner before adding one, with its value in all three themes, dark and light.
- A screen built from tokens is right in every theme. So a screen never names a theme's value and
  never asks which theme is on (the theme picker's swatches are the one exception), and a
  signature touch comes only with its shared part: the progress bar (`components/progress-bar.tsx`),
  the panel (`components/panel.tsx`), the rail, and the done mark (`components/status-mark.tsx`).
  No theme's accent means danger (Igusa's is green), so a problem says so with its hatched mark
  (`components/problem.tsx`), its words in the text's own colour.
- Light and dark come from the same classes: every colour token holds both (`light-dark()`), and
  the page follows the window's theme. So no `white/…` or `black/…` on the interface (`bg-raised`,
  `border-rule`, `bg-field`, `bg-well` instead); white and black only on video frames (the `frame`
  tokens), and in a part that stays dark, which carries `scheme-dark`. Check a new screen in all six combinations, each
  theme dark and light: `color-scheme: light` on `<html>` shows it light.
- One primary action per view; the rest are secondary or ghost buttons.
- Every screen designs its loading, empty and error states, and its small things: name the
  problem, say what Tatami did, offer the next step.
- Motion follows [design.md](../docs/design.md#motion): the tokens' times (`duration-120`, `200`,
  `320`, and 600 to 900 ms for charts and bars) and one curve (`ease-tatami`), `animate-fade-up`
  for entrances, and only `transform` and `opacity` move. Reduced motion is
  handled globally for CSS; don't work around it. Motion run from code (a smooth scroll, a number
  counting up) asks `prefers-reduced-motion` itself first, as `features/setup/parts.tsx` does. A
  progress bar glides to each figure the engine reports, never ahead of it.
- Accessible as built: real `<button>` and `<a>`, labels on icon-only buttons, visible focus, a
  keyboard path for everything, `role="alert"` or `role="status"` for messages that appear.
- Only the page scrolls. A page starts with its top, its header or a breadcrumb, carrying
  `page-top`, 22 px below the title bar as the boards draw it, so it stays put while the rest
  scrolls under it. Below itself it paints a band 0.625rem deep in the page's ground, so what
  scrolls up disappears a little below the title. At
  rest the band must cover nothing, so what follows a page top starts below the band and then as
  far again as a focus ring reaches (Mado found a deeper band covering cards).
- Nothing is cut off. A focus ring reaches 5 px outside its element (3 px off its edge, 2 px wide:
  `:focus-visible` in `src/styles/global.css`), and it isn't part of what a box scrolls through.
  Leave it that room inside anything that clips (a list that scrolls, a box with overflow hidden,
  the window's own edge), or draw the ring inside (`outline-offset-[-2px]`, as the title bar's
  window buttons do). Among tiles or rows that touch, lift a focused one over the rest
  (`focus-visible:z-2`). Tab through a new screen at 1280 × 800 and 1440 × 960, dark and light:
  every ring, outline and card border is whole.
- More about one thing opens in a card over the page (`components/ui/dialog.tsx`): below the
  title bar, the page dimming behind it, closed by Escape, its cross or a click beside it, with a
  header (`DialogHeader`). The card itself takes the focus as it opens, not its first button. A
  long card scrolls inside its body, its foot (`DialogFooter`) staying put. Panels are
  `components/panel.tsx`; Settings' sections, each titled outside its panels of rows, are
  `features/settings/panel.tsx` (`Section`, `Rows`, `Row`).
- While Tatami's records are damaged, the way back (`features/records/`) stands in for every page
  (`components/shell/app-shell.tsx`): the engine answers nothing else.
- Until setup is done, Shrink leads to it (`features/setup/`); its Tools step fetches what the
  engine's downloads list marks `setup`, then its last step tests this PC (POST /pc/test) and
  shows what it found as Settings › This PC does (`components/this-pc.tsx`), and Finish saves
  `setUp`.
- Settings are changed with `useChangeSettings` (`lib/engine.tsx`): `change({ keepAwake: false })`
  shows at once and sends the whole set (PUT /settings takes all of it), one change after another.
- The window can't open addresses itself: the shell opens the downloads page and the third-party
  notices for it (`lib/links.ts`), and folders and files in Explorer (`lib/explorer.ts`).

## Where things go

| What | Where |
| --- | --- |
| A screen and its parts | `src/features/<area>/` (`shrink/`, `jobs/`, `settings/`, `setup/`, …) |
| Shared primitives (buttons, switches, dialogs…) | `src/components/ui/` |
| The window frame (title bar, nav rail, update card, the notes at its foot) | `src/components/shell/` |
| Talking to the engine and the shell | `src/lib/engine.tsx`, `src/lib/updates.ts` |
| Tokens and global styles | `src/styles/` |
| Routes | `src/app.tsx`; nav items, and the one a new page lights (`sectionOf`), in `src/components/shell/sections.ts` |

## Data

- Engine data comes only through `src/lib/engine.tsx`: add a typed hook per endpoint
  (`export const useTools = () => useEngineQuery<Tool[]>("/tools")`), with its type mirroring
  `engine/openapi.json`. Changes use `useEngineAction` and refresh the queries they affect.
- No `fetch` or `invoke` outside `src/lib/`.
- A picture the engine serves (a frame for a video's card) needs the token, which an `<img>`
  can't send: fetch it with the token and show it as an object URL, let go once it's no longer
  shown, as Kura and Mado do in their `lib/engine.tsx`.
- TanStack Query asks again on focus only when the page becomes visible, which never happens when
  the owner comes back from File Explorer beside Tatami. A screen that must follow the disk (the
  tree of folders under From) hands the window's own focus to TanStack's `focusManager`
  (`lib/focus.ts`, with Tauri's focus event, as Mado does).
- A drive can come, go or have another letter while Shrink is open. The plan, asked every few
  seconds, says what isn't there (`away`); when that changes, the tree and the choices are asked
  again (`useAfterDrives`), as their paths may have changed. So send the engine only what the
  owner changed (`useSaveChoices`), never all that a screen shows.
- Local state stays in components. Add a global store only when two distant screens truly share
  client-side state.

## Components

- Reuse what exists (`Button`, `Toggle`, `EmptyState`, and `EngineProblem` for a screen whose data
  didn't come) before adding anything.
- New primitives start from shadcn/ui (`pnpm dlx shadcn@latest add <name>`) and are restyled to
  the tokens. They live in `src/components/ui/` and open with a comment naming shadcn/ui and
  `LICENSE-shadcn.txt`.
- A new npm package needs a licence on the allowed list in
  `engine/tools/third_party_notices.py`; `pnpm build:installer` stops otherwise.
- Merge classes with `cn()`. New font sizes or radii also go in `fontSizes` and `radii` in
  `src/lib/utils.ts` (a test checks).
- Icons from `lucide-react`; decorative ones get `aria-hidden="true"`.
- Words only in characters every theme's fonts have: a character a font lacks comes out in
  another font. Draw a symbol they lack (an arrow between words, say) rather than typing it.
- No real films, series, titles or people in the UI, its tests or its examples: made-up names,
  and frames made by code.

## Pictures of a screen

To look at a screen as Tatami draws it, in all six looks, without running Tatami, shoot it from a
test (the README's pictures come the same way, from `src/test/readme-screens.test.tsx`):

- Draw it as the other tests do, in `AppShell` with made-up data, and call `dump("name")` from
  `src/test/shots.ts` once it has settled; `src/test/screens.tsx` has what the screens tests share
  (`draw`, `engine`, `shellAnswers`, `shot`). Call `measuredBoxes("name")` before drawing, for a
  stage that fits a frame to its space, or anything else that measures itself (a slider's thumb).
  An element marked `data-shot-top` as it's dumped is shot scrolled to the top of its column.
- Wrap it in `describe.runIf(SHOTS)`, so it runs only when asked: it can stay in the repo.
- A screen needs no theme or scheme of its own: the scripts wrap each one in all six
  (`<html data-theme="heri" style="color-scheme: light">`).
- From the repo's root:
  `node scripts/readme-pictures.mjs --screens app/src/features/<area>/<name>-screens.test.tsx --out <folder>`
  shoots each screen at 1440 × 960 in every theme, dark and light, into that folder
  (`<screen>-<theme>-<scheme>.png`; `--theme` and `--scheme` narrow it). It stops when a screen
  hasn't its theme's font for words, and warns of any words that came out in another font.
- `src/test/pages-screens.test.tsx` draws every page and state no other screens test does: add a
  page's new state there, or to its piece's own screens test, and `node scripts/cut-off.mjs` looks
  it over with the rest, in all six looks
  ([docs/development.md](../docs/development.md), "Finding what's cut off").

## Commands

```powershell
pnpm tauri dev      # run Tatami (UI with hot reload, shell, engine)
pnpm check          # Biome, TypeScript, Vitest
pnpm fix            # format and apply safe lint fixes
pnpm test:watch     # tests while you work
```

## Done means

`pnpm check` and `pnpm build` are green; the screen matches its board and works in the running app
with its loading, empty and error states, in all six combinations (each theme, dark and light);
its motion passes the checks in [design.md](../docs/design.md#motion), with Windows' animation
effects on and off; everything on it works from the keyboard, nothing cut off; tests cover what a
person sees and does. Guides: [react.md](../docs/stack/react.md),
[tailwind.md](../docs/stack/tailwind.md), [design.md](../docs/design.md),
[testing.md](../docs/stack/testing.md).
