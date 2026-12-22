/**
 * Every page of Tatami and its states, as Tatami draws them, written out for scripts/cut-off.mjs
 * to look over (docs/development.md, "Finding what's cut off"), or to be shot in each of the six
 * looks, the three themes dark and light:
 *
 *   node scripts/readme-pictures.mjs --screens app/src/test/pages-screens.test.tsx --out <folder>
 *
 * Home, while it loads and when the engine couldn't answer or isn't running; Setup's Tools step
 * downloading, to download, ready and failed; each of Settings' sections, with a backup being
 * chosen; the damaged records' way back; a card over the page; an update ready; and the notes at
 * the window's foot. Skipped unless TATAMI_SHOTS names a folder. Every name is made up.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, it, vi } from "vitest";
import { AppShell } from "@/components/shell/app-shell";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import { HomePage } from "@/features/home/home-page";
import { SettingsPage } from "@/features/settings/settings-page";
import { SetupPage } from "@/features/setup/setup-page";
import {
  type Backup,
  type Damage,
  EngineProvider,
  type EngineStatus,
  type Health,
  type Tool,
} from "@/lib/engine";
import { DATA, fakeEngine, READY, SETTINGS } from "./engine";
import { dump, measuredBoxes, SHOTS } from "./shots";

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
  getCurrentWindow: () => ({ minimize() {}, toggleMaximize() {}, close() {} }),
}));

const HEALTH: Health = {
  status: "ok",
  version: "0.1.0",
  dataDir: "C:\\Users\\owner\\AppData\\Local\\Tatami",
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

/** What every screen is told, unless a test says otherwise. */
const EVERYWHERE: Record<string, unknown> = {
  "/settings": SETTINGS,
  "/records": null,
  "/health": HEALTH,
  "/tools": [FFMPEG],
  "/data": DATA,
  "/backups": BACKUPS,
};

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

/** A card over Home, as the boards draw a video's: its name, where it is, and what's next. */
function Card() {
  return (
    <Dialog open>
      <DialogContent>
        <DialogHeader
          title="Concert 2018.mkv"
          description="D:\Videos\Holidays · shrunk on Sunday"
        />
        <DialogBody>
          <p className="text-14 text-soft">
            From 4.2 GB to 1.1 GB, and it looks the same: every track, the chapters and its dates
            came across.
          </p>
        </DialogBody>
        <DialogFooter>
          <span className="text-13 text-muted">
            The original is kept until Sunday 27 December, then deleted.
          </span>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="ghost">
              Show in folder
            </Button>
            <Button size="sm">Put back the original</Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

describe.runIf(SHOTS)("Every page and its states", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
    shell.invoke.mockReset();
    told.events = {};
  });

  it("home", async () => {
    shellAnswers();
    engine();
    await shot("home", "Tatami is being built", () => draw("/", "/", <HomePage />));
  });

  it("home-loading", async () => {
    shellAnswers();
    engine({ "/settings": PENDING });
    await shot(
      "home-loading",
      "Your videos, folded small.",
      () => draw("/", "/", <HomePage />),
      async () => {
        await screen.findByRole("status", { name: "Loading Home" });
      },
    );
  });

  it("home-problem", async () => {
    shellAnswers();
    engine({
      "/settings": () =>
        Response.json({ detail: "The records are busy with the nightly backup." }, { status: 503 }),
    });
    await shot("home-problem", /busy with the nightly backup/, () => draw("/", "/", <HomePage />));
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
      draw("/", "/", <HomePage />),
    );
  });

  for (const [state, shows, tool] of [
    ["downloading", /Downloading ffmpeg|46%/, { state: "downloading", done: 38_084_734 }],
    ["missing", "Download", { state: "missing", done: 0 }],
    ["ready", "Ready", {}],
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

  for (const section of ["general", "data", "updates", "about"])
    it(`settings-${section}`, async () => {
      shellAnswers();
      engine();
      await shot(`settings-${section}`, "Settings", () =>
        draw("/settings/:section", `/settings/${section}`, <SettingsPage />),
      );
    });

  it("settings-data-restore", async () => {
    shellAnswers();
    engine();
    await shot(
      "settings-data-restore",
      "Restore a backup",
      () => draw("/settings/:section", "/settings/data", <SettingsPage />),
      async () => {
        await screen.findByText(/Last backup/); // the backups in, so there's one to choose
        fireEvent.click(await screen.findByRole("button", { name: "Restore a backup" }));
        fireEvent.click(await screen.findByRole("radio", { name: /by hand/ }));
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
      draw("/", "/", <HomePage />),
    );
  });

  it("card", async () => {
    shellAnswers();
    engine();
    await shot("card", "Concert 2018.mkv", () =>
      draw(
        "/",
        "/",
        <>
          <HomePage />
          <Card />
        </>,
      ),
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
    await shot("update-ready", "Tatami 0.2.0 is ready", () => draw("/", "/", <HomePage />));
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
    await shot("notes", "Backed up", () => draw("/", "/", <HomePage />));
  });
});
