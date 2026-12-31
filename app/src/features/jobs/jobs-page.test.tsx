import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { type ReactNode, useState } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, type Mock, vi } from "vitest";
import {
  EngineProvider,
  type EngineStatus,
  type JobDetail,
  type JobNow,
  type Jobs,
  jobPoll,
  jobsPoll,
} from "@/lib/engine";
import { fakeEngine, READY, SETTINGS } from "@/test/engine";
import {
  at,
  CARD,
  CONCERTS_JOB,
  ENDING,
  FAMILY_JOB,
  JOBS,
  JOBS_NOW,
  NOTHING_RUNNING,
  NOW,
  PAUSED,
  RECORDINGS_VIDEOS,
  SHRINK_NOW,
  TAPES,
  TRIPS_JOB,
  WAITING,
} from "@/test/shrinking";
import { leftOutWords } from "./file-card";
import { JobsPage } from "./jobs-page";
import { NowPanel } from "./now-panel";

const shell = vi.hoisted(() => ({ invoke: vi.fn() }));

vi.mock("@tauri-apps/api/core", () => ({ invoke: shell.invoke }));
vi.mock("@tauri-apps/api/event", () => ({ listen: async () => () => {} }));

/** The engine's answers for Jobs, as the boards draw it, with `change`'s over them. */
function engine(change: Record<string, unknown> = {}) {
  return fakeEngine({
    "/settings": { ...SETTINGS, nightStart: "23:00", nightEnd: "07:00" },
    "/jobs": JOBS,
    "/jobs/6": RECORDINGS_VIDEOS,
    "/jobs/6/files/41": CARD,
    "/jobs/6/files/41/frame": () => new Response(new Blob(["a frame"], { type: "image/jpeg" })),
    "POST /jobs/7/pause": null,
    "POST /jobs/7/resume": null,
    "POST /jobs/7/cancel": null,
    "POST /jobs/6/again": { id: 9 },
    "POST /jobs/6/files/41/put-back": null,
    ...change,
  });
}

/** The engine's answers for Jobs with a line that moves as asked: what it lists next follows. */
function movingEngine() {
  let line = JOBS.next;
  const move = (id: number) => (init?: RequestInit) => {
    const { to } = JSON.parse(String(init?.body)) as { to: number };
    const job = line.find((each) => each.id === id);
    const rest = line.filter((each) => each.id !== id);
    if (job) rest.splice(to, 0, job);
    line = rest;
    return job ?? null;
  };
  return engine({
    "/jobs": () => ({ ...JOBS, next: line }),
    "POST /jobs/8/move": move(8),
    "POST /jobs/11/move": move(11),
  });
}

/** How many times `method path` was sent. */
function sent(fetch: Mock<typeof globalThis.fetch>, method: string, path: string): number {
  return fetch.mock.calls.filter(
    ([input, init]) =>
      (init?.method ?? "GET") === method && new URL(String(input)).pathname === path,
  ).length;
}

/** The bodies sent with `method path`, read as JSON. */
function sentBodies(fetch: Mock<typeof globalThis.fetch>, method: string, path: string): unknown[] {
  return fetch.mock.calls
    .filter(
      ([input, init]) =>
        (init?.method ?? "GET") === method && new URL(String(input)).pathname === path,
    )
    .map(([, init]) => JSON.parse(String(init?.body ?? "null")));
}

function Providers({ children }: { children: ReactNode }) {
  const [queries] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: false } } }),
  );
  return (
    <QueryClientProvider client={queries}>
      <EngineProvider>{children}</EngineProvider>
    </QueryClientProvider>
  );
}

function renderJobs(status: EngineStatus = READY) {
  shell.invoke.mockImplementation(async (command: string) =>
    command === "engine_status" ? status : undefined,
  );
  render(
    <Providers>
      <MemoryRouter initialEntries={["/jobs"]}>
        <Routes>
          <Route path="/jobs" element={<JobsPage />} />
          <Route index element={<p>Shrink</p>} />
        </Routes>
      </MemoryRouter>
    </Providers>,
  );
}

/** Opens a menu as a pointer does (Radix opens on the press, not the click). */
function press(button: HTMLElement) {
  fireEvent.pointerDown(button, { button: 0, ctrlKey: false });
}

