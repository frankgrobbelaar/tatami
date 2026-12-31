import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, type Mock, vi } from "vitest";
import {
  type Drive,
  EngineProvider,
  type EngineStatus,
  type Plan,
  type Sources,
} from "@/lib/engine";
import { fakeEngine, READY, SETTINGS } from "@/test/engine";
import {
  CHOICES,
  DRIVE_AWAY,
  LEFT_ALONE,
  MEASURING,
  NO_SOURCES,
  NOT_FITTING,
  PHONE,
  PLAN,
  SHRINK_NOW,
  SOURCES,
  TREES,
  VIDEOS,
} from "@/test/shrinking";
import { pillWords } from "./choice-pills";
import { ShrinkPage } from "./shrink-page";

const shell = vi.hoisted(() => ({ invoke: vi.fn() }));

vi.mock("@tauri-apps/api/core", () => ({ invoke: shell.invoke }));
vi.mock("@tauri-apps/api/event", () => ({ listen: async () => () => {} }));

/** The engine's answers for Shrink, as the boards draw it, with `change`'s over them. Each choice
 * sent is kept, and the others as they were. */
function engine(change: Record<string, unknown> = {}) {
  let choices = CHOICES;
  return fakeEngine({
    "/settings": SETTINGS,
    "/sources": SOURCES,
    "/choices": () => choices,
    "/plan": PLAN,
    "/tree": (_init: RequestInit | undefined, url: URL) =>
      TREES[url.searchParams.get("path") ?? ""] ?? { path: "", children: [] },
    "POST /ticks": SOURCES,
    "POST /ticks/all": SOURCES,
    "POST /ticks/none": SOURCES,
    "POST /ticks/worth": SOURCES,
    "POST /sources": SOURCES,
    "DELETE /sources": SOURCES,
    "PUT /choices": (init: RequestInit | undefined) => {
      choices = { ...choices, ...JSON.parse(String(init?.body)) };
      return choices;
    },
    "POST /jobs": { id: 9 },
    ...change,
  });
}

/** The bodies sent to `method path`, in order. */
function sent(fetch: Mock<typeof globalThis.fetch>, method: string, path: string): unknown[] {
  return fetch.mock.calls
    .filter(([input, init]) => {
      const url = new URL(String(input));
      return (init?.method ?? "GET") === method && `${url.pathname}${url.search}` === path;
    })
    .map(([, init]) => (init?.body ? JSON.parse(String(init.body)) : null));
}

function renderShrink(status: EngineStatus = READY, picked: string[] | null = null) {
  shell.invoke.mockImplementation(async (command: string) => {
    if (command === "engine_status") return status;
    if (command === "pick_folders" || command === "pick_videos") return picked;
    return undefined;
  });
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queries}>
      <EngineProvider>
        <MemoryRouter initialEntries={["/"]}>
          <Routes>
            <Route index element={<ShrinkPage />} />
            <Route path="/setup" element={<p>Setup</p>} />
            <Route path="/jobs" element={<p>The jobs page</p>} />
          </Routes>
        </MemoryRouter>
      </EngineProvider>
    </QueryClientProvider>,
  );
}

/** So many seconds go by, with what's asked every so often asked again. */
async function later(seconds: number) {
  await act(() => vi.advanceTimersByTimeAsync(seconds * 1000));
}

/** Opens a menu as a pointer does (Radix opens on the press, not the click). */
function press(button: HTMLElement) {
  fireEvent.pointerDown(button, { button: 0, ctrlKey: false });
}

