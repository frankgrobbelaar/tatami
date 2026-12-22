/**
 * Every page of Tatami and its states, as Tatami draws them, written out for scripts/cut-off.mjs
 * to look over (docs/development.md, "Finding what's cut off"), or to be shot in each of the six
 * looks, the three themes dark and light:
 *
 *   node scripts/readme-pictures.mjs --screens app/src/test/pages-screens.test.tsx --out <folder>
 *
 * Shrink with nothing added, reading, measuring, measured and not fitting, while it loads and when
 * the engine couldn't answer or isn't running; Jobs running, waiting for the night, paused and with
 * nothing running, a job's videos and a finished video's card over it, and Cancel's question;
 * Setup's Tools step downloading, to download, ready and failed, and its last step, This PC,
 * testing, done and on a PC with no graphics card; each of Settings' sections: Shrinking with the
 * processor doing the work, on a PC with no card and with a time it can't read; This PC testing,
 * not tested, with an encoder that didn't start and with no card; Restore's card with a backup
 * chosen; the damaged records' way back; an update ready; and the notes at the window's foot.
 * Skipped unless TATAMI_SHOTS names a folder. Every name is made up.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, it, vi } from "vitest";
import { AppShell } from "@/components/shell/app-shell";
import { JobsPage } from "@/features/jobs/jobs-page";
import { SettingsPage } from "@/features/settings/settings-page";
import { SetupPage } from "@/features/setup/setup-page";
import { ShrinkPage } from "@/features/shrink/shrink-page";
import {
  type Backup,
  type Damage,
  EngineProvider,
  type EngineStatus,
  type Health,
  type Pc,
  type Tool,
} from "@/lib/engine";
import { DATA, fakeEngine, PC, PC_NO_CARD, PC_UNTESTED, READY, SETTINGS } from "./engine";
import { dump, measuredBoxes, SHOTS } from "./shots";
import {
  CARD,
  CHOICES,
  JOBS,
  JOBS_NOW,
  MEASURING,
  NO_SOURCES,
  NOT_FITTING,
  NOTHING_RUNNING,
  PAUSED,
  PHONE,
  PLAN,
  RECORDINGS_VIDEOS,
  SHRINK_NOW,
  SOURCES,
  STAGE,
  TREES,
  VIDEOS,
  WAITING,
} from "./shrinking";

const shell = vi.hoisted(() => ({ invoke: vi.fn() }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: shell.invoke }));
/** What the shell tells of while a screen is drawn: a note from the engine, by its event's name. */
const told = vi.hoisted(() => ({ events: {} as Record<string, unknown> }));
vi.mock("@tauri-apps/api/event", () => ({
  listen: async (name: string, heard: (event: { payload: unknown }) => void) => {
    const payload = told.events[name];
    if (payload) setTimeout(() => heard({ payload }), 0);
    return () => {};
  },
}));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({
    minimize() {},
    toggleMaximize() {},
    close() {},
    setProgressBar: async () => {},
  }),
}));

const HEALTH: Health = {
  status: "ok",
  version: "0.1.0",
  dataDir: "C:\\Users\\Sam\\AppData\\Local\\Tatami",
  schemaVersion: 1,
};

const FFMPEG: Tool = {
  id: "ffmpeg",
  name: "ffmpeg",
  version: "9.1",
  purpose: "Reads, shrinks and checks every kind of video.",
  licence: "LGPL-2.1-or-later",
  size: 82_792_900,
  when: "setup",
  state: "ready",
  done: 82_792_900,
  problem: null,
};

/** A backup made at `made`, local time: "2026-12-21T03:00". */
function backup(made: string, kind: Partial<Backup> = {}): Backup {
  const [date, time = ""] = made.split("T");
  return {
    name: `tatami ${date} ${time.replace(":", "")}.db`,
    made,
    size: 4_300_000,
    beforeRestoring: false,
    fromExport: false,
    byHand: false,
    ...kind,
  };
}

const BACKUPS = {
  backups: [
    backup("2026-12-22T03:00"),
    backup("2026-12-21T17:42", { byHand: true }),
    backup("2026-12-21T03:00"),
    backup("2026-12-20T03:00"),
  ],
  restored: null,
};

/** What every screen is told, unless a test says otherwise: Shrink as the boards draw it, with
 * its first folder open, and the job running two nights in. */
