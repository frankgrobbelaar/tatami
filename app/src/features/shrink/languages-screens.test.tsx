/**
 * Only these languages' screens, drawn with Tatami's own components and the boards' made-up data,
 * written out for scripts/readme-pictures.mjs to shoot in each of the six looks and for
 * scripts/cut-off.mjs to look over (docs/development.md): Shrink's Sound and subtitles menu with
 * English and Japanese ticked; Settings › Shrinking naming sound tracks that have no language,
 * Whisper on its way; and a finished video's card saying what its copy left out. Their pictures
 * are in docs/design/languages/. Skipped unless TATAMI_SHOTS names a folder. Every name is made up.
 */
import { screen, within } from "@testing-library/react";
import { afterEach, describe, it, vi } from "vitest";
import { JobsPage } from "@/features/jobs/jobs-page";
import { SettingsPage } from "@/features/settings/settings-page";
import { ShrinkPage } from "@/features/shrink/shrink-page";
import type { Tool } from "@/lib/engine";
import { SETTINGS } from "@/test/engine";
import { draw, engine, FFMPEG, framesShown, press, shellAnswers, shot } from "@/test/screens";
import { SHOTS } from "@/test/shots";
import { CARD, CHOICES, JOBS_NOW, SHRINK_NOW } from "@/test/shrinking";

const shell = vi.hoisted(() => ({ invoke: vi.fn() }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: shell.invoke }));
vi.mock("@tauri-apps/api/event", () => ({ listen: async () => () => {} }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({
    minimize() {},
    toggleMaximize() {},
    close() {},
    setProgressBar: async () => {},
  }),
}));

/** Where the menu opens under its pill in a window of 1440 × 960, as Edge lays Shrink out: jsdom
 * lays nothing out, so Radix can't place it. */
const UNDER_THE_PILL = "translate(470px, 532px)";

const WHISPER: Tool = {
  id: "whisper-small",
  name: "Whisper small",
  version: "fp16 36050c4",
  purpose: "Names the language of sound tracks that don't say theirs.",
  licence: "MIT",
  size: 486_233_536,
  when: "asked",
  state: "downloading",
  done: 204_218_085,
  problem: null,
};

describe.runIf(SHOTS)("Only these languages", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    shell.invoke.mockReset();
  });

  it("languages-menu", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: SHRINK_NOW });
    shellAnswers();
    engine({ "/choices": { ...CHOICES, languages: ["eng", "jpn"] } });
    await shot(
      "languages-menu",
      /Saves about/,
      () => draw("/", "/", <ShrinkPage />),
      async () => {
        press(await screen.findByRole("button", { name: /^Sound and subtitles/ }));
        await screen.findByRole("menuitemcheckbox", { name: /^Japanese/ });
        const placed = document.querySelector<HTMLElement>("[data-radix-popper-content-wrapper]");
        if (placed) placed.style.transform = UNDER_THE_PILL;
      },
    );
  });

  it("languages-settings", async () => {
    shellAnswers();
    engine({
      "/settings": { ...SETTINGS, nameLanguages: true },
      "/tools": [FFMPEG, WHISPER],
    });
    await shot("languages-settings", /Whisper small, 486 MB/, () =>
      draw("/settings/:section", "/settings/shrinking", <SettingsPage />),
    );
  });

  it("languages-card", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    framesShown();
    shellAnswers();
    engine({
      "/jobs/6/files/41": {
        ...CARD,
        tracks: { sound: 2, subtitles: 1, chapters: true, attachments: 0 },
        leftOut: { sound: 2, subtitles: 3, languages: ["Spanish", "French"], everySound: false },
      },
    });
    await shot(
      "languages-card",
      "Saved so far",
      () => draw("/jobs", "/jobs", <JobsPage />),
      async () => {
        within(await screen.findByRole("region", { name: "Done" }))
          .getAllByRole("button")[0]
          ?.click();
        (await screen.findByRole("button", { name: /^Concert 2015\.mkv/ })).click();
        await screen.findByText(/left out: Spanish, French/);
        await screen.findByRole("img", { name: "The after frame" });
      },
    );
  });
});
