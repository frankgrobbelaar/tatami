# Design

How Tatami looks and behaves. Tatami has **three themes**, Sumi the default, Igusa and Heri
beside it. The owner asked "Would it be possible to have all 3 as themes, with Sumi as the
default?", then answered "Yes" (2026-12-22). They're drawn on the
[Tatami Looks canvas](https://claude.ai/artifact/7fs9VCPKfinLowoh4nPenq): Shrink, Jobs, a video's
card and Settings, dark and light, with made-up names. The canvas is the source of truth to build
to; its snapshot, which opens locally, is [design/looks.html](design/looks.html). Build to those
boards, and never change the look unasked. The themes live in the tokens
([Tokens in code](#tokens-in-code)) and the shared parts ([Components](#components)).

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
  for a chart or bar), and the curve and the entrances come only from the tokens (`ease-tatami`,
  `animate-fade-up`). A screen never types a time in ms or a curve. A transition without a
  duration takes 200 ms on the curve (the tokens' default).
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
git grep --untracked -nE '[0-9]m?s\b|cubic-bezier|ease-(in|out|linear)\b' -- app/src ':!app/src/styles/tokens.css'
git grep --untracked -noE 'duration-[0-9]+|delay-[0-9]+' -- app/src | Select-String -NotMatch 'duration-(120|200|320|[6-8][0-9]{2}|900)$'
git grep --untracked -nE 'transition-(all|colors|shadow|\[)|transition:' -- app/src
```

(`--untracked` searches new files too, before they're committed.)

## Tokens in code

The tokens live in [app/src/styles/tokens.css](../app/src/styles/tokens.css); Tailwind turns them
into classes ([stack/tailwind.md](stack/tailwind.md)), and Tailwind's own palette and scales are
switched off so nothing off-system creeps in. They're named for what they're for, after the
canvas, and every one holds all three themes: each reads its theme's value (`--theme-ground`,
`--theme-accent`…), set by the theme the page wears, `data-theme="sumi"`, `"igusa"` or `"heri"`
on `<html>` (Sumi when it wears none). A colour is written `light-dark(light, dark)`, so one class
serves both. The values are the canvas's, value for value.

| What | Classes (from the tokens) |
| --- | --- |
| Surfaces | `ground` (the page), `chrome` and `chrome-edge` (the title bar and the rail), `panel` and `panel-edge`, `raised` (inside a panel: a chosen card, a chip, a round button), `rule` (a line between rows), `field` and `field-edge` (a field, a secondary button, the chosen one of a few), `well` (under a choice of a few, a switch that's off) |
| Text | `fg`, `soft` (labels, choices not chosen), `muted` (what's secondary), `faint` (footnotes, scales) |
| The accent | `accent`, `on-accent` (words and icons on it), `accent-fg` (words in it), `accent-soft` (its wash: where you are) |
| Bars and status | `track`, `used` (a drive's room used), `wait` (planned, left alone, off), `scrim` (over the page, behind a card) |
| On a video's frame | `frame-tag`, `on-frame`, `on-frame-soft`, `frame-ink`: the same in every theme, as a frame is shown as it is |
| Type | `font-sans` (words), `font-display` (headings: Heri's Red Hat Display, the others' own sans), `font-mono` (numbers, sizes, paths, times); sizes by their pixels, `text-9.5` to `text-34`; heading roles `type-hero`, `type-title`, `type-heading` and `type-eyebrow` (`global.css`) |
| Shape | `rounded-panel`, `rounded-card` and `rounded-field`, each theme's own; `rounded-2` (a status mark), `rounded-4`, `rounded-5` (a tick box); buttons and tags are pills, `rounded-full` |
| Depth | `shadow-panel` (Heri's band along a panel's top), `shadow-rail` (Heri's band down the rail), `shadow-card` (a card over the page), `shadow-chosen` (the chosen one of a few), `shadow-handle` (a handle on a frame) |
| Textures | `bar-track`, `bar-fill`, `hatched` and `rail-ground` (`global.css`): a bar's track and fill (Igusa's woven rush), the accent hatched (a problem, a job's need on a drive), the rail's ground (Igusa's ribs) |
| Motion | `ease-tatami`; `duration-120`, `-200`, `-320` and 600 to 900; `animate-fade-up`, `-pop`, `-card-in`, `-fade-in`, `-grow-x` and `-pulse` |

Rules of thumb:

- One `bg-accent` button per view; everything else is secondary or ghost.
- Text on the accent is always `text-on-accent`; accent-coloured text is `text-accent-fg`, tuned
  for text in each theme, never `text-accent`.
- No theme's accent means danger (Igusa's is green), and there's no danger colour: a problem is
  said with `Problem`, its hatched mark beside words in the text's own colour.
- No `white/…` or `black/…` on the interface: they don't turn with light mode. White and black are
  for what sits on a video's frame (a label on it), and a part that must stay dark carries
  `scheme-dark`.
- If a value you need isn't a token, it isn't Tatami's yet: ask before adding one (see
  [How they work](#the-three-themes)).

## Components

Built so far, in `app/src/components/`:

| Component | Use it for |
| --- | --- |
| `ui/button.tsx` | Every button, a pill. Variants `primary` (the accent), `secondary` (a field), `ghost` (words alone); sizes `md` (44 px) and `sm` (34 px); `asChild` to style a link |
| `ui/dialog.tsx` | A card over the page, below the title bar, the page dimming behind it under the scrim; `DialogHeader` (its name, a line under it, its round cross), `DialogBody`, `DialogFooter` (below a rule) |
| `ui/menu.tsx` | A row's "More" menu (⋮): what it can do, listed beside it in a card. `Menu` opens the same card from any button (Add's Folders… and Videos…); `MenuChoices` and `MenuChoice` make it one choice from a few, each with what it does under its name and a tick by the one chosen (Shrink's Quality, Format, and Sound and subtitles; `stays` keeps the menu open for what shows under it); `MenuHeading` and `MenuTick` tick some of a list, the menu staying open, each with a note at its end (Only these languages' languages, each with how many videos have it) |
| `ui/segmented.tsx` | One choice from a few, side by side in a well, the chosen one raised (Same as Windows, Light or Dark). A choice this PC can't have is `disabled`, and the row's note, its `describedBy`, says why |
| `ui/native-select.tsx` | One choice from a list, a pill in the field colour with its chevron ("10%", "Looks the same"): Windows' own select, so its keyboard and list are the usual ones. `className` is the pill's (its type); the rest, options too, the select's |
| `ui/switch.tsx`, `toggle.tsx` | On or off: the switch (40 × 22), and a row with its name, what it does and its switch at the end (`disabled` till what it shows has come) |
| `ui/input.tsx` | A text field |
| `panel.tsx` | **Every panel**: `Panel`, a `<section>` (its props) in the theme's panel colour, edge, corners and shadow, which in Heri is the band along its top. Settings' and Setup's panels are built on it |
| `progress-bar.tsx` | **Every bar of progress**: `ProgressBar` with `value` (0 to 100), `label` (what's getting on, for screen readers), `className` (6 px tall; a job's is `h-2.5`, 10 px) and `working` (a sliver at the fill's leading edge breathes while the work goes on there). Its fill slides inside its track and glides to each figure, never ahead, and tells screen readers the figure in whole percents, rounded down; in Igusa it's woven rush. Setup's download bar, the running job's and its video's are each one |
| `room-bar.tsx` | **A drive's room**: `RoomBar` with the drive's `size`, `free`, what a job gives back (`comesBack`, the fill at half strength) and `needs` (hatched past what's used), an empty track for a drive that isn't connected; `RoomLegend` names the two. Its parts glide on transform alone. Shrink's Room on each drive |
| `nights.tsx` | **A tonight job's nights**: `Nights` with the job's `nights` and the night's hours. One row a night, each video a block as long as it takes (done solid, the one now with its own fill, the rest dotted), the hours along the top, a line where it is now and the accent's line where it ends |
| `compare.tsx` | **Before and after**: `Compare` with the two pictures, their names (`beforeLabel`, `afterLabel`) and a `caption`. A line between them, dragged with the pointer, or moved from the keyboard on its handle (a slider: arrows by 5, Shift by 10, Page Up and Down by 20, Home and End) |
| `tick-box.tsx` | A tick's look: `TickBox` with `tick` (`all`, `some` or `none`). What it ticks is the row around it, a button with `role="checkbox"` and `aria-checked` (`mixed` for some) |
| `tag.tsx` | A few words on a row in a dashed pill: a video already small, a drive not connected, a folder not found. A reason to read ("It's an MP4 inside, though it's named .mkv: rename it…") isn't a tag: it has a line of its own under the name, in the muted colour, in Shrink's tree and a job's videos alike |
| `arrow.tsx` | The arrow between two things ("2.4 TB → 0.9 TB", "D:\\Videos → replace the originals"), drawn as an icon as the themes' fonts have none, read as "to" |
| `status-mark.tsx` | **A status by its shape**: `StatusMark` with `status` (`done`, the stamped square, Sumi's seal; `working`, pulsing; `planned`, dotted; `problem`, hatched) and `className`. Hidden from screen readers: the words beside it say what it is |
| `theme-picker.tsx` | The three themes as cards with their swatches, `value` and `onChange` (Settings › General). The one part that shows a theme other than the one worn |
| `this-pc.tsx` | **This PC**, for Setup's last step and Settings › This PC alike: `PcRows`, a row for each way this PC can shrink a video (works, works slowly, not on this card, didn't start with what it said, not tested yet), with an hour of 1080p's time here and what it's measured on, then the makers looked for; `PcTesting`, a test under way on the shared bar; `cardWork`, whether a card here makes HEVC 10-bit and AV1, for the rows that follow it (Settings › Shrinking) |
| `empty-state.tsx` | A place with nothing in it yet, with its one next step, in a dashed edge; `MatsIllustration`, the mats of a room around the half mat in the accent |
| `skeleton.tsx` | Shapes standing in for what's loading, the size and place of what comes |
| `problem.tsx` | **Every problem said**: `Problem`, a paragraph (its props: `role="alert"` where it appears after something was asked) after a problem's hatched mark, beside its first line, its words in the text's own colour |
| `engine-problem.tsx`, `screen-error.tsx` | A screen whose data didn't come, and one that failed to draw: a panel with the problem, what happened and a way on |
| `shell/` | The title bar and the rail in the theme's chrome (the rail ribbed in Igusa, Heri's band down it, Shrink and Jobs, Settings at its foot, the running job's percentage on Jobs' tile), the update card and the notes at the window's foot (offline, what the engine tells of) around every screen; and the running job outside the window, its bar on the taskbar button (paused when it is) and its words in the tray's tooltip (`progress-outside.tsx`) |
| `tatami-logo.tsx` | The mark: a four-and-a-half-mat room seen from above, its half mat stamped in the theme's accent like a seal |

New primitives start from shadcn/ui (accessible, built on Radix) and are restyled to the tokens;
see [stack/tailwind.md](stack/tailwind.md).

## Patterns

- **Page header**: `type-title`, a one-line summary under it in `text-muted`, the page's primary
  action on the right.
- **A long job**: its steps (done solid, now pulsing, the rest dotted), a bar with the percentage,
  "7 min left", and Pause, always there. A job's finish is a time on the clock, with how sure it is
  ("give or take 20 min"), and what was said beside what happened ("said 8 h 00, took 7 h 52").
  Pause is its one button: what's asked for seldom (End after this video, Cancel…) is in its menu
  ([design/controls.html](design/controls.html)).
- **An ask that waits its turn** says that it's heard, and how to take it back, where it was made:
  "Ending after Concert 2018.mkv" with Keep going, what Run now did with Swap back, "Waiting for
  the night (23:00)" with Start now.
- **Before it starts**: Shrink shows what will happen (the size now and after, the time on this
  PC, the room on each drive) with one primary action, Start tonight or Start now. A choice that
  doesn't fit says so before it starts, and offers what fits; so does a drive that isn't connected
  ([design/shrink-says.html](design/shrink-says.html)).
- **A tree to tick** (Shrink's From): a row a folder or video, the whole row its tick (all, some or
  none), a folder's chevron opening it as it's asked for (`GET /tree`), a root's ⋮ to take it off.
  Its counts sit at the row's end: a folder's videos and size when it's ticked whole or not at
  all, "249 of 272" and the ticked size when part. A video left alone is faint, can't be ticked,
  and says why: a few words in a tag, a sentence on a line of its own under the name. The list
  scrolls in its place, and All, None and Worth it head it.
- **The nights** (a tonight job, `nights.tsx`): the plan as the work it is, a block a video, so
  the owner sees where the job is, what's left and when it ends, and a block grows or a night
  fills as the times measured come in.
- **More about one thing** (a job's videos, a video in a job): a card over the page, closed by
  Escape, its cross or a click beside it (see [app/AGENTS.md](../app/AGENTS.md)). A finished
  video's card shows the same moment before and after (`compare.tsx`), what it scored, the sizes
  and the checks, with Put back the original, which asks first.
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
