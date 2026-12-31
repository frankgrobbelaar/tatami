/**
 * The job now's controls, drawn with Tatami's own components and the boards' made-up data, written
 * out for scripts/readme-pictures.mjs to shoot in each of the six looks and for scripts/cut-off.mjs
 * to look over (docs/development.md): its menu open on End after this video; the job ending after
 * the video it's on; Done once it has ended so; and a job waiting for its night, with Start now.
 * Their pictures are in docs/design/controls/. Skipped unless TATAMI_SHOTS names a folder. Every
 * name is made up.
 */
import { screen } from "@testing-library/react";
import { afterEach, describe, it, vi } from "vitest";
import { JobsPage } from "@/features/jobs/jobs-page";
import { draw, engine, press, shellAnswers, shot } from "@/test/screens";
import { SHOTS } from "@/test/shots";
import {
  ENDING,
  JOBS,
  JOBS_NOW,
  NOTHING_RUNNING,
  SHRINK_NOW,
  TRIPS_JOB,
  WAITING,
} from "@/test/shrinking";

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

/** Where the menu opens, under the job's More button and ending where it ends, as Edge lays Jobs
 * out in a window of any width: jsdom lays nothing out, so Radix can't place it. */
const UNDER_MORE = { transform: "none", left: "auto", right: "55px", top: "183px" };

describe.runIf(SHOTS)("The job now's controls", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    shell.invoke.mockReset();
  });

  it("controls-menu", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    shellAnswers();
    engine();
    await shot(
      "controls-menu",
      "Saved so far",
      () => draw("/jobs", "/jobs", <JobsPage />),
      async () => {
        press(await screen.findByRole("button", { name: "More for this job" }));
        await screen.findByRole("menuitem", { name: "End after this video" });
        const placed = document.querySelector<HTMLElement>("[data-radix-popper-content-wrapper]");
        if (placed) Object.assign(placed.style, UNDER_MORE);
      },
    );
  });

  it("controls-ending", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    shellAnswers();
    engine({ "/jobs": { ...JOBS, now: ENDING } });
    await shot("controls-ending", /Ending after/, () => draw("/jobs", "/jobs", <JobsPage />));
  });

  it("controls-ended", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    shellAnswers();
    const done = [{ day: "2026-12-21", jobs: [TRIPS_JOB] }, ...JOBS.done];
    engine({ "/jobs": { ...NOTHING_RUNNING, done } });
    await shot("controls-ended", /ended early/, () => draw("/jobs", "/jobs", <JobsPage />));
  });

  it("controls-start-now", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: new Date(SHRINK_NOW.getTime() + 10 * 60_000) });
    shellAnswers();
    engine({ "/jobs": { ...JOBS, now: WAITING } });
    await shot("controls-start-now", /Waiting for the night/, () =>
      draw("/jobs", "/jobs", <JobsPage />),
    );
  });
});