describe("ShrinkPage", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"], now: SHRINK_NOW });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    shell.invoke.mockReset();
  });

  it("leads to setup until it's done", async () => {
    engine({ "/settings": { ...SETTINGS, setUp: false } });
    renderShrink();

    expect(await screen.findByText("Setup")).toBeInTheDocument();
  });

  it("shows its layout while the engine answers", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>(() => {})),
    );
    renderShrink();

    expect(await screen.findByRole("status", { name: "Loading Shrink" })).toBeInTheDocument();
  });

  it("says when the engine isn't running, instead of the page", async () => {
    fakeEngine({});
    renderShrink({ state: "failed", message: "It stopped unexpectedly.", details: "" });

    expect(await screen.findByRole("alert")).toHaveTextContent("Tatami's engine isn't running.");
    expect(screen.queryByRole("status", { name: "Loading Shrink" })).not.toBeInTheDocument();
  });

  it("invites the first folders, and adds what's picked", async () => {
    const fetch = engine({ "/sources": NO_SOURCES });
    renderShrink(READY, ["D:\\Videos", "F:\\Phone"]);

    expect(
      await screen.findByRole("heading", { name: "Add the videos to shrink" }),
    ).toBeInTheDocument();
    press(screen.getByRole("button", { name: "Add folders or files" }));
    (await screen.findByRole("menuitem", { name: "Folders…" })).click();

    await waitFor(() =>
      expect(sent(fetch, "POST", "/sources")).toEqual([{ paths: ["D:\\Videos", "F:\\Phone"] }]),
    );
    expect(shell.invoke).toHaveBeenCalledWith("pick_folders", { title: "Add folders to shrink" });
  });

  it("adds nothing when the picker is cancelled", async () => {
    const fetch = engine({ "/sources": NO_SOURCES });
    renderShrink(READY, null);

    press(await screen.findByRole("button", { name: "Add folders or files" }));
    (await screen.findByRole("menuitem", { name: "Videos…" })).click();

    await waitFor(() =>
      expect(shell.invoke).toHaveBeenCalledWith("pick_videos", expect.anything()),
    );
    expect(sent(fetch, "POST", "/sources")).toEqual([]);
  });

  it("shows the tree with its ticks and counts, a folder opening as it's asked", async () => {
    engine();
    renderShrink();

    const videos = await screen.findByRole("checkbox", { name: "D:\\Videos" });
    expect(videos).toHaveAttribute("aria-checked", "mixed");
    expect(videos).toHaveAccessibleDescription("288 of 312 · 2.2 TB");
    expect(screen.getByRole("checkbox", { name: "F:\\Phone" })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    expect(screen.getByRole("checkbox", { name: "F:\\Phone" })).toHaveAccessibleDescription(
      "24 videos · 210 GB",
    );
    // The first root starts open; its folders come as they're asked for.
    const concerts = await screen.findByRole("checkbox", { name: "Concerts" });
    expect(concerts).toHaveAccessibleDescription("39 of 40 · 1.6 TB");

    screen.getByRole("button", { name: "Open Concerts" }).click();
    const concert = await screen.findByRole("checkbox", { name: "Concert 2018.mkv" });
    expect(concert).toHaveAccessibleDescription("H.264 · 1080p · 38.2 GB");
    expect(screen.getByRole("button", { name: "Close Concerts" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(screen.getByText("312 of 336")).toBeInTheDocument();
    expect(screen.getByText("24 already small, left alone")).toBeInTheDocument();
  });

  it("ticks and unticks: a folder for all under it, a video alone, never one left alone", async () => {
    const fetch = engine();
    renderShrink();

    (await screen.findByRole("checkbox", { name: "D:\\Videos" })).click();
    screen.getByRole("checkbox", { name: "F:\\Phone" }).click();
    (await screen.findByRole("button", { name: "Open Concerts" })).click();
    (await screen.findByRole("checkbox", { name: "Concert 2018.mkv" })).click();
    const small = screen.getByRole("checkbox", {
      name: "Concert 2023.mkv, left alone: Already small: it's HEVC.",
    });
    expect(small).toHaveAttribute("aria-disabled", "true");
    expect(within(small).getByText("Already small: it's HEVC")).toBeInTheDocument(); // its tag
    small.click();

    await waitFor(() =>
      expect(sent(fetch, "POST", "/ticks")).toEqual([
        { path: "D:\\Videos", ticked: true }, // part ticked: ticks the rest
        { path: "F:\\Phone", ticked: false },
        { path: "D:\\Videos\\Concerts\\Concert 2018.mkv", ticked: false },
      ]),
    );
  });

  it("says in full, under its name, why a copy couldn't keep a video", async () => {
    engine({
      "/tree": { path: "D:\\Videos", children: LEFT_ALONE },
      "/sources": { ...SOURCES, alreadySmall: 21 },
    });
    renderShrink();

    const beach = await screen.findByRole("checkbox", { name: /^Beach.mkv, left alone/ });
    expect(
      within(beach).getByText(
        "It's an MP4 inside, though it's named .mkv: rename it to .mp4 for Tatami to shrink it.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("24 left alone")).toBeInTheDocument(); // not all are small
  });

  it("ticks all, none, or only what's worth it", async () => {
    const fetch = engine();
    renderShrink();

    (await screen.findByRole("button", { name: "All" })).click();
    screen.getByRole("button", { name: "None" }).click();
    screen.getByRole("button", { name: "Worth it" }).click();

    await waitFor(() => expect(sent(fetch, "POST", "/ticks/worth")).toHaveLength(1));
    expect(sent(fetch, "POST", "/ticks/all")).toHaveLength(1);
    expect(sent(fetch, "POST", "/ticks/none")).toHaveLength(1);
  });

  it("takes a root off the list from its menu", async () => {
    const fetch = engine();
    renderShrink();

    press(await screen.findByRole("button", { name: "More for F:\\Phone" }));
    (await screen.findByRole("menuitem", { name: "Remove" })).click();

    await waitFor(() =>
      expect(sent(fetch, "DELETE", "/sources?path=F%3A%5CPhone")).toHaveLength(1),
    );
  });

  it("says a drive that isn't connected, and doesn't open it", async () => {
    engine({
      "/sources": {
        ...SOURCES,
        roots: [VIDEOS, { ...PHONE, connected: false }],
      } satisfies Sources,
    });
    renderShrink();

    expect(await screen.findByText("Drive not connected")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open F:\\Phone" })).toBeDisabled();
  });

  it("follows a drive that comes back while it's open, under another letter too", async () => {
    vi.useFakeTimers({ now: SHRINK_NOW, shouldAdvanceTime: true });
    let back = false; // F: at first not connected, then there as H:
    const phone = { ...PHONE, path: "H:\\Phone", name: "H:\\Phone" };
    engine({
      "/plan": () => (back ? PLAN : DRIVE_AWAY),
      "/sources": () => ({
        ...SOURCES,
        roots: [VIDEOS, back ? phone : { ...PHONE, connected: false }],
      }),
      "/choices": () => ({ ...CHOICES, to: "folder", folder: back ? "H:\\Small" : "F:\\Small" }),
    });
    renderShrink();
    expect(await screen.findByText("Drive not connected")).toBeInTheDocument();
    expect(await screen.findByText("F:\\Small")).toBeInTheDocument();
    await screen.findByRole("img", { name: "F: isn't connected" });

    back = true;
    await later(4); // the plan is asked every few seconds

    expect(await screen.findByText("H:\\Phone")).toBeInTheDocument();
    expect(screen.queryByText("Drive not connected")).not.toBeInTheDocument();
    expect(await screen.findByText("H:\\Small")).toBeInTheDocument();
  });

  it("asks where the copies go again once what was added is read through", async () => {
    vi.useFakeTimers({ now: SHRINK_NOW, shouldAdvanceTime: true });
    let read = false; // the engine looks for drives with another letter before it reads
    engine({
      "/sources": () => ({ ...SOURCES, reading: !read }),
      "/choices": () => ({ ...CHOICES, to: "folder", folder: read ? "H:\\Small" : "F:\\Small" }),
    });
    renderShrink();
    expect(await screen.findByText("F:\\Small")).toBeInTheDocument();

    read = true;
    await later(1);

    expect(await screen.findByText("H:\\Small")).toBeInTheDocument();
  });

  it("says a folder that isn't on its drive, and doesn't open it", async () => {
    engine({
      "/sources": {
        ...SOURCES,
        roots: [VIDEOS, { ...PHONE, found: false }],
      } satisfies Sources,
    });
    renderShrink();

    expect(await screen.findByText("Folder not found")).toBeInTheDocument();
    expect(screen.queryByText("Drive not connected")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open F:\\Phone" })).toBeDisabled();
  });

  it("keeps the choices: where the copies go, the originals, quality and format", async () => {
    const fetch = engine();
    renderShrink(READY);
    shell.invoke.mockImplementation(async (command: string) =>
      command === "engine_status" ? READY : command === "pick_folder" ? "E:\\Smaller" : undefined,
    );

    (await screen.findByRole("radio", { name: "Keep them 7 days" })).click();
    await waitFor(() => expect(sent(fetch, "PUT", "/choices")).toHaveLength(1));
    screen.getByRole("radio", { name: "Save to a new folder" }).click();
    await waitFor(() => expect(sent(fetch, "PUT", "/choices")).toHaveLength(2));
    (await screen.findByRole("button", { name: "Choose…" })).click();
    await waitFor(() => expect(sent(fetch, "PUT", "/choices")).toHaveLength(3));
    press(screen.getByRole("button", { name: /^Quality/ }));
    (await screen.findByRole("menuitemradio", { name: /^Even closer/ })).click();
    await waitFor(() => expect(sent(fetch, "PUT", "/choices")).toHaveLength(4));

    // Each change and nothing else: the others may have changed since this screen read them.
    expect(sent(fetch, "PUT", "/choices")).toEqual([
      { originals: "keep" },
      { to: "folder" },
      { folder: "E:\\Smaller" },
      { quality: "closer" },
    ]);
  });

  it("keeps only some languages: Windows' own first, then those ticked, never none", async () => {
    const fetch = engine();
    renderShrink();

    const pill = await screen.findByRole("button", { name: /^Sound and subtitles/ });
    expect(pill).toHaveTextContent("Keep all");
    press(pill);
    (await screen.findByRole("menuitemradio", { name: /^Only these languages/ })).click();
    await waitFor(() => expect(sent(fetch, "PUT", "/choices")).toHaveLength(1));
    expect(sent(fetch, "PUT", "/choices")).toEqual([{ languages: ["en"] }]);

    // The menu stays open on the languages the ticked videos have.
    const english = await screen.findByRole("menuitemcheckbox", { name: /^English/ });
    expect(english).toHaveTextContent("296 videos");
    expect(screen.getByRole("menuitemcheckbox", { name: /^No language/ })).toHaveTextContent(
      "Always kept",
    );
    expect(screen.getByRole("menuitemcheckbox", { name: /^No language/ })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    screen.getByRole("menuitemcheckbox", { name: /^Japanese/ }).click();
    await waitFor(() => expect(sent(fetch, "PUT", "/choices")).toHaveLength(2));
    expect(sent(fetch, "PUT", "/choices")[1]).toEqual({ languages: ["en", "jpn"] });
  });

  it("says the languages kept on the pill, and won't take the last one away", async () => {
    const fetch = engine({ "/choices": { ...CHOICES, languages: ["eng"] } });
    renderShrink();

    const pill = await screen.findByRole("button", { name: /^Sound and subtitles/ });
    expect(pill).toHaveTextContent("English");
    press(pill);
    const english = await screen.findByRole("menuitemcheckbox", { name: /^English/ });
    expect(english).toHaveAttribute("aria-checked", "true");
    expect(english).toHaveAttribute("aria-disabled", "true");
    english.click();
    expect(sent(fetch, "PUT", "/choices")).toEqual([]);
    const names = new Map(PLAN.languages.map((each) => [each.code, each.name]));
    expect(pillWords(["eng", "jpn"], names)).toBe("English, Japanese");
    expect(pillWords(["eng", "jpn", "spa"], names)).toBe("English + 2");
    expect(pillWords(["kor"], names)).toBe("KOR");
    expect(pillWords(null, names)).toBe("Keep all");
  });

  it("says what it all comes to, measured on this PC, and when each start would be done", async () => {
    engine();
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent("2.4 TB to 0.9 TB");
    expect(plan).toHaveTextContent("Saves about 1.5 TB · 62%");
    expect(plan).toHaveTextContent("About 29 h of work on this PC");
    expect(plan).toHaveTextContent(
      "Measured from short samples of 24 of the videos, at this PC's own speeds.",
    );
    expect(plan).toHaveTextContent("Nights only · done Fri about 04:10");
    expect(plan).toHaveTextContent("Done Tue about 19:10");
    expect(
      within(plan).getByRole("img", {
        name: "D: is 95% full; this gets back about 1.4 TB, and needs up to 38 GB of its 210 GB free at a time",
      }),
    ).toBeInTheDocument();
    expect(plan).toHaveTextContent(
      "4 TB drive · gets back about 1.4 TB · needs up to 38 GB free at a time",
    );
    expect(screen.getByText("NVIDIA GeForce GTX 1660 Super")).toBeInTheDocument();
  });

  it("says honestly while it's still measuring, and shows no number it hasn't measured", async () => {
    engine({ "/plan": MEASURING });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent("Measuring");
    expect(plan).toHaveTextContent("Trying short samples of the ticked videos");
    expect(plan).not.toHaveTextContent("0.9 TB");
    expect(plan).not.toHaveTextContent("Saves");
    expect(plan).not.toHaveTextContent("of work on this PC");
    // It can start: each video is measured as its job comes to it.
    expect(within(plan).getByRole("button", { name: "Start now" })).toBeEnabled();
    expect(plan).toHaveTextContent("Starts at once");
  });

  it("says when a drive hasn't the room, and won't start till it has", async () => {
    engine({ "/plan": NOT_FITTING });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent(
      "Not enough room on D:. It needs up to 38 GB free at a time, and has 12 GB.",
    );
    expect(plan).toHaveTextContent("Make room on D:, or save the copies to a new folder.");
    expect(within(plan).getByRole("button", { name: "Start now" })).toBeDisabled();
    expect(within(plan).getByRole("button", { name: "Start tonight" })).toBeDisabled();
  });

  it("says a drive isn't connected, rather than that it has no room", async () => {
    engine({ "/plan": DRIVE_AWAY });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(within(plan).getByRole("img", { name: "F: isn't connected" })).toBeInTheDocument();
    expect(plan).toHaveTextContent("F: isn't connected.");
    expect(plan).toHaveTextContent("Connect F:, or untick its videos.");
    expect(plan).not.toHaveTextContent("Not enough room");
    expect(plan).not.toHaveTextContent("0 KB");
    expect(within(plan).getByRole("button", { name: "Start now" })).toBeDisabled();
  });

  it("lets a job start while a drive its originals stay on isn't connected", async () => {
    const [here, away] = DRIVE_AWAY.drives as [Drive, Drive];
    engine({
      "/choices": { ...CHOICES, to: "folder", folder: "D:\\Smaller" },
      "/plan": {
        ...DRIVE_AWAY,
        drives: [here, { ...away, comesBack: 0, needs: 0, fits: true }],
        fits: true,
        problem: null,
      },
    });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent("Not connected · its videos wait till it is");
    expect(within(plan).getByRole("button", { name: "Start tonight" })).toBeEnabled();
  });

  it("offers what would fit when the originals are kept a while", async () => {
    engine({ "/plan": NOT_FITTING, "/choices": { ...CHOICES, originals: "keep" } });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent(
      "Make room on D:, or choose Delete once checked: it needs room for one video at a time.",
    );
  });

  it("says what the engine says stands in the way", async () => {
    engine({
      "/plan": { ...PLAN, problem: "F: isn't connected, so its videos can't be read." },
    });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent("F: isn't connected, so its videos can't be read.");
    expect(within(plan).getByRole("button", { name: "Start now" })).toBeDisabled();
  });

  it("asks for the folder before it starts", async () => {
    engine({
      "/choices": { ...CHOICES, to: "folder", folder: null },
    });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent("Choose the folder the copies go to first.");
    expect(within(plan).getByRole("button", { name: "Start tonight" })).toBeDisabled();
    expect(screen.getByText("No folder chosen yet")).toBeInTheDocument();
  });

  it("says how many ticked videos it's still reading, and no time it doesn't know yet", async () => {
    engine({
      "/plan": {
        ...PLAN,
        reading: 40,
        work: null,
        finishNow: null,
        finishTonight: null,
        giveOrTake: null,
      } satisfies Plan,
    });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent(
      "Reading 40 of the ticked videos: the time shows once they're read.",
    );
    expect(plan).not.toHaveTextContent("of work on this PC");
    expect(plan).toHaveTextContent("Starts at once"); // no finish it would have to take back
    expect(within(plan).getByRole("button", { name: "Start now" })).toBeEnabled();
  });

  it("leaves the ticked videos already in a job out of the numbers, and says so", async () => {
    engine({ "/plan": { ...PLAN, inJobs: 12 } satisfies Plan });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent(
      "12 more ticked videos are waiting in a job already, so they aren't counted here.",
    );
    expect(within(plan).getByRole("button", { name: "Start now" })).toBeEnabled();
  });

  it("won't start a second job of videos that all wait in one already", async () => {
    engine({
      "/plan": { ...PLAN, videos: 0, bytes: 0, drives: [], inJobs: 312 } satisfies Plan,
    });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent("Already in a job");
    expect(plan).toHaveTextContent("The 312 ticked videos are waiting in a job.");
    expect(plan).toHaveTextContent("Every ticked video is waiting in a job already.");
    expect(plan).not.toHaveTextContent("Nothing ticked yet");
    expect(within(plan).getByRole("button", { name: "Start now" })).toBeDisabled();
  });

  it("won't start with nothing ticked, and says so", async () => {
    engine({ "/plan": { ...PLAN, videos: 0, bytes: 0, drives: [] } satisfies Plan });
    renderShrink();

    const plan = await screen.findByRole("region", { name: "What it comes to" });
    expect(plan).toHaveTextContent("Nothing ticked yet");
    expect(plan).toHaveTextContent("Tick the videos to shrink first.");
    expect(within(plan).getByRole("button", { name: "Start now" })).toBeDisabled();
  });

  it("starts a job, then shows Jobs", async () => {
    const fetch = engine();
    renderShrink();

    (await screen.findByRole("button", { name: "Start tonight" })).click();

    expect(await screen.findByText("The jobs page")).toBeInTheDocument();
    expect(sent(fetch, "POST", "/jobs")).toEqual([{ when: "tonight" }]);
  });

  it("says why a job didn't start", async () => {
    engine({
      "POST /jobs": () =>
        Response.json(
          { detail: "F: isn't connected, so its videos can't be read." },
          { status: 409 },
        ),
    });
    renderShrink();

    (await screen.findByRole("button", { name: "Start now" })).click();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Tatami couldn't start the job. F: isn't connected, so its videos can't be read.",
    );
  });
});