describe("JobsPage", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    URL.createObjectURL = vi.fn(() => "blob:a-frame");
    URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    shell.invoke.mockReset();
  });

  it("shows its layout while the engine answers", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>(() => {})),
    );
    renderJobs();

    expect(await screen.findByRole("status", { name: "Loading Jobs" })).toBeInTheDocument();
  });

  it("says when the engine isn't running, instead of the page", async () => {
    fakeEngine({});
    renderJobs({ state: "failed", message: "It stopped unexpectedly.", details: "" });

    expect(await screen.findByRole("alert")).toHaveTextContent("Tatami's engine isn't running.");
  });

  it("says what's running: when it'll be done, how sure, how far by work, and the video it's on", async () => {
    engine();
    renderJobs();

    const now = await screen.findByRole("region", { name: "Now" });
    expect(now).toHaveTextContent("D:\\Videos, F:\\Phone to replace the originals");
    expect(now).toHaveTextContent("Done Friday about 04:10");
    expect(now).toHaveTextContent(
      "Nights only, 23:00 to 07:00 · 18 h 36 min of work left · give or take 20 min",
    );
    expect(now).toHaveTextContent("128 of 312 videos");
    expect(now).toHaveTextContent("36% of the work");
    expect(within(now).getByRole("progressbar", { name: "The job" })).toHaveAttribute(
      "aria-valuenow",
      "36",
    );
    expect(now).toHaveTextContent("Started Monday at 23:00 · the bar counts work, not videos");
    expect(now).toHaveTextContent("Last night: said 8 h 00, took 7 h 52");

    const video = within(now).getByRole("region", { name: "Working on Concert 2018.mkv" });
    expect(video).toHaveTextContent("38.2 GB to about 13.6 GB");
    expect(video).toHaveTextContent("7 min left");
    const steps = within(video)
      .getAllByRole("listitem")
      .map((step) => step.textContent);
    expect(steps).toEqual([
      "Measured2 min",
      "Shrinking 61% · 9.1× real time · piece 31 of 52",
      "Checking",
      "Swapping",
    ]);
    // The video's bar counts its steps' work: 2 min done, and 61% of a 17-minute shrink.
    expect(within(video).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "61");
    expect(screen.getByText("741 GB")).toBeInTheDocument();
  });

  it("says why the finish moved", async () => {
    engine({
      "/jobs": { ...JOBS, now: { ...NOW, why: "4K videos are taking longer than measured" } },
    });
    renderJobs();

    expect(await screen.findByRole("region", { name: "Now" })).toHaveTextContent(
      "The finish moved: 4K videos are taking longer than measured",
    );
  });

  it("says how many videos it's still reading, in place of a finish it doesn't know", async () => {
    engine({
      "/jobs": {
        ...JOBS,
        now: { ...NOW, reading: 404, finish: null, giveOrTake: null, guess: true },
        next: [
          { ...TAPES, finish: null },
          { ...CONCERTS_JOB, reading: 12, finish: null },
          { ...FAMILY_JOB, videos: 0, finish: null },
        ],
      },
    });
    renderJobs();

    const now = await screen.findByRole("region", { name: "Now" });
    expect(now).toHaveTextContent("Reading 404 of its videos");
    expect(now).toHaveTextContent("when it'll be done shows once they're read");
    expect(now).not.toHaveTextContent("of work left");
    expect(now).not.toHaveTextContent("a guess till the first video is done");
    const waiting = within(screen.getByRole("region", { name: "Next" })).getAllByRole("listitem");
    // Behind a job still being read, no job has a finish to give either.
    expect(waiting[0]).toHaveTextContent("48 videos · about 9 h of work");
    expect(waiting[0]).not.toHaveTextContent("done Sat");
    expect(waiting[1]).toHaveTextContent("reading 12 of them");
    expect(waiting[1]).not.toHaveTextContent("of work");
    expect(waiting[2]).toHaveTextContent("Nothing left to shrink");
  });

  it("asks the engine to look at the folders of the jobs in line while it's on screen", async () => {
    const fetch = engine({ "POST /jobs/look": null });
    renderJobs();

    await screen.findByRole("region", { name: "Now" });
    await waitFor(() => expect(sent(fetch, "POST", "/jobs/look")).toBe(1));
  });

  it("says a job that found nothing left to shrink ended so", async () => {
    engine({
      "/jobs": {
        ...JOBS,
        done: [{ day: "2026-12-20", jobs: [{ ...CONCERTS_JOB, state: "done", videos: 0 }] }],
      },
    });
    renderJobs();

    const done = await screen.findByRole("region", { name: "Done" });
    expect(within(done).getByRole("button")).toHaveTextContent("nothing left to shrink");
  });

  it("says when the finish is still a guess", async () => {
    engine({ "/jobs": { ...JOBS, now: { ...NOW, guess: true } } });
    renderJobs();

    const now = await screen.findByRole("region", { name: "Now" });
    expect(now).toHaveTextContent("a guess till the first video is done");
    expect(now).not.toHaveTextContent("give or take");
  });

  it("draws a tonight job's nights, video by video, with where it is now", async () => {
    engine();
    renderJobs();

    const nights = await screen.findByRole("region", { name: "Nights" });
    const rows = within(nights).getAllByRole("listitem");
    expect(rows.map((row) => row.textContent)).toEqual([
      "Mon night96 videos done",
      "Tue night01:34 · 32 done",
      "Wed night84 planned",
      "Thu nightends Fri 04:10",
    ]);
    expect(within(rows[1] as HTMLElement).getByRole("img")).toHaveAccessibleName(
      "Tue night: 32 done, one being shrunk, 56 planned. 01:34 · 32 done",
    );
  });

  it("lists what's next across the page, and what's done under it, by day", async () => {
    engine();
    renderJobs();

    const next = await screen.findByRole("region", { name: "Next" });
    const waiting = within(next).getAllByRole("listitem");
    expect(waiting).toHaveLength(3);
    expect(waiting[0]).toHaveTextContent("H:\\Old tapes to E:\\Smaller");
    expect(waiting[0]).toHaveTextContent("done Sat about 05:10");
    expect(waiting[0]).toHaveTextContent(
      "48 videos · about 9 h of work · straight through · starts as this one ends",
    );
    expect(waiting[1]).toHaveTextContent("G:\\Concerts to replace, kept 7 days");
    expect(waiting[1]).toHaveTextContent("starts Sat about 05:10");
    expect(waiting[1]).toHaveTextContent("done Sat about 11:10");
    expect(waiting[2]).toHaveTextContent("E:\\Family to replace, deleted once checked");
    expect(next).toHaveTextContent("Next · 3 jobs");

    const done = screen.getByRole("region", { name: "Done" });
    const rows = within(done).getAllByRole("button");
    expect(rows[0]).toHaveTextContent("Sunday");
    expect(rows[0]).toHaveTextContent("G:\\Recordings to replace, kept 7 days");
    expect(rows[0]).toHaveTextContent("64 videos");
    expect(rows[0]).toHaveTextContent("210 GB to 74 GB");
    expect(rows[0]).toHaveTextContent("2 left alone");
    expect(rows[1]).toHaveTextContent("Saturday");
    expect(rows[1]).toHaveTextContent("F:\\Camera to E:\\Smaller");
    expect(rows[1]).toHaveTextContent("none left alone");
    // A job cancelled before any video was done shrank nothing, whatever its plan said.
    expect(rows[2]).toHaveTextContent("Friday");
    expect(rows[2]).toHaveTextContent("453 GB, none shrunk");
    expect(rows[2]).toHaveTextContent("cancelled · 0 of 680 done");
  });

  it("says each start as near as the finish before it, and the night for a job that waits for it", async () => {
    engine({
      "/jobs": {
        ...JOBS,
        // Done by day, about: the nights-only job behind it starts as the night does.
        now: { ...NOW, when: "now", finish: at(23, 15, 8), giveOrTake: 2 * 3600, nights: [] },
        next: [
          { ...TAPES, when: "tonight", finish: at(26, 5, 8), giveOrTake: 2 * 3600 },
          CONCERTS_JOB,
          FAMILY_JOB,
        ],
      },
    });
    renderJobs();

    const next = await screen.findByRole("region", { name: "Next" });
    const waiting = within(next).getAllByRole("listitem");
    expect(waiting[0]).toHaveTextContent("nights only · starts today at 23:00");
    expect(waiting[0]).toHaveTextContent("done Sat about 05:00");
    expect(waiting[1]).toHaveTextContent("starts Sat about 05:00"); // not "05:10": as it's said
  });

  it("shows the engine's order again once a move has settled, whatever was asked", async () => {
    // The line changed as the move was sent, so the engine's order isn't the one asked for.
    const fetch = engine({ "POST /jobs/8/move": TAPES });
    renderJobs();

    const handle = await screen.findByRole("button", { name: "Move H:\\Old tapes, number 1 of 3" });
    fireEvent.keyDown(handle, { key: "ArrowDown" });

    await waitFor(() => expect(sent(fetch, "POST", "/jobs/8/move")).toBe(1));
    await waitFor(() => {
      const rows = within(screen.getByRole("region", { name: "Next" })).getAllByRole("listitem");
      expect(rows[0]).toHaveTextContent("H:\\Old tapes");
    });
  });

  it("moves a job in line by its handle's arrow keys, at once", async () => {
    const fetch = movingEngine();
    renderJobs();

    const handle = await screen.findByRole("button", { name: "Move H:\\Old tapes, number 1 of 3" });
    fireEvent.keyDown(handle, { key: "ArrowDown" });

    await waitFor(() => expect(sentBodies(fetch, "POST", "/jobs/8/move")).toEqual([{ to: 1 }]));
    const waiting = within(screen.getByRole("region", { name: "Next" })).getAllByRole("listitem");
    expect(waiting[0]).toHaveTextContent("G:\\Concerts"); // shown at once, before the engine
    expect(waiting[1]).toHaveTextContent("H:\\Old tapes");
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Move H:\\Old tapes, number 2 of 3" }),
      ).toHaveFocus(),
    );
  });

  it("moves a job in line from its menu", async () => {
    const fetch = movingEngine();
    renderJobs();

    press(await screen.findByRole("button", { name: "More for E:\\Family" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Move to the top" }));

    await waitFor(() => expect(sentBodies(fetch, "POST", "/jobs/11/move")).toEqual([{ to: 0 }]));
    const waiting = within(screen.getByRole("region", { name: "Next" })).getAllByRole("listitem");
    expect(waiting[0]).toHaveTextContent("E:\\Family");
  });

  it("moves a job in line by dragging its handle onto another", async () => {
    const fetch = movingEngine();
    renderJobs();

    const handle = await screen.findByRole("button", { name: "Move H:\\Old tapes, number 1 of 3" });
    const rows = within(screen.getByRole("region", { name: "Next" })).getAllByRole("listitem");
    const dataTransfer = { setData: vi.fn(), setDragImage: vi.fn(), effectAllowed: "" };
    fireEvent.dragStart(handle, { dataTransfer });
    fireEvent.dragOver(rows[2] as HTMLElement, { dataTransfer });
    fireEvent.drop(rows[2] as HTMLElement, { dataTransfer });

    await waitFor(() => expect(sentBodies(fetch, "POST", "/jobs/8/move")).toEqual([{ to: 2 }]));
    const waiting = within(screen.getByRole("region", { name: "Next" })).getAllByRole("listitem");
    expect(waiting.map((row) => row.textContent?.includes("Old tapes"))).toEqual([
      false,
      false,
      true,
    ]);
  });

  it("runs a job now in place of the job running, and swaps back", async () => {
    let screenNow = JOBS;
    const swapped: typeof JOBS = {
      ...JOBS,
      now: { ...NOW, ...CONCERTS_JOB, startedAt: null, done: 0, file: null, nights: [] },
      next: [{ ...NOW, finish: null }, TAPES, FAMILY_JOB],
      swappedFrom: NOW.id,
    };
    const fetch = engine({
      "/jobs": () => screenNow,
      "POST /jobs/10/run-now": () => {
        screenNow = swapped;
        return CONCERTS_JOB;
      },
      "POST /jobs/swap-back": () => {
        screenNow = JOBS;
        return NOW;
      },
    });
    renderJobs();

    const next = await screen.findByRole("region", { name: "Next" });
    const concerts = within(next).getAllByRole("listitem")[1] as HTMLElement;
    fireEvent.click(within(concerts).getByRole("button", { name: "Run now" }));

    const note = await screen.findByRole("status");
    expect(note).toHaveTextContent(
      "Swapped in for D:\\Videos, F:\\Phone, which waits first in Next. What it has done is kept, and it carries on where it stopped.",
    );
    expect(sent(fetch, "POST", "/jobs/10/run-now")).toBe(1);
    const first = within(screen.getByRole("region", { name: "Next" })).getAllByRole("listitem")[0];
    expect(first).toHaveTextContent("128 of 312 done · about 19 h left · nights only");

    fireEvent.click(screen.getByRole("button", { name: "Swap back" }));
    await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
    expect(sent(fetch, "POST", "/jobs/swap-back")).toBe(1);
  });

  it("pauses the job", async () => {
    const fetch = engine();
    renderJobs();

    (await screen.findByRole("button", { name: "Pause" })).click();

    await waitFor(() => expect(sent(fetch, "POST", "/jobs/7/pause")).toBe(1));
    expect(sent(fetch, "POST", "/jobs/7/resume")).toBe(0);
  });

  it("says a paused job is paused, and resumes it", async () => {
    const fetch = engine({ "/jobs": { ...JOBS, now: PAUSED } });
    renderJobs();

    const paused = await screen.findByRole("region", { name: "Paused" });
    expect(paused).toHaveTextContent("Nights only, 23:00 to 07:00 · 18 h 36 min of work left");
    expect(paused).not.toHaveTextContent("give or take");
    expect(paused).not.toHaveTextContent("Done Friday");
    within(paused).getByRole("button", { name: "Resume" }).click();

    await waitFor(() => expect(sent(fetch, "POST", "/jobs/7/resume")).toBe(1));
    expect(sent(fetch, "POST", "/jobs/7/pause")).toBe(0);
  });

  it("cancels a job only once asked, and not when kept going", async () => {
    const fetch = engine();
    renderJobs();

    press(await screen.findByRole("button", { name: "More for this job" }));
    (await screen.findByRole("menuitem", { name: "Cancel…" })).click();
    let asking = await screen.findByRole("dialog", { name: "Cancel this job?" });
    expect(asking).toHaveTextContent("The video being shrunk stops");
    expect(asking).toHaveTextContent(
      "The 128 videos already shrunk stay shrunk, and the rest stay as they are.",
    );
    within(asking).getByRole("button", { name: "Keep it going" }).click();
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(sent(fetch, "POST", "/jobs/7/cancel")).toBe(0);

    press(screen.getByRole("button", { name: "More for this job" }));
    (await screen.findByRole("menuitem", { name: "Cancel…" })).click();
    asking = await screen.findByRole("dialog", { name: "Cancel this job?" });
    within(asking).getByRole("button", { name: "Cancel the job" }).click();

    await waitFor(() => expect(sent(fetch, "POST", "/jobs/7/cancel")).toBe(1));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("ends the job after the video it's on, when asked from its menu", async () => {
    const fetch = engine({ "POST /jobs/7/end-after": null });
    renderJobs();

    press(await screen.findByRole("button", { name: "More for this job" }));
    (await screen.findByRole("menuitem", { name: "End after this video" })).click();

    await waitFor(() => expect(sent(fetch, "POST", "/jobs/7/end-after")).toBe(1));
    // The video it meant, as the screen showed it: the engine may be on the next by then.
    expect(sentBodies(fetch, "POST", "/jobs/7/end-after")).toEqual([{ file: 129 }]);
    expect(sent(fetch, "POST", "/jobs/7/cancel")).toBe(0);
  });

  it("says a job is ending after its video, and when, and keeps it going when asked", async () => {
    const fetch = engine({ "/jobs": { ...JOBS, now: ENDING }, "POST /jobs/7/keep-going": null });
    renderJobs();

    const now = await screen.findByRole("region", { name: "Now" });
    expect(now).toHaveTextContent("Ends today about 01:40");
    expect(now).not.toHaveTextContent("Done today");
    expect(now).toHaveTextContent("7 min of work left");
    expect(within(now).getByRole("status")).toHaveTextContent(
      "Ending after Concert 2018.mkv. The rest stay as they are, and Run again takes them later.",
    );
    press(within(now).getByRole("button", { name: "More for this job" }));
    await screen.findByRole("menuitem", { name: "Cancel…" });
    expect(screen.queryByRole("menuitem", { name: "End after this video" })).toBeNull();
    fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });

    fireEvent.click(await within(now).findByRole("button", { name: "Keep going" }));
    await waitFor(() => expect(sent(fetch, "POST", "/jobs/7/keep-going")).toBe(1));
  });

  it("offers to end after a video only while one is being worked on", async () => {
    engine({ "/jobs": { ...JOBS, now: PAUSED } });
    renderJobs();

    press(await screen.findByRole("button", { name: "More for this job" }));
    await screen.findByRole("menuitem", { name: "Cancel…" });
    expect(screen.queryByRole("menuitem", { name: "End after this video" })).toBeNull();
  });

  it("says so when the job couldn't be set to end after its video", async () => {
    engine(); // the engine answers 404
    renderJobs();

    press(await screen.findByRole("button", { name: "More for this job" }));
    (await screen.findByRole("menuitem", { name: "End after this video" })).click();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Tatami couldn't set the job to end after this video.",
    );
  });

  it("says a job in line ends after one more video, when asked to before another was run", async () => {
    engine({ "/jobs": { ...JOBS, next: [{ ...ENDING, id: 12 }, TAPES] } });
    renderJobs();

    const next = await screen.findByRole("region", { name: "Next" });
    const [ending, tapes] = within(next).getAllByRole("listitem");
    expect(ending).toHaveTextContent(
      "128 of 312 done · ends after one more video · about 5 min left · nights only",
    );
    expect(tapes).not.toHaveTextContent("ends after");
  });

  it("says a job that ended after its video ended early, in Done and on its card", async () => {
    engine({
      "/jobs": { ...JOBS, done: [{ day: "2026-12-17", jobs: [TRIPS_JOB] }] },
      "/jobs/3": { ...TRIPS_JOB, files: [] },
    });
    renderJobs();

    const done = await screen.findByRole("region", { name: "Done" });
    const row = within(done).getByRole("button");
    expect(row).toHaveTextContent("64 GB to 51 GB");
    expect(row).toHaveTextContent("ended early · 3 of 20 done");
    row.click();
    const job = await screen.findByRole("dialog", { name: "F:\\Trips to replace, kept 7 days" });
    expect(job).toHaveTextContent("20 videos · 3 done · ended early");
  });

  it("starts the job now that waits for its night, when asked", async () => {
    vi.setSystemTime(new Date(SHRINK_NOW.getTime() + 10 * 60_000));
    const fetch = engine({ "/jobs": { ...JOBS, now: WAITING }, "POST /jobs/7/run-now": null });
    renderJobs();

    const now = await screen.findByRole("region", { name: "Tonight" });
    fireEvent.click(within(now).getByRole("button", { name: "Start now" }));

    await waitFor(() => expect(sent(fetch, "POST", "/jobs/7/run-now")).toBe(1));
  });

  it("offers Start now only to a job that waits for its night", async () => {
    engine({ "/jobs": { ...JOBS, now: { ...NOW, waitingFor: "room on D:" } } });
    renderJobs();

    await screen.findByRole("region", { name: "Now" });
    expect(screen.queryByRole("button", { name: "Start now" })).toBeNull();
  });

  it("waits for the night, and says it starts by itself", async () => {
    vi.setSystemTime(new Date(SHRINK_NOW.getTime() + 10 * 60_000));
    engine({ "/jobs": { ...JOBS, now: WAITING } });
    renderJobs();

    const now = await screen.findByRole("region", { name: "Tonight" });
    expect(within(now).getByRole("status")).toHaveTextContent(
      "Waiting for the night (23:00). It starts by itself, Tatami open or in the tray.",
    );
    expect(now).toHaveTextContent("Starts tonight at 23:00 · the bar counts work, not videos");
    expect(now).toHaveTextContent("0 of 312 videos");
    expect(within(now).getByRole("progressbar", { name: "The job" })).toHaveAttribute(
      "aria-valuenow",
      "0",
    );
    expect(screen.getByRole("region", { name: "Nights" })).toBeInTheDocument();
  });

  it("says what the job waits for when it needs the owner", async () => {
    engine({ "/jobs": { ...JOBS, now: { ...NOW, waitingFor: "room on D:" } } });
    renderJobs();

    const now = await screen.findByRole("region", { name: "Now" });
    expect(within(now).getByRole("status")).toHaveTextContent(
      "Waiting for room on D:. It carries on by itself once that's sorted.",
    );
  });

  it("says nothing's running, and leads to Shrink", async () => {
    engine({ "/jobs": NOTHING_RUNNING });
    renderJobs();

    expect(await screen.findByRole("heading", { name: "Nothing running" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Nights" })).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Next" })).toHaveTextContent("Nothing waiting.");
    screen.getByRole("link", { name: "Go to Shrink" }).click();
    expect(await screen.findByText("Shrink")).toBeInTheDocument();
  });

  it("opens a job's videos, and a done video's card from them", async () => {
    engine();
    renderJobs();

    const done = await screen.findByRole("region", { name: "Done" });
    within(done).getAllByRole("button")[0]?.click();
    const job = await screen.findByRole("dialog", {
      name: "G:\\Recordings to replace, kept 7 days",
    });
    expect(job).toHaveTextContent("64 videos · 62 done · 2 left alone");
    const rows = within(within(job).getByRole("list", { name: "Its videos" })).getAllByRole(
      "listitem",
    );
    expect(rows[0]).toHaveTextContent(
      "Concert 2015.mkv24.6 GB to 8.7 GBQuality 96 of 100 · took 25 min, done",
    );
    expect(rows[2]).toHaveTextContent("Interview.mp42.4 GBAlready small: it's HEVC, left alone");

    within(job)
      .getByRole("button", { name: /^Concert 2015\.mkv/ })
      .click();
    const card = await screen.findByRole("dialog", { name: "Concert 2015.mkv" });
    expect(card).toHaveTextContent("G:\\Recordings · shrunk on Sunday");
    expect(card).toHaveTextContent("Looks the same");
    expect(card).toHaveTextContent("Quality 96 of 100 · its worst moment 93");
    expect(card).toHaveTextContent("24.6 GB to 8.7 GB");
    expect(card).toHaveTextContent("15.9 GB saved · 65%");
    expect(card).toHaveTextContent("Every track: 4 sound, 2 subtitles, the chapters");
    expect(card).toHaveTextContent("The original is kept until Sunday 27 December, then deleted.");
    expect(await within(card).findByRole("img", { name: "The before frame" })).toHaveAttribute(
      "src",
      "blob:a-frame",
    );
  });

  it("says a video looks the same by the figure it shows, and what became of an original kept a week", async () => {
    engine({ "/jobs/6/files/41": { ...CARD, worst: 92.6, keptUntil: null } });
    renderJobs();

    const done = await screen.findByRole("region", { name: "Done" });
    within(done).getAllByRole("button")[0]?.click();
    const job = await screen.findByRole("dialog", {
      name: "G:\\Recordings to replace, kept 7 days",
    });
    within(job)
      .getByRole("button", { name: /^Concert 2015\.mkv/ })
      .click();
    const card = await screen.findByRole("dialog", { name: "Concert 2015.mkv" });
    expect(card).toHaveTextContent("its worst moment 93");
    expect(card).toHaveTextContent("Looks the same"); // 93, as shown: not "Close to"
    expect(card).toHaveTextContent("The original was kept 7 days, then deleted.");
    expect(card).not.toHaveTextContent("deleted once this copy passed every check");
  });

  it("says an original is still kept while its drive isn't connected, not that it was deleted", async () => {
    engine({
      "/jobs/6/files/41": { ...CARD, keptUntil: null, canPutBack: false, keptAway: true },
    });
    renderJobs();

    const done = await screen.findByRole("region", { name: "Done" });
    within(done).getAllByRole("button")[0]?.click();
    const job = await screen.findByRole("dialog", {
      name: "G:\\Recordings to replace, kept 7 days",
    });
    within(job)
      .getByRole("button", { name: /^Concert 2015\.mkv/ })
      .click();
    const card = await screen.findByRole("dialog", { name: "Concert 2015.mkv" });
    expect(card).toHaveTextContent("The original is still kept: its drive isn't connected now.");
    expect(card).not.toHaveTextContent("then deleted");
    expect(within(card).queryByRole("button", { name: "Put back" })).not.toBeInTheDocument();
  });

  it("says on a video's card what Only these languages left out", async () => {
    engine({
      "/jobs/6/files/41": {
        ...CARD,
        tracks: { sound: 2, subtitles: 1, chapters: true, attachments: 0 },
        leftOut: { sound: 2, subtitles: 1, languages: ["Spanish", "French"], everySound: false },
      },
    });
    renderJobs();

    const done = await screen.findByRole("region", { name: "Done" });
    within(done).getAllByRole("button")[0]?.click();
    const job = await screen.findByRole("dialog", {
      name: "G:\\Recordings to replace, kept 7 days",
    });
    within(job)
      .getByRole("button", { name: /^Concert 2015\.mkv/ })
      .click();
    const card = await screen.findByRole("dialog", { name: "Concert 2015.mkv" });

    expect(card).toHaveTextContent("The tracks chosen: 2 sound, 1 subtitle, the chapters");
    expect(card).toHaveTextContent("2 sound tracks and 1 subtitle left out: Spanish, French.");
  });

  it("says when none of a video's sound was in a language chosen, so all of it was kept", () => {
    expect(
      leftOutWords({ sound: 0, subtitles: 2, languages: ["German"], everySound: true }),
    ).toEqual([
      "2 subtitles left out: German",
      "None of its sound was in a language chosen, so all of it was kept",
    ]);
  });

  it("says a Dolby Vision copy kept that layer on every frame", async () => {
    engine({ "/jobs/6/files/41": { ...CARD, layers: "Dolby Vision and HDR10+" } });
    renderJobs();

    within(await screen.findByRole("region", { name: "Done" }))
      .getAllByRole("button")[0]
      ?.click();
    (await screen.findByRole("button", { name: /^Concert 2015\.mkv/ })).click();
    const card = await screen.findByRole("dialog", { name: "Concert 2015.mkv" });

    expect(
      await within(card).findByText("Dolby Vision and HDR10+ kept on every frame"),
    ).toBeInTheDocument();
  });

  it("compares before and after from the keyboard", async () => {
    engine();
    renderJobs();

    within(await screen.findByRole("region", { name: "Done" }))
      .getAllByRole("button")[0]
      ?.click();
    (await screen.findByRole("button", { name: /^Concert 2015\.mkv/ })).click();
    const line = await screen.findByRole("slider", { name: "Move between before and after" });
    expect(line).toHaveAttribute("aria-valuenow", "50");

    const turns: [Parameters<typeof fireEvent.keyDown>[1], string][] = [
      [{ key: "ArrowRight" }, "55"],
      [{ key: "ArrowLeft", shiftKey: true }, "45"],
      [{ key: "PageUp" }, "65"],
      [{ key: "End" }, "100"],
      [{ key: "ArrowRight" }, "100"],
      [{ key: "Home" }, "0"],
    ];
    for (const [key, figure] of turns) {
      fireEvent.keyDown(line, key);
      expect(line).toHaveAttribute("aria-valuenow", figure);
    }
  });

  it("puts the original back only once asked", async () => {
    const fetch = engine();
    renderJobs();

    within(await screen.findByRole("region", { name: "Done" }))
      .getAllByRole("button")[0]
      ?.click();
    (await screen.findByRole("button", { name: /^Concert 2015\.mkv/ })).click();
    (await screen.findByRole("button", { name: "Put back the original" })).click();
    let asking = await screen.findByRole("dialog", { name: "Put back the original?" });
    expect(asking).toHaveTextContent("15.9 GB comes off what's been saved.");
    within(asking).getByRole("button", { name: "Keep the smaller copy" }).click();
    expect(await screen.findByRole("dialog", { name: "Concert 2015.mkv" })).toBeInTheDocument();
    expect(sent(fetch, "POST", "/jobs/6/files/41/put-back")).toBe(0);

    screen.getByRole("button", { name: "Put back the original" }).click();
    asking = await screen.findByRole("dialog", { name: "Put back the original?" });
    within(asking).getByRole("button", { name: "Put back the original" }).click();

    const card = await screen.findByRole("dialog", { name: "Concert 2015.mkv" });
    await waitFor(() => expect(card).toHaveTextContent("The original is back where it was."));
    expect(sent(fetch, "POST", "/jobs/6/files/41/put-back")).toBe(1);
    expect(within(card).queryByRole("slider")).not.toBeInTheDocument();
    expect(
      within(card).queryByRole("button", { name: "Put back the original" }),
    ).not.toBeInTheDocument();
  });

  it("runs a finished job again for what's not yet shrunk", async () => {
    const fetch = engine();
    renderJobs();

    within(await screen.findByRole("region", { name: "Done" }))
      .getAllByRole("button")[0]
      ?.click();
    (await screen.findByRole("button", { name: "Run it again" })).click();

    await waitFor(() => expect(sent(fetch, "POST", "/jobs/6/again")).toBe(1));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});

describe("how often Jobs asks", () => {
  const jobs = (change: Partial<JobNow>, next = JOBS.next): Jobs => ({
    ...JOBS,
    now: { ...NOW, ...change },
    next,
  });

  it("asks every second while a job runs, or is about to", () => {
    expect(jobsPoll(JOBS)).toBe(1000);
    expect(jobsPoll(jobs({ state: "waiting", waitingFor: null }))).toBe(1000); // just started
  });

  it("asks every 2 seconds while a job in line is still being read", () => {
    const night = { state: "waiting", waitingFor: "the night (23:00)" } as const;
    expect(jobsPoll(jobs({ ...night, reading: 40 }))).toBe(2000);
    expect(jobsPoll(jobs(night, [{ ...TAPES, reading: 3 }]))).toBe(2000);
  });

  it("asks every 10 seconds otherwise", () => {
    expect(jobsPoll(jobs({ state: "waiting", waitingFor: "the night (23:00)" }))).toBe(10_000);
    expect(jobsPoll(jobs({ state: "paused" }))).toBe(10_000);
    expect(jobsPoll(NOTHING_RUNNING)).toBe(10_000);
    expect(jobsPoll(undefined)).toBe(10_000);
  });

  it("keeps a job's videos up to date while it runs, waits or is paused, not once it's over", () => {
    const card = (state: JobDetail["state"]): JobDetail => ({ ...RECORDINGS_VIDEOS, state });
    expect(jobPoll(card("running"))).toBe(2000);
    expect(jobPoll(card("waiting"))).toBe(5000);
    expect(jobPoll(card("paused"))).toBe(5000);
    expect(jobPoll(card("done"))).toBe(false);
    expect(jobPoll(card("cancelled"))).toBe(false);
    expect(jobPoll(undefined)).toBe(false);
  });
});

describe("NowPanel", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    shell.invoke.mockReset();
  });

  it("doesn't take a second Swap back while one is on its way", () => {
    // A double click sent two: the second found nothing to swap back, and said so for good.
    engine();
    shell.invoke.mockImplementation(async (command: string) =>
      command === "engine_status" ? READY : undefined,
    );
    const asked = vi.fn();
    render(
      <Providers>
        <NowPanel
          job={NOW}
          onVideos={() => {}}
          onCancel={() => {}}
          swappedFrom={TAPES}
          onSwapBack={asked}
          swappingBack
        />
      </Providers>,
    );

    const button = screen.getByRole("button", { name: "Swap back" });
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(asked).not.toHaveBeenCalled();
  });

  it("never shows the job or its video further on than the engine says", () => {
    engine();
    shell.invoke.mockImplementation(async (command: string) =>
      command === "engine_status" ? READY : undefined,
    );
    const job = (progress: number, file: number): JobNow => ({
      ...NOW,
      progress,
      file: NOW.file && { ...NOW.file, progress: file },
    });
    const { rerender } = render(
      <Providers>
        <NowPanel job={job(0, 0)} onVideos={() => {}} onCancel={() => {}} />
      </Providers>,
    );
    const bars = () => screen.getAllByRole("progressbar");

    for (const [progress, file, shown, video] of [
      // The video's own: 2 min measured, then its 17-minute shrink, then a minute's check and
      // the swap, so a shrink at its end is 94% of the video.
      [0, 0, 0, 9],
      [0.004, 0.1, 0, 18],
      [0.129, 0.5, 12, 52],
      [0.3649, 0.61, 36, 61],
      [0.5, 0.999, 50, 94],
      [0.9999, 1, 99, 94],
      [1, 1, 100, 94],
    ] as const) {
      rerender(
        <Providers>
          <NowPanel job={job(progress, file)} onVideos={() => {}} onCancel={() => {}} />
        </Providers>,
      );
      const [whole, one] = bars();
      expect(whole).toHaveAttribute("aria-valuenow", String(shown));
      expect(Number(whole?.getAttribute("aria-valuenow"))).toBeLessThanOrEqual(progress * 100);
      expect(one).toHaveAttribute("aria-valuenow", String(video));
    }
  });
});