const EVERYWHERE: Record<string, unknown> = {
  "/settings": { ...SETTINGS, nightStart: "23:00", nightEnd: "07:00" },
  "/records": null,
  "/health": HEALTH,
  "/tools": [FFMPEG],
  "/data": DATA,
  "/backups": BACKUPS,
  "/pc": PC,
  "/sources": SOURCES,
  "/tree": (_init: RequestInit | undefined, url: URL) =>
    TREES[url.searchParams.get("path") ?? ""] ?? { path: "", children: [] },
  "/choices": CHOICES,
  "/plan": PLAN,
  "/jobs": JOBS,
  "/jobs/6": RECORDINGS_VIDEOS,
  "/jobs/6/files/41": CARD,
  "/jobs/6/files/41/frame": () => new Response(new Blob([STAGE], { type: "image/svg+xml" })),
};

/** A frame as the page would show it: the made-up stage, written into the page so the shot has
 * it (a blob's address means nothing once the page is written out). */
function framesShown() {
  vi.spyOn(URL, "createObjectURL").mockReturnValue(
    `data:image/svg+xml,${encodeURIComponent(STAGE)}`,
  );
  vi.spyOn(URL, "revokeObjectURL").mockReturnValue(undefined);
}

/** Opens a menu as a pointer does (Radix opens on the press, not the click). */
function press(button: HTMLElement) {
  fireEvent.pointerDown(button, { button: 0, ctrlKey: false });
}

/** This PC with one encoder changed. */
function pcWith(name: string, changed: Partial<Pc["encoders"][number]>): Pc {
  return {
    ...PC,
    encoders: PC.encoders.map((each) => (each.name === name ? { ...each, ...changed } : each)),
  };
}

/** An answer the engine never gives: what asks for it is still loading. */
const PENDING = "pending";

/** The engine for a screen: what every screen has, and `answers`. */
function engine(answers: Record<string, unknown> = {}) {
  const all = { ...EVERYWHERE, ...answers };
  const waiting = Object.keys(all).filter((path) => all[path] === PENDING);
  const fetch = fakeEngine(
    Object.fromEntries(Object.entries(all).filter(([, answer]) => answer !== PENDING)),
  );
  const answer = fetch.getMockImplementation();
  fetch.mockImplementation(async (input, init) => {
    const url = new URL(input instanceof Request ? input.url : String(input));
    if (waiting.includes(url.pathname)) return new Promise<Response>(() => {});
    return answer ? answer(input, init) : Response.json({ detail: "Not found" }, { status: 404 });
  });
}

/** The shell's answers: the engine as `status` says, and Settings' choices. */
function shellAnswers(status: EngineStatus = READY, update: unknown = null) {
  shell.invoke.mockImplementation(async (command: string) => {
    if (command === "engine_status") return status;
    if (command === "theme") return "sumi";
    if (command === "look") return "windows";
    if (command === "start_with_windows") return false;
    if (command === "keep_in_tray") return true;
    if (command === "prepare_update") return update;
    return undefined;
  });
}

/** A page in the window as Tatami draws it: `route` as app.tsx routes it, opened at `at`, in the
 * shell unless it's Setup, which has its own frame. */
function draw(route: string, at: string, element: ReactNode) {
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queries}>
      <EngineProvider>
        <MemoryRouter initialEntries={[at]}>
          <Routes>
            {route === "/setup" ? (
              <Route path={route} element={element} />
            ) : (
              <Route element={<AppShell />}>
                <Route path={route} element={element} />
              </Route>
            )}
          </Routes>
        </MemoryRouter>
      </EngineProvider>
    </QueryClientProvider>,
  );
}

/** Lets the page settle: the engine's answers in and shown. */
async function settle(ms = 600) {
  for (let waited = 0; waited < ms; waited += 100) {
    await act(async () => {
      await new Promise((done) => setTimeout(done, 100));
    });
  }
}

/** A screen drawn and written out once it shows `shows`. */
async function shot(
  name: string,
  shows: string | RegExp,
  drawIt: () => void,
  then?: () => Promise<void>,
) {
  await measuredBoxes(name);
  drawIt();
  await screen.findAllByText(shows, {}, { timeout: 4000 });
  await then?.();
  await settle();
  await dump(name);
}

