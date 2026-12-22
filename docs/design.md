# Design

How Tatami looks and behaves. Tatami has **three themes**, Sumi the default, Igusa and Heri
beside it. The owner asked "Would it be possible to have all 3 as themes, with Sumi as the
default?", then answered "Yes" (2026-12-22). They're drawn on the
[Tatami Looks canvas](https://claude.ai/artifact/7fs9VCPKfinLowoh4nPenq): Shrink, Jobs, a video's
card and Settings, dark and light, with made-up names. The canvas is the source of truth to build
to; its snapshot, which opens locally, is [design/looks.html](design/looks.html). Build to those
boards, and never change the look unasked. Until the themes are built in the tokens, the app wears
Kura's Cinema tokens as a stand-in (the stack pages that say "Cinema" mean those tokens).

## The bar

Simple to use and beautiful, like Revolut or Linear: fewer, clearer elements and one strong
primary action per view. Smooth, clean motion that explains what changed ([Motion](#motion)).
Simple charts and honest progress. And no struggling with small things: every error, empty state
and recovery is designed.

## Rules every screen follows

1. **Honest numbers.** Sizes, space and times are measured on this PC, and say so while they're
   still a guess ("measured from short samples", "give or take 20 min"). Colour in the interface
   is one small accent.
2. **Status reads without colour.** Shape and label carry the meaning; colour only reinforces it.
   Done is solid (Sumi stamps it with a small square, like a name seal), working pulses, planned
   is dotted, and a problem is hatched, as in Kura and Mado.
3. **Motion explains, never decorates.** Its times, its one curve and its checks are under
   [Motion](#motion). With Windows' animation effects off, nothing moves.
4. **Charts stay simple.** Label the data, not an axis. One accent per chart, neutral for the
   rest. No 3D, no gradients, no dual axes. The size now and after, the room on each drive and
   the nights' timeline are charts.
5. **Progress says what, how far and how long.** Every long job shows its step (measuring,
   shrinking, checking, putting in place), a percentage and the time left, and can be paused. The
   bar counts work, not videos. The finish is a time on the clock ("Done Thursday about 04:10"),
   and when it moves, it says why. Nothing spins silently.
6. **Nothing changes unasked.** Tatami shrinks only what you ticked, to the place you chose: a new
   folder leaves the originals as they are; replacing keeps each original in quarantine for 7 days
   (or deletes it once its copy checks out, if you chose that), and Jobs puts it back while it's
   kept.
7. **Fits every window size.** Compact under 900 px, standard from 900, wide from 1440; the window
   is at least 720 × 560. Layouts reflow on their own. Only the page scrolls: the rail and the
   page's top (`page-top`, its title) stay where they are. A list that can run long inside a
   panel keeps to a height and scrolls in its place.
8. **Light and dark, in every theme.** Tatami is light or dark as Windows is, unless the owner
   picks one in Settings › General. Body text keeps 4.5:1 contrast in all six combinations, and
   status keeps its shapes. A frame from a video is shown as it is, never tinted by the theme.
9. **Keyboard first, mouse friendly.** Everything can be reached and done from the keyboard. The
   focus ring is always visible and never cut off, and click targets are at least 40 px.

## The three themes

Each theme is whole, as drawn: its colours, type, corner shapes and one signature touch, in dark
and light. The screens, and where everything sits on them, are the same in all three. So is the
family's shape: the rail on the left, panels, pill buttons, words in a sans and numbers in a mono.

The colours below are the canvas's, in its order: the ground, a panel, a line (Heri's band), the
text, quiet text and the accent. The other values are on the canvas.

| Theme | Dark | Light | Type | Shapes | Its touch |
| --- | --- | --- | --- | --- | --- |
| **Sumi** 墨, ink and the seal (the default) | #121110, #1a1816, #2c2925, #f4f1ec, #a8a198, vermilion #ff6b4a | #f5f5f2 (shoji white), #ffffff, #dedcd6, #171615, #4d4a45, vermilion #cc3d1d | Hanken Grotesk for words, Fragment Mono for numbers | Quiet: panels 14 px | What's done is stamped with a small solid square, like a name seal |
| **Igusa** 藺草, the rush | #0d110e, #131915, #222b25, #edf2e8, #9fa99c, rush green #a9cc78 | #ecefe4, #fafbf6, #d4dac8, #172010, #4a5543, green #4d7a20 | DM Sans and DM Mono | Soft and round: panels 18 px, pills, a ribbed rail | Progress fills as woven rush: a strand for each video, a row for each night |
| **Heri** 縁, the border | #0e0e12, #15151b, the band #3d3170, #f1f0f6, #a3a0b4, wisteria #b9a3ff | #f2f1f6, #ffffff, the band #cfc4f4, #15131e, #4b475d, wisteria #5a3ec8 | Red Hat Display, Text and Mono | Crisp: panels 10 px | A thin band along the top of every panel and down the rail |

How they work:

- **Chosen in Settings › General** (Sumi, Igusa, Heri), beside light or dark. The shell keeps both,
  so the window opens in them from its first frame, as Maku's colour schemes do.
- **The signature touches live in shared parts**: the progress bar (Igusa's rush), the panel
  (Heri's band) and the done mark (Sumi's seal). A screen gets its theme's touch by using the part,
  never by drawing the touch itself.
- **Nothing asks which theme is on.** A class built from a token is right in all three, so a
  screen never names a theme's value. The one exception is the theme picker's swatches, which
  show each theme's own colours.
- **Words fit every theme's fonts.** A character a font lacks comes out in another font (Mado's
  font has no arrows, so Mado draws its "→"). When a screen types a symbol, check that all three
  themes' fonts have it; draw what they don't.
- **Sumi outside the window.** Tatami's icon, the downloads page and the README's pictures wear
  Sumi.
- **A new value** needs the owner's word, with its value in all three themes, dark and light.
- **Every screen is checked in all six combinations**: three themes, dark and light.

## Motion

The owner, 2026-12-22: "Remember nice clean smooth motions is important as well". Motion explains
what happened and never makes you wait.

- **Times**: 120 ms for hover and press, 200 ms for toggles, 320 ms for panels and cards, 600 to
  900 ms for charts and bars.
- **One curve** throughout: `cubic-bezier(.2,.8,.2,1)`, a quick start and a soft landing.
- **Only transform and opacity animate**, so nothing stutters.
- **Progress glides** to each new figure ffmpeg reports, never ahead of it.
- **A changed theme fades in as one.**
- **No motion at all** when Windows' animation effects are off.

In code:

- Times are only the four above (`duration-120`, `duration-200`, `duration-320`, and 600 to 900
  for a chart or bar), and the curve and the entrances come only from the tokens (`ease-cinema`
  while Cinema stands in, `animate-fade-up`). A screen never types a time in ms or a curve.
- Colour, size, shadows and filters never animate: they change at once, or a layer fades in over
  or under (`opacity`). A hover's tint is a layer fading in, and a switch turns on by fading in
  the accent under its thumb; never `transition-colors`. A bar fills by sliding its fill
  (`transform`) inside its track, which clips it, so its round ends keep their shape; `scaleX`
  would squash them.
- A bar or chart takes each figure as it comes and glides to it. It never runs on by itself
  between figures, and with motion off it jumps.
- The one thing that repeats is something working: a status pulsing, a loading shape breathing,
  both on opacity.
- `global.css` stops every CSS animation and transition when Windows' animation effects are off
  (`prefers-reduced-motion: reduce`). Motion run from code (a smooth scroll, a number counting up,
  a cross-fade) asks the same before it moves, as `features/setup/parts.tsx` does for its scroll.
- Motion never holds anything up. A click acts at once and its motion follows; nothing waits for
  an animation to end.

How each is checked:

| Rule | Checked by |
| --- | --- |
| The times and the curve | The first two searches below find nothing, and each `animate-` in `tokens.css` uses one of the times and the curve |
| Only transform and opacity | The third search finds nothing but `global.css`'s own (the rule for animation effects off, and utilities that move only `transform` or `opacity`), and every `@keyframes` in `app/src/styles/` sets only `transform` and `opacity`. In the running app, the window's DevTools (right-click › Inspect, in `pnpm tauri dev`) show nothing in Rendering › Paint flashing while something moves |
| Progress glides, never ahead | A UI test hands the bar figures one after another, and it shows each as it comes (`aria-valuenow`), never more. The engine's tests check that progress comes from the frames ffmpeg's `-progress` reports, never from a clock |
| A theme fades in as one | In the running app, in Settings › General, change each theme to each, dark and light: the whole window fades once, and no part changes after the rest |
| It never makes you wait | Clicking through a screen quickly, mid-motion too: everything answers at once |
| Nothing with animation effects off | Turn off Windows' Settings › Accessibility › Visual effects › Animation effects (or, in DevTools, Rendering › Emulate CSS media feature `prefers-reduced-motion: reduce`): every screen is still, and a bar jumps to its figure. A test of motion run from code stubs `window.matchMedia` both ways (jsdom has none) |

```powershell
git grep -nE '[0-9]m?s\b|cubic-bezier|ease-(in|out|linear)\b' -- app/src ':!app/src/styles/tokens.css'
git grep -noE 'duration-[0-9]+|delay-[0-9]+' -- app/src | Select-String -NotMatch 'duration-(120|200|320|[6-8][0-9]{2}|900)$'
git grep -nE 'transition-(all|colors|shadow|\[)|transition:' -- app/src
```

## Tokens in code

The tokens live in [app/src/styles/tokens.css](../app/src/styles/tokens.css); Tailwind turns them
into classes ([stack/tailwind.md](stack/tailwind.md)), and Tailwind's own palette is switched off
so nothing off-system creeps in. A colour that differs in light mode is written
`light-dark(light, dark)`, so one class serves both. For now they're Kura's Cinema values, as
Kura's [design page](https://github.com/frankgrobbelaar/kura/blob/main/docs/design.md) lists them;
the three themes replace them, value for value from the canvas.

Rules of thumb:

- One `bg-accent` button per view; everything else is secondary or ghost.
- Text on the accent is always `text-on-accent`; accent-coloured text is `text-accent-fg`, tuned
  for text in each theme, never `text-accent`.
- No `white/…` or `black/…` on the interface: they don't turn with light mode. White and black are
  for what sits on a video's frame (a label on it), and a part that must stay dark carries
  `scheme-dark`.
- If a value you need isn't a token, it isn't Tatami's yet: ask before adding one (see
  [How they work](#the-three-themes)).

## Components

Built so far, in `app/src/components/`:

| Component | Use it for |
| --- | --- |
| `ui/button.tsx` | Every button. Variants `primary`, `secondary`, `ghost`, `danger`; sizes `md` (44 px) and `sm` (36 px); `asChild` to style a link |
| `ui/dialog.tsx` | A card over the page, below the title bar, the page dimming behind it; `DialogHeader` and `DialogFooter` |
| `ui/menu.tsx` | A row's "More" menu (⋮): what it can do, listed beside it |
| `ui/segmented.tsx` | One choice from a few, side by side (Same as Windows, Light or Dark) |
| `ui/switch.tsx`, `toggle.tsx` | On or off: the switch, and a row with its name and what it does |
| `ui/input.tsx` | A text field |
| `panel.tsx` | A panel with its heading |
| `empty-state.tsx` | A place with nothing in it yet, with its one next step |
| `skeleton.tsx` | Shapes standing in for what's loading, the size and place of what comes |
| `engine-problem.tsx`, `screen-error.tsx` | A screen whose data didn't come, and one that failed to draw: what happened and a way on |
| `shell/` | The title bar, nav rail, update card and the notes at the window's foot (offline, what the engine tells of) around every screen |
| `tatami-logo.tsx` | The mark: a four-and-a-half-mat room seen from above, its half mat stamped in the theme's accent like a seal |

New primitives start from shadcn/ui (accessible, built on Radix) and are restyled to the tokens;
see [stack/tailwind.md](stack/tailwind.md).

## Patterns

- **Page header**: `type-title`, a one-line summary under it in `text-fg-muted`, the page's primary
  action on the right.
- **A long job**: its steps (done solid, now pulsing, the rest dotted), a bar with the percentage,
  "7 min left", and Pause, always there. A job's finish is a time on the clock, with how sure it is
  ("give or take 20 min"), and what was said beside what happened ("said 8 h 00, took 7 h 52").
- **Before it starts**: Shrink shows what will happen (the size now and after, the time on this
  PC, the room on each drive) with one primary action, Start tonight or Start now. A choice that
  doesn't fit says so before it starts, and offers what fits.
- **More about one thing** (a video in a job): a card over the page, closed by Escape, its cross or
  a click beside it (see [app/AGENTS.md](../app/AGENTS.md)).
- **The small things**: a drive unplugged, not enough space, a video open in another program, a
  crash, a failed job, a name already taken, offline, a video left alone. Each message names the
  problem, says what Tatami already did, and offers the next step.

## Words

- Plain words, short sentences, second person: "Your videos stay on this PC".
- Say what happens: "Tatami closes, updates and opens again", not "Applying update".
- Numbers carry their units and stay human: "7 min left", "about 40 MB", "Done Thursday about
  04:10".
- No exclamation marks, no blame, no jargon (say "smaller", not "re-encoded at a lower bitrate").
- A video Tatami doesn't shrink is "left alone", always with why ("Already small: it's HEVC").
- No product is named: "media server apps", never one by name.
