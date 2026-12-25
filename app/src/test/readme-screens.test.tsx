/**
 * The README's screens, drawn with Tatami's own components and the made-up data the boards use, and
 * written out for scripts/readme-pictures.mjs to shoot (docs/development.md, "Taking the README's
 * pictures again"): Shrink, Jobs, a finished video's card and Settings. Skipped unless TATAMI_SHOTS
 * names a folder, so CI and `pnpm check` never run it.
 *
 * One story runs through them, as the boards tell it: D:\Videos and F:\Phone on Shrink, and the job
 * shrinking them two nights in, its badge on the rail of every screen. The card's before and after
 * are a stage drawn by code, and every name is made up.
 */
import { screen, within } from "@testing-library/react";
import { afterEach, describe, it, vi } from "vitest";
import { JobsPage } from "@/features/jobs/jobs-page";
import { SettingsPage } from "@/features/settings/settings-page";
import { ShrinkPage } from "@/features/shrink/shrink-page";
import type { Jobs } from "@/lib/engine";
import { draw, engine, framesShown, shellAnswers, shot } from "./screens";
import { SHOTS } from "./shots";
import { JOBS, JOBS_NOW, NOW, SHRINK_NOW } from "./shrinking";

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

/** The job as the README tells of it, with how last night's time came out ("said 8 h 00, took
 * 7 h 52"); its finish hasn't moved, so there's no word on why. Two jobs wait and two are done,
 * so what's done shows under what's next in the window. */
const README_JOBS: Jobs = {
  ...JOBS,
  now: { ...NOW, why: null },
  next: JOBS.next.slice(0, 2),
  done: JOBS.done.slice(0, 2),
};

describe.runIf(SHOTS)("The README's screens", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    shell.invoke.mockReset();
  });

  it("shrink", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: SHRINK_NOW });
    shellAnswers();
    engine({ "/jobs": README_JOBS });
    await shot(
      "shrink",
      /Saves about/,
      () => draw("/", "/", <ShrinkPage />),
      async () => {
        (await screen.findByRole("button", { name: "Open Concerts" })).click();
        await screen.findByText("Concert 2018.mkv");
      },
    );
  });

  it("jobs", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    shellAnswers();
    engine({ "/jobs": README_JOBS });
    await shot("jobs", "Saved so far", () => draw("/jobs", "/jobs", <JobsPage />));
  });

  it("card", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    framesShown();
    shellAnswers();
    engine({ "/jobs": README_JOBS });
    await shot(
      "card",
      "Saved so far",
      () => draw("/jobs", "/jobs", <JobsPage />),
      async () => {
        within(await screen.findByRole("region", { name: "Done" }))
          .getAllByRole("button")[0]
          ?.click();
        (await screen.findByRole("button", { name: /^Concert 2015\.mkv/ })).click();
        await screen.findByRole("img", { name: "The after frame" });
      },
    );
  });

  it("settings", async () => {
    shellAnswers();
    engine({ "/jobs": README_JOBS });
    await shot("settings", "Settings", () =>
      draw("/settings/:section", "/settings/general", <SettingsPage />),
    );
  });
});
