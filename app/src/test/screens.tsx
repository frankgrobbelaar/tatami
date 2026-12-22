/**
 * What the screens tests share (pages-screens.test.tsx, readme-screens.test.tsx): the engine and
 * the shell as a screen is drawn, the page in the window as Tatami draws it, and a screen written
 * out once it shows what it's for. Every name is made up.
 *
 * Each test file still mocks the shell's modules itself, as vi.mock belongs in the file it's for;
 * `shellAnswers` then answers through the mocked `invoke`:
 *
 *   const shell = vi.hoisted(() => ({ invoke: vi.fn() }));
 *   vi.mock("@tauri-apps/api/core", () => ({ invoke: shell.invoke }));
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { invoke } from "@tauri-apps/api/core";
import { act, fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { type Mock, vi } from "vitest";
import { AppShell } from "@/components/shell/app-shell";
import {
  type Backup,
  EngineProvider,
  type EngineStatus,
  type Health,
  type Tool,
} from "@/lib/engine";
import { DATA, fakeEngine, PC, READY, SETTINGS } from "./engine";
import { dump, measuredBoxes } from "./shots";
import { CARD, CHOICES, JOBS, PLAN, RECORDINGS_VIDEOS, SOURCES, STAGE, TREES } from "./shrinking";

export const HEALTH: Health = {
  status: "ok",
  version: "0.1.0",
  dataDir: "C:\\Users\\Sam\\AppData\\Local\\Tatami",
  schemaVersion: 1,
};

export const FFMPEG: Tool = {
  id: "ffmpeg",
  name: "ffmpeg",
  version: "9.1",
  purpose: "Reads, shrinks and checks every kind of video.",
  licence: "LGPL-3.0-or-later",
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

export const BACKUPS = {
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
export const EVERYWHERE: Record<string, unknown> = {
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
export function framesShown() {
  vi.spyOn(URL, "createObjectURL").mockReturnValue(
    `data:image/svg+xml,${encodeURIComponent(STAGE)}`,
  );
  vi.spyOn(URL, "revokeObjectURL").mockReturnValue(undefined);
}

/** Opens a menu as a pointer does (Radix opens on the press, not the click). */
export function press(button: HTMLElement) {
  fireEvent.pointerDown(button, { button: 0, ctrlKey: false });
}

/** An answer the engine never gives: what asks for it is still loading. */
export const PENDING = "pending";

/** The engine for a screen: what every screen has, and `answers`. */
export function engine(answers: Record<string, unknown> = {}) {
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

/** The shell's answers: the engine as `status` says, and Settings' choices. The test file has
 * mocked `invoke` (see the top of this file), so this is its stand-in. */
export function shellAnswers(status: EngineStatus = READY, update: unknown = null) {
  (invoke as unknown as Mock<(command: string) => Promise<unknown>>).mockImplementation(
    async (command: string) => {
      if (command === "engine_status") return status;
      if (command === "theme") return "sumi";
      if (command === "look") return "windows";
      if (command === "start_with_windows") return false;
      if (command === "keep_in_tray") return true;
      if (command === "prepare_update") return update;
      return undefined;
    },
  );
}

/** A page in the window as Tatami draws it: `route` as app.tsx routes it, opened at `at`, in the
 * shell unless it's Setup, which has its own frame. */
export function draw(route: string, at: string, element: ReactNode) {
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
export async function settle(ms = 600) {
  for (let waited = 0; waited < ms; waited += 100) {
    await act(async () => {
      await new Promise((done) => setTimeout(done, 100));
    });
  }
}

/** A screen drawn and written out once it shows `shows`. */
export async function shot(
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