describe.runIf(SHOTS)("Every page and its states", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
    shell.invoke.mockReset();
    told.events = {};
  });

  it("shrink", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: SHRINK_NOW });
    shellAnswers();
    engine();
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

  it("shrink-long-path", async () => {
    // A root added deep in a drive: its whole path is its name, and it must narrow to fit.
    vi.useFakeTimers({ toFake: ["Date"], now: SHRINK_NOW });
    shellAnswers();
    const deep = "D:\\Videos\\Family\\Holidays and trips\\Summer by the sea, 2019 to 2023\\Camera";
    engine({ "/sources": { ...SOURCES, roots: [{ ...VIDEOS, path: deep, name: deep }, PHONE] } });
    await shot("shrink-long-path", /Saves about/, () => draw("/", "/", <ShrinkPage />));
  });

  it("shrink-empty", async () => {
    shellAnswers();
    engine({ "/sources": NO_SOURCES, "/plan": { ...PLAN, videos: 0, bytes: 0, drives: [] } });
    await shot("shrink-empty", "Add the videos to shrink", () => draw("/", "/", <ShrinkPage />));
  });

  it("shrink-reading", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: SHRINK_NOW });
    shellAnswers();
    engine({
      "/sources": {
        ...SOURCES,
        reading: true,
        // F:\Phone was just added: 9 of its videos read so far, each ticked as it comes.
        roots: [
          VIDEOS,
          { ...PHONE, reading: true, videos: 9, bytes: 81e9, ticked: 9, tickedBytes: 81e9 },
        ],
        videos: 321,
        ticked: 297,
        tickedBytes: 2.28e12,
        leftAlone: 0,
      },
      "/plan": MEASURING,
    });
    await shot("shrink-reading", "Reading the videos", () => draw("/", "/", <ShrinkPage />));
  });

  it("shrink-measuring", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: SHRINK_NOW });
    shellAnswers();
    engine({ "/plan": MEASURING });
    await shot("shrink-measuring", /Trying short samples/, () => draw("/", "/", <ShrinkPage />));
  });

  it("shrink-not-fitting", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: SHRINK_NOW });
    shellAnswers();
    engine({
      "/plan": NOT_FITTING,
      "/sources": {
        ...SOURCES,
        roots: [VIDEOS, { ...PHONE, connected: false }],
      },
    });
    await shot("shrink-not-fitting", /Not enough room on D:/, () => draw("/", "/", <ShrinkPage />));
  });

  it("shrink-folder", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: SHRINK_NOW });
    shellAnswers();
    engine({
      "/choices": { ...CHOICES, to: "folder", folder: "E:\\Smaller" },
      "/plan": {
        ...PLAN,
        drives: [
          { ...PLAN.drives[0], comesBack: 0, needs: 0 },
          { ...PLAN.drives[1], comesBack: 0, needs: 0 },
          { drive: "E:", size: 4e12, free: 2.9e12, comesBack: 0, needs: 0.92e12, fits: true },
        ],
      },
    });
    await shot("shrink-folder", "E:\\Smaller", () => draw("/", "/", <ShrinkPage />));
  });

  it("shrink-loading", async () => {
    shellAnswers();
    engine({ "/sources": PENDING });
    await shot(
      "shrink-loading",
      "Smaller videos that look and sound the same.",
      () => draw("/", "/", <ShrinkPage />),
      async () => {
        await screen.findByRole("status", { name: "Loading Shrink" });
      },
    );
  });

  it("shrink-problem", async () => {
    shellAnswers();
    engine({
      "/sources": () =>
        Response.json({ detail: "The records are busy with the nightly backup." }, { status: 503 }),
    });
    await shot("shrink-problem", /busy with the nightly backup/, () =>
      draw("/", "/", <ShrinkPage />),
    );
  });

  it("engine-failed", async () => {
    shellAnswers({
      state: "failed",
      message: "It stopped as it started.",
      details:
        'Traceback (most recent call last):\n  File "tatami\\serve.py", line 12\nOSError: [WinError 10048] The address is already in use',
    });
    engine();
    await shot("engine-failed", "Tatami's engine isn't running.", () =>
      draw("/", "/", <ShrinkPage />),
    );
  });

  it("jobs", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    shellAnswers();
    engine();
    await shot("jobs", "Saved so far", () => draw("/jobs", "/jobs", <JobsPage />));
  });

  it("jobs-waiting", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: new Date(SHRINK_NOW.getTime() + 10 * 60_000) });
    shellAnswers();
    engine({ "/jobs": { ...JOBS, now: WAITING } });
    await shot("jobs-waiting", /Waiting for the night/, () => draw("/jobs", "/jobs", <JobsPage />));
  });

  it("jobs-paused", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    shellAnswers();
    engine({ "/jobs": { ...JOBS, now: PAUSED } });
    await shot("jobs-paused", "Resume", () => draw("/jobs", "/jobs", <JobsPage />));
  });

  it("jobs-nothing", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    shellAnswers();
    engine({ "/jobs": NOTHING_RUNNING });
    await shot("jobs-nothing", "Nothing running", () => draw("/jobs", "/jobs", <JobsPage />));
  });

  it("jobs-loading", async () => {
    shellAnswers();
    engine({ "/jobs": PENDING });
    await shot(
      "jobs-loading",
      "What's running, what's next and what's done.",
      () => draw("/jobs", "/jobs", <JobsPage />),
      async () => {
        await screen.findByRole("status", { name: "Loading Jobs" });
      },
    );
  });

  it("jobs-videos", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    shellAnswers();
    engine();
    await shot(
      "jobs-videos",
      "Saved so far",
      () => draw("/jobs", "/jobs", <JobsPage />),
      async () => {
        within(await screen.findByRole("region", { name: "Done" }))
          .getAllByRole("button")[0]
          ?.click();
        await screen.findByRole("list", { name: "Its videos" });
      },
    );
  });

  it("jobs-card", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    framesShown();
    shellAnswers();
    engine();
    await shot(
      "jobs-card",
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

  it("jobs-put-back", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    framesShown();
    shellAnswers();
    engine();
    await shot(
      "jobs-put-back",
      "Saved so far",
      () => draw("/jobs", "/jobs", <JobsPage />),
      async () => {
        within(await screen.findByRole("region", { name: "Done" }))
          .getAllByRole("button")[0]
          ?.click();
        (await screen.findByRole("button", { name: /^Concert 2015\.mkv/ })).click();
        (await screen.findByRole("button", { name: "Put back the original" })).click();
        await screen.findByRole("dialog", { name: "Put back the original?" });
      },
    );
  });

  it("jobs-cancel", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: JOBS_NOW });
    shellAnswers();
    engine();
    await shot(
      "jobs-cancel",
      "Saved so far",
      () => draw("/jobs", "/jobs", <JobsPage />),
      async () => {
        press(await screen.findByRole("button", { name: "More for this job" }));
        (await screen.findByRole("menuitem", { name: "Cancel…" })).click();
        await screen.findByRole("dialog", { name: "Cancel this job?" });
      },
    );
  });

  for (const [state, shows, tool] of [
    ["downloading", /Downloading ffmpeg|46%/, { state: "downloading", done: 38_084_734 }],
    ["missing", "Download", { state: "missing", done: 0 }],
    [
      "failed",
      "Try again",
      { state: "failed", done: 0, problem: "The download stopped: the network went away." },
    ],
  ] as const)
    it(`setup-tools-${state}`, async () => {
      shellAnswers();
      engine({ "/settings": { ...SETTINGS, setUp: false }, "/tools": [{ ...FFMPEG, ...tool }] });
      await shot(`setup-tools-${state}`, shows, () => draw("/setup", "/setup", <SetupPage />));
    });

  for (const [name, shows, pc] of [
    // Testing as Setup opens the step: trying each way, three of seven tried.
    [
      "testing",
      "Testing this PC",
      {
        ...PC_UNTESTED,
        testing: true,
        timing: true,
        checking: { step: "encoders", done: 2, total: 7 },
      },
    ],
    ["done", "NVIDIA GeForce GTX 1660 Super · NVENC", PC],
    ["no-card", "No graphics card found", PC_NO_CARD],
  ] as const)
    it(`setup-pc-${name}`, async () => {
      shellAnswers();
      engine({ "/settings": { ...SETTINGS, setUp: false }, "/pc": pc });
      await shot(`setup-pc-${name}`, shows, () => draw("/setup", "/setup", <SetupPage />));
    });

  for (const section of ["general", "shrinking", "pc", "data", "about"])
    it(`settings-${section}`, async () => {
      // About says where updates stand as an installed copy does.
      if (section === "about") vi.stubEnv("PROD", true);
      shellAnswers();
      engine();
      await shot(`settings-${section}`, "Settings", () =>
        draw("/settings/:section", `/settings/${section}`, <SettingsPage />),
      );
    });

  for (const [name, shows, answers] of [
    [
      "processor",
      /^HEVC needs the graphics card/,
      { "/settings": { ...SETTINGS, worker: "processor" } },
    ],
    ["no-card", /^No graphics card here/, { "/pc": PC_NO_CARD }],
  ] as const)
    it(`settings-shrinking-${name}`, async () => {
      shellAnswers();
      engine(answers);
      await shot(`settings-shrinking-${name}`, shows, () =>
        draw("/settings/:section", "/settings/shrinking", <SettingsPage />),
      );
    });

  it("settings-shrinking-wrong-time", async () => {
    shellAnswers();
    engine();
    await shot(
      "settings-shrinking-wrong-time",
      "Nights",
      () => draw("/settings/:section", "/settings/shrinking", <SettingsPage />),
      async () => {
        const end = await screen.findByRole("textbox", { name: "Nights end at" });
        fireEvent.change(end, { target: { value: "half six" } });
        fireEvent.keyDown(end, { key: "Enter" });
        await screen.findByText(/isn't a time Tatami can read/);
      },
    );
  });

  for (const [name, shows, pc] of [
    [
      "testing",
      "Testing this PC",
      { ...PC, testing: true, timing: true, checking: { step: "timing", done: 1, total: 3 } },
    ],
    ["not-tested", "Not tested yet", PC_UNTESTED],
    [
      "problem",
      "Didn't start",
      pcWith("hevc_nvenc", {
        works: false,
        problem:
          "Driver does not support the required nvenc API version. Required: 13.0 Found: 12.2",
        hourOf1080p: null,
        measuredOn: 0,
      }),
    ],
    ["no-card", "No graphics card found", PC_NO_CARD],
  ] as const)
    it(`settings-pc-${name}`, async () => {
      shellAnswers();
      engine({ "/pc": pc });
      await shot(`settings-pc-${name}`, shows, () =>
        draw("/settings/:section", "/settings/pc", <SettingsPage />),
      );
    });

  it("settings-data-restore", async () => {
    shellAnswers();
    engine();
    await shot(
      "settings-data-restore",
      "Nightly backups",
      () => draw("/settings/:section", "/settings/data", <SettingsPage />),
      async () => {
        await screen.findByText(/Newest/); // the backups in, so there's one to choose
        fireEvent.click(await screen.findByRole("button", { name: "Restore…" }));
        fireEvent.click(await screen.findByRole("radio", { name: /by hand/ }));
      },
    );
  });

  it("settings-data-clear", async () => {
    shellAnswers();
    engine();
    await shot(
      "settings-data-clear",
      "Finished jobs",
      () => draw("/settings/:section", "/settings/data", <SettingsPage />),
      async () => {
        fireEvent.click(await screen.findByRole("button", { name: "Clear…" }));
        await screen.findByRole("dialog", { name: "Clear finished jobs?" });
      },
    );
  });

  it("damaged-records", async () => {
    shellAnswers();
    const damage: Damage = {
      problem: "file is not a database",
      badRead: false,
      backup: "tatami 2026-12-21 0300.db",
      made: "2026-12-21T03:00:00",
    };
    engine({ "/records": damage });
    await shot("damaged-records", "Tatami's records are damaged", () =>
      draw("/", "/", <ShrinkPage />),
    );
  });

  it("update-ready", async () => {
    vi.stubEnv("PROD", true); // only installed copies check for updates
    shellAnswers(READY, {
      version: "0.2.0",
      notes:
        "### Added\n\n- Three themes: Sumi, Igusa and Heri, each light and dark.\n- Settings › General has Theme.\n\n### Fixed\n\n- The download bar glides to each figure.",
    });
    engine();
    await shot("update-ready", "Tatami 0.2.0 is ready", () => draw("/", "/", <ShrinkPage />));
  });

  it("notes", async () => {
    vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    told.events = {
      notice: {
        title: "Backed up",
        body: "Tatami's records are kept safe till the next night.",
        link: "/settings/data",
      },
    };
    shellAnswers();
    engine();
    await shot("notes", "Backed up", () => draw("/", "/", <ShrinkPage />));
  });
});
