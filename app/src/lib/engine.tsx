import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import {
  createContext,
  type ReactNode,
  use,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

/** The engine as Tatami's shell reports it. Mirrors `EngineStatus` in src-tauri/src/engine.rs. */
export type EngineStatus =
  | { state: "starting" }
  | { state: "ready"; url: string; token: string }
  | { state: "failed"; message: string; details: string };

export type ReadyEngine = Extract<EngineStatus, { state: "ready" }>;

const EngineContext = createContext<EngineStatus>({ state: "starting" });

/** Follows the engine's status: asks the shell once, then listens for changes. */
export function EngineProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<EngineStatus>({ state: "starting" });

  useEffect(() => {
    let heardEvent = false;
    const stopListening = listen<EngineStatus>("engine-status", (event) => {
      heardEvent = true;
      setStatus(event.payload);
    });
    invoke<EngineStatus>("engine_status").then((current) => {
      if (!heardEvent) setStatus(current); // an event is always newer than this answer
    });
    return () => {
      stopListening.then((unlisten) => unlisten());
    };
  }, []);

  return <EngineContext value={status}>{children}</EngineContext>;
}

export function useEngine(): EngineStatus {
  return use(EngineContext);
}

/** Asks the shell to start the engine again, after it failed. */
export function restartEngine(): Promise<void> {
  return invoke("restart_engine");
}

export class EngineError extends Error {}

/** Calls the engine's HTTP API with this launch's token. */
export async function callEngine<T>(
  engine: ReadyEngine,
  path: string,
  init?: RequestInit,
): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Authorization", `Bearer ${engine.token}`);
  let response: Response;
  try {
    response = await fetch(new URL(path, engine.url), { ...init, headers });
  } catch {
    throw new EngineError("Tatami's engine didn't answer.");
  }
  if (!response.ok) {
    throw new EngineError(
      (await problemIn(response)) ??
        `The engine answered ${response.status} to ${init?.method ?? "GET"} ${path}.`,
    );
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** The sentence the engine sends with a refusal (FastAPI's `detail`), if it sent one. */
async function problemIn(response: Response): Promise<string | null> {
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") {
      return body.detail;
    }
  } catch {
    // not JSON: fall back to the status
  }
  return null;
}

function engineKey(engine: EngineStatus, path: string) {
  return ["engine", engine.state === "ready" ? engine.url : null, path];
}

/**
 * A query for one engine endpoint. It waits until the engine is ready (and `enabled`). `poll`
 * asks again every that many milliseconds while it returns a number for the latest answer (a
 * download in progress). `inBackground` keeps it asking while the window is minimised or in the
 * tray, for what's shown outside the window too (a job's progress on the taskbar button).
 */
export function useEngineQuery<T>(
  path: string,
  poll?: (data: T | undefined) => number | false,
  enabled = true,
  inBackground = false,
) {
  const engine = useEngine();
  return useQuery({
    queryKey: engineKey(engine, path),
    queryFn: () => {
      if (engine.state !== "ready") throw new EngineError("The engine isn't ready yet.");
      return callEngine<T>(engine, path);
    },
    enabled: engine.state === "ready" && enabled,
    refetchInterval: poll ? (query) => poll(query.state.data) : false,
    refetchIntervalInBackground: inBackground,
  });
}

/**
 * Asks the engine again for what these paths' queries show, so screens catch up with a change.
 * A path covers everything under it: "/backups" also refreshes "/backups?all" and "/backups/3".
 */
function useRefresh() {
  const engine = useEngine();
  const queries = useQueryClient();
  return useCallback(
    (paths: string[]) => {
      const url = engine.state === "ready" ? engine.url : null;
      return queries.invalidateQueries({
        predicate: ({ queryKey: [scope, address, asked] }) =>
          scope === "engine" &&
          address === url &&
          typeof asked === "string" &&
          paths.some(
            (path) =>
              asked === path || asked.startsWith(`${path}?`) || asked.startsWith(`${path}/`),
          ),
      });
    },
    [engine, queries],
  );
}

/**
 * A change sent to the engine: `send(path, body?)` posts it, then refreshes the queries for
 * `refreshes` so the screen shows the result.
 */
export function useEngineAction<T>(
  refreshes: string[],
  method: "POST" | "PUT" | "DELETE" = "POST",
) {
  const engine = useEngine();
  const refresh = useRefresh();
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) => {
      if (engine.state !== "ready") throw new EngineError("The engine isn't ready yet.");
      const init: RequestInit = { method };
      if (body !== undefined) {
        init.body = JSON.stringify(body);
        init.headers = { "Content-Type": "application/json" };
      }
      return callEngine<T>(engine, path, init);
    },
    onSettled: () => refresh(refreshes),
  });
}

/** What the engine changes by itself: a nightly backup made, a download finished. */
const CHANGED_ON_ITS_OWN = ["/backups", "/data", "/tools"];

/** Asks again for what the engine may have changed by itself, once it tells of something. */
export function useEngineChanged(): () => void {
  const refresh = useRefresh();
  return useCallback(() => void refresh(CHANGED_ON_ITS_OWN), [refresh]);
}

// The engine's API. These types mirror engine/openapi.json: change both together.

export interface Health {
  status: "ok";
  version: string;
  dataDir: string;
  schemaVersion: number;
}

export const useHealth = () => useEngineQuery<Health>("/health");

/** Tatami's records are damaged (tatami.db won't open): what's wrong, and the newest backup that opens. */
export interface Damage {
  /** In SQLite's words: "file is not a database". */
  problem: string;
  /** The disk couldn't read them (a drive away a moment): trying again may be all it needs. */
  badRead: boolean;
  /** The backup's name ("tatami 2026-11-22 0300.db"), or null when none opens. */
  backup: string | null;
  /** When it was made, local time. */
  made: string | null;
}

/** Whether Tatami's records are damaged; null while they're fine. */
export const useRecords = () => useEngineQuery<Damage | null>("/records");
/**
 * The way back from damaged records: `/records/restore` (the newest backup that opens) or
 * `/records/new`. The app starts the engine again right after (`restartEngine`).
 */
export const useRecordsAction = () => useEngineAction<void>([]);

export type ToolState = "missing" | "downloading" | "unpacking" | "ready" | "failed";

/** Something Tatami downloads to work with, such as ffmpeg (engine/src/tatami/downloads.json). */
export interface Tool {
  id: string;
  name: string;
  version: string;
  purpose: string;
  licence: string;
  size: number;
  /** Fetched on the setup's Tools step, or the first time the owner asks for what needs it. */
  when: "setup" | "asked";
  state: ToolState;
  done: number;
  problem: string | null;
}

const busy = (state: ToolState) => state === "downloading" || state === "unpacking";

/** Tatami's tools, asked again every second while one is downloading. */
export const useTools = () =>
  useEngineQuery<Tool[]>("/tools", (tools) =>
    tools?.some((tool) => busy(tool.state)) ? 1000 : false,
  );

/** Starts downloading a tool: `download.mutate({ path: "/tools/ffmpeg/download" })`. */
export const useDownloadTool = () => useEngineAction<Tool>(["/tools"]);

/** Tatami's preferences, chosen during setup and changed later in Settings: what holds for the
 * whole PC, and what every job starts with (Shrink can change those for a job). */
export interface Settings {
  /** The first-run steps are done. */
  setUp: boolean;
  /** What does the work: the graphics card, or the processor (which makes AV1, more slowly). */
  worker: "card" | "processor";
  /** The hours Start tonight may work in, "23:00" to "07:00". */
  nightStart: string;
  nightEnd: string;
  /** The PC stays awake till the night ends. */
  keepAwake: boolean;
  /** Other programs come first. */
  lowPriority: boolean;
  /** The least saving worth it, a percent: a video that would save less is left alone. */
  leastSaving: number;
  /** What Replace the originals starts with: keep them 7 days, or delete each once checked. */
  originals: "keep" | "delete";
  /** How close a copy looks: the same (the default), even closer, or smaller. */
  quality: "same" | "closer" | "smaller";
  /** HEVC, or Smallest (AV1). */
  format: "hevc" | "av1";
  /** Whisper names the sound tracks that don't say their language, for Only these languages:
   * downloaded once this is on. */
  nameLanguages: boolean;
  /** Told when a job ends, or stops and needs the owner. */
  notifications: boolean;
  /** Finished jobs' records are forgotten each day once they're this many days old; null keeps
   * them till they're cleared. */
  historyDays: 7 | 30 | 90 | null;
}

export const useSettings = () => useEngineQuery<Settings>("/settings");

/**
 * Changes some of the preferences: `change({ keepAwake: false })`. The change shows at once, and
 * the engine keeps all of them (PUT /settings takes the whole set), one change after another, so
 * a quick second change never undoes the first. Should the engine not keep it, what it keeps is
 * shown again, and `error` says why.
 */
export function useChangeSettings() {
  const engine = useEngine();
  const queries = useQueryClient();
  const refresh = useRefresh();
  const key = engineKey(engine, "/settings");
  const keep = useMutation({
    // One at a time, in the order they're made: each carries every change before it.
    scope: { id: "settings" },
    mutationFn: (settings: Settings) => {
      if (engine.state !== "ready") throw new EngineError("The engine isn't ready yet.");
      return callEngine<Settings>(engine, "/settings", {
        method: "PUT",
        body: JSON.stringify(settings),
        headers: { "Content-Type": "application/json" },
      });
    },
    onSettled: () => {
      // The last change to end asks for what the engine kept: one between would show a change
      // still on its way as undone. What does the work changes which encoders this PC uses.
      if (queries.isMutating({ predicate: (each) => each.options.scope?.id === "settings" }) <= 1)
        void refresh(["/settings", "/pc"]);
    },
  });
  const change = useCallback(
    (wanted: Partial<Settings>, options?: { onSuccess?: () => void }) => {
      const now = queries.getQueryData<Settings>(key);
      if (!now) return;
      const next = { ...now, ...wanted };
      queries.setQueryData(key, next);
      keep.mutate(next, { onSuccess: options?.onSuccess });
    },
    [queries, key, keep],
  );
  return { change, isPending: keep.isPending, error: keep.error };
}

/** A graphics card, or the processor's own graphics. */
export interface PcCard {
  /** As Windows names it: "NVIDIA GeForce GTX 1660 SUPER". */
  name: string;
  maker: "nvidia" | "amd" | "intel" | "other";
  /** Bytes of its own; null when Windows doesn't say. */
  memory: number | null;
  /** The processor's graphics, sharing the PC's memory. */
  integrated: boolean;
  /** Its driver's version, as its maker writes it: "621.47". */
  driver: string | null;
}

/** One of the encoders Tatami knows, as tried on this PC. */
export interface Encoder {
  /** ffmpeg's name for it: "hevc_nvenc", "libsvtav1". */
  name: string;
  /** As people know it: "NVIDIA's encoder (NVENC)". */
  label: string;
  format: "hevc" | "av1";
  place: "card" | "processor";
  /** It started here; null before this PC is checked. */
  works: boolean | null;
  /** What it said when it didn't start. */
  problem: string | null;
  /** It keeps HDR10's details; null when that couldn't be tried. */
  hdr10: boolean | null;
  /** Frames a second making 1080p; null till it's timed. */
  fps: number | null;
  /** Times real time, for 1080p at 24 frames a second. */
  realtime: number | null;
  /** Seconds an hour of 1080p takes here; null till it's timed. */
  hourOf1080p: number | null;
  /** The videos its time is measured on: 0 while it's still the check's guess. */
  measuredOn: number;
}

/** A check of this PC under way: trying each encoder, then timing what works. */
export interface PcChecking {
  step: "encoders" | "timing";
  done: number;
  total: number;
}

/** This PC, as Setup's last step and Settings › This PC show it. */
export interface Pc {
  card: PcCard | null;
  processor: string | null;
  cores: number | null;
  /** Bytes installed. */
  memory: number | null;
  /** When it was last checked, and timed; null before. */
  checkedAt: string | null;
  timedAt: string | null;
  /** A check is under way, and times what works too (a check while a job has the card only
   * tries). */
  testing: boolean;
  timing: boolean;
  checking: PcChecking | null;
  /** In the order they're tried: the best card's maker's first, SVT-AV1 on the processor last. */
  encoders: Encoder[];
  /** The encoder each format uses here; HEVC's is null without one on a card, or when the
   * processor was chosen: AV1 is then what's made. */
  chosen: { hevc: string | null; av1: string | null };
  decodeFps: number | null;
  vmafFps: number | null;
}

/** This PC, asked again every second while a check of it is under way. */
export const usePc = () => useEngineQuery<Pc>("/pc", (pc) => (pc?.testing ? 1000 : false));
/** Tests this PC again, in the background: `test.mutate({ path: "/pc/test" })`. */
export const useTestPc = () => useEngineAction<Pc>(["/pc"]);

/** How big each part of Tatami's data is (Settings > Your data). */
export interface DataSizes {
  /** The data folder. */
  folder: string;
  database: number;
  cache: number;
  logs: number;
  backups: number;
  tools: number;
}

export const useDataSizes = () => useEngineQuery<DataSizes>("/data");
/** Writes the export zip: `exporting.mutate({ path: "/export", body: { folder } })`. */
export const useExport = () => useEngineAction<{ path: string; size: number }>(["/data"]);

/** A backup of Tatami's records, made each night (Settings > Your data). */
export interface Backup {
  /** "tatami 2026-11-22 0300.db" */
  name: string;
  /** Local time, to the minute: "2026-11-22T03:00". */
  made: string;
  size: number;
  /** Made just before another backup was restored. */
  beforeRestoring: boolean;
  /** The database an imported export held. */
  fromExport: boolean;
  /** Made when the owner asked ("Back up now"); kept apart from the nightly ones. */
  byHand: boolean;
}

export interface Backups {
  /** Newest first. */
  backups: Backup[];
  /** How the last restore went. */
  restored: { name: string; at: string; problem: string | null } | null;
}

export const useBackups = () => useEngineQuery<Backups>("/backups");
/** Makes a backup now: `backUp.mutate({ path: "/backups" })`. */
export const useBackUp = () => useEngineAction<Backup>(["/backups", "/data"]);
/**
 * Asks for a backup to be restored as the engine starts again, which the caller asks the shell
 * for next: `restore.mutate({ path: "/backups/<name>/restore" })`.
 */
export const useRestoreBackup = () => useEngineAction<void>([]);
/**
 * Asks for an export's records to be put in place as the engine starts again, the way a backup
 * is restored: `importing.mutate({ path: "/backups/import", body: { path } })`.
 */
export const useImportExport = () => useEngineAction<void>([]);

// ─── Shrinking and jobs ──────────────────────────────────────────────────────────────────────
// Shrink's choices, its tree of what was added, the plan and Jobs, mirroring the engine's jobs
// API (docs/architecture.md, "The engine's API"). Kept together here, apart from the rest.

/** Shrink's choices for the next job: they start from Settings › Shrinking's, and the engine keeps
 * them between sessions. */
export interface Choices {
  to: "replace" | "folder";
  /** With "replace": kept 7 days, or deleted once its copy is checked. */
  originals: "keep" | "delete";
  /** With "folder": where the copies go. */
  folder: string | null;
  quality: "same" | "closer" | "smaller";
  /** The processor (Settings › worker) always makes AV1. */
  format: "hevc" | "av1";
  /** Sound and subtitles: the languages Only these languages keeps ("eng", "jpn"); null keeps
   * every track. */
  languages: string[] | null;
}

export const useChoices = () => useEngineQuery<Choices>("/choices");
/** Keeps the choices sent, and leaves the others as they're kept:
 * `save.mutate({ path: "/choices", body: { quality: "closer" } })`. */
export const useSaveChoices = () => useEngineAction<Choices>(["/choices", "/plan"], "PUT");

/** A folder under Shrink's From: a root (its name its whole path, "D:\Videos") or one inside. */
export interface FolderNode {
  kind: "folder";
  path: string;
  name: string;
  /** Every video under it, and their size. */
  videos: number;
  bytes: number;
  ticked: number;
  tickedBytes: number;
  tick: "all" | "some" | "none";
  /** False while its drive isn't there. */
  connected: boolean;
  /** False while its drive is there but the folder added (it, or the one it's under) isn't on
   * it: the letter may hold another disk now, or the folder was moved or renamed. */
  found: boolean;
  reading: boolean;
}

/** A video under Shrink's From. */
export interface VideoNode {
  kind: "video";
  path: string;
  name: string;
  bytes: number;
  /** "H.264 · 1080p", null until it's been read. */
  label: string | null;
  state: "worth" | "small" | "left" | "shrunk" | "unknown";
  /** With small, left or shrunk: "Already small: it's HEVC.", or a sentence. */
  reason: string | null;
  ticked: boolean;
}

export type SourceNode = FolderNode | VideoNode;

/** The folders and videos added to Shrink, and what's ticked of them. */
export interface Sources {
  /** Each root as a node, in the order added. */
  roots: SourceNode[];
  /** Every video under the roots. */
  videos: number;
  ticked: number;
  tickedBytes: number;
  /** Videos not worth it: "24 already small, left alone". */
  leftAlone: number;
  /** Of those, the small ones: as they are, or shrunk by Tatami. The rest can't be shrunk as they
   * are, or wouldn't save enough. */
  alreadySmall: number;
  /** Still walking or reading the videos in the background. */
  reading: boolean;
}

/** What's in a folder: folders first, then videos, each by name. */
export interface Tree {
  path: string;
  children: SourceNode[];
}

/** What Shrink's From changes: its counts, its open folders and the plan. */
const SOURCES_CHANGE = ["/sources", "/tree", "/plan"];

/** What's been added, asked again every second while the engine reads it. */
export const useSources = () =>
  useEngineQuery<Sources>("/sources", (sources) => (sources?.reading ? 1000 : false));
/** What's in a folder, asked once it's opened, and every second while the engine reads it. */
export const useTree = (path: string, reading: boolean) =>
  useEngineQuery<Tree>(`/tree?path=${encodeURIComponent(path)}`, () => (reading ? 1000 : false));
/**
 * Adds, ticks or unticks: `change.mutate({ path: "/sources", body: { paths } })`,
 * `{ path: "/ticks", body: { path, ticked } }`, or `/ticks/all`, `/ticks/none`, `/ticks/worth`.
 */
export const useSourcesChange = () => useEngineAction<Sources>(SOURCES_CHANGE);
/** Takes a root off the list, its ticks with it: `remove.mutate({ path: "/sources?path=…" })`. */
export const useRemoveSource = () => useEngineAction<Sources>(SOURCES_CHANGE, "DELETE");

/**
 * Once the engine has read what was added through, the open folders and the plan are asked again:
 * the last of them may have been answered while it was still reading. And the choices: it looks
 * for the drives before it reads, and the one copies go to may have another letter.
 */
export function useAfterReading(reading: boolean | undefined) {
  const refresh = useRefresh();
  const was = useRef(reading);
  useEffect(() => {
    if (was.current && reading === false) void refresh(["/tree", "/plan", "/choices"]);
    was.current = reading;
  }, [reading, refresh]);
}

/**
 * Once a drive that Shrink waited for is there, or one has gone, what was added is asked again,
 * and where the copies go: a drive can come back under another letter. The plan, asked every few
 * seconds, says what isn't there (`away`).
 */
export function useAfterDrives(away: string[] | undefined) {
  const refresh = useRefresh();
  const now = away?.join("\n");
  const was = useRef(now);
  useEffect(() => {
    if (was.current !== undefined && now !== undefined && now !== was.current) {
      void refresh(["/sources", "/tree", "/choices"]);
    }
    was.current = now;
  }, [now, refresh]);
}

/** A drive a job touches, and the room it needs there. */
export interface Drive {
  /** "D:" */
  drive: string;
  size: number;
  free: number;
  /** What shrinking gives back on it. */
  comesBack: number;
  /** Replacing: the most it needs free at a time. Saving to a folder: what the copies take there. */
  needs: number;
  fits: boolean;
}

/** The numbers under Shrink: what the ticks and choices come to, as measured so far. */
export interface Plan {
  /** The ticked videos a job started now would take, and their size now. */
  videos: number;
  /** How many of them Tatami has yet to read: till it has, there's no `work` and no finish. */
  reading: number;
  /** The ticked videos left out of the numbers: they wait in a job already. */
  inJobs: number;
  bytes: number;
  /** The size after, predicted: null till anything is measured. */
  after: number | null;
  saves: number | null;
  savesPercent: number | null;
  /** Seconds of work on this PC, every step of every video. */
  work: number | null;
  /** Videos measured from short samples. */
  measured: number;
  /** The background search is still going. */
  measuring: boolean;
  /** The speeds are still the PC check's: no video has been timed yet. */
  guess: boolean;
  encoder: { name: string; label: string; place: "card" | "processor" } | null;
  drives: Drive[];
  /** What Shrink waits for: each folder or video added that isn't there now (its drive isn't
   * connected, or it's gone from it), and the folder copies go to when its drive isn't. */
  away: string[];
  /** When Start tonight would be done (nights only), and Start now. */
  finishTonight: string | null;
  finishNow: string | null;
  /** Seconds either way. */
  giveOrTake: number | null;
  fits: boolean;
  /** In plain words, when it doesn't fit or can't start. */
  problem: string | null;
  /** The languages the ticked videos' sound and subtitles are in, the most first, and "No
   * language" last (its code null), each with how many of those videos have it. */
  languages: Spoken[];
}

/** A language the ticked videos are heard or read in. */
export interface Spoken {
  /** ISO 639-2, as Tatami keeps it ("eng"); null for tracks that don't say. */
  code: string | null;
  /** "English", "No language". */
  name: string;
  videos: number;
}

/** The plan, asked every second while the engine measures, and every few otherwise: it's cheap,
 * and its finishes move with the clock. */
export const usePlan = () =>
  useEngineQuery<Plan>("/plan", (plan) => (plan?.measuring ? 1000 : 4000));

/** A job, as Jobs lists it. */
export interface JobSummary {
  id: number;
  /** Its roots: "D:\Videos, F:\Phone". */
  title: string;
  to: "replace" | "folder";
  originals: "keep" | "delete";
  folder: string | null;
  when: "now" | "tonight";
  state: "waiting" | "running" | "paused" | "done" | "cancelled";
  videos: number;
  /** Its waiting videos Tatami has yet to read: their time isn't in `work` till it has, so
   * there's no `finish` meanwhile, for it or the jobs behind it. */
  reading: number;
  done: number;
  leftAlone: number;
  failed: number;
  bytesBefore: number;
  /** Done: what it came to. Waiting or running: predicted. */
  bytesAfter: number | null;
  /** Seconds, every step. */
  work: number;
  workLeft: number;
  /** When it'll be done, on the clock. */
  finish: string | null;
  giveOrTake: number | null;
  createdAt: string;
  startedAt: string | null;
  endedAt: string | null;
  /** It ended once the video it was on was done, as asked, with the rest not started. */
  endedEarly: boolean;
  /** The video a job in line ends after, by name, when asked to: `workLeft` and `finish` are
   * that video's alone, as no other of its videos will be started. */
  endsAfter: string | null;
}

export type FileStep = "measuring" | "shrinking" | "checking" | "swapping";

/** The video a job is working on. */
export interface FileNow {
  id: number;
  path: string;
  name: string;
  bytes: number;
  /** Predicted. */
  after: number | null;
  step: FileStep;
  /** The four, in order: took, or will take. */
  steps: { step: FileStep; state: "done" | "now" | "next"; seconds: number | null }[];
  /** 0 to 1 within the step: frames done of its frames, as ffmpeg reports them. */
  progress: number;
  /** Times real time: "9.1× real time". */
  speed: number | null;
  /** "piece 31 of 52" */
  piece: number;
  pieces: number;
  /** Seconds left for this video. */
  left: number | null;
}

/** One video along a night: where it starts and how long it takes, in seconds after the night's
 * start (Settings' night hours). */
export interface Block {
  start: number;
  /** Done: as it took. Planned: as estimated. */
  length: number;
  kind: "done" | "now" | "planned";
  /** With now: 0 to 1. */
  done: number | null;
  fileId: number | null;
}

/** A night of a job's, past or planned. */
export interface Night {
  /** The evening it starts: "2026-12-21". */
  date: string;
  /** "Mon night" */
  label: string;
  /** "96 videos done", "01:34 · 32 done", "84 planned", "ends Fri 04:10" */
  note: string;
  now: boolean;
  /** In time order along the night. */
  blocks: Block[];
}

/** The job running (or paused, or waiting for its night). */
export interface JobNow extends JobSummary {
  /** 0 to 1, by work, never by videos. */
  progress: number;
  /** The time left is still a guess. */
  guess: boolean;
  /** Why the finish moved: "Paused for 20 min". */
  why: string | null;
  /** "said 8 h 00, took 7 h 52", in seconds. */
  lastNight: { said: number; took: number } | null;
  /** "the night (23:00)", "room on D:", "F: to be connected", "F:\Phone to be there" */
  waitingFor: string | null;
  file: FileNow | null;
  /** A tonight job's nights, past and planned; none for "now". */
  nights: Night[];
}

/** What's running, what's next and what's done. */
export interface Jobs {
  /** Bytes saved by every job, done and running. */
  savedSoFar: number;
  now: JobNow | null;
  /** Waiting, in the order they'll run. */
  next: JobSummary[];
  /** Newest day first; day "2026-12-20". */
  done: { day: string; jobs: JobSummary[] }[];
  /** The job Run now put the job now in place of, while it still waits next: Swap back's. */
  swappedFrom: number | null;
}

/**
 * The jobs, asked every second while one runs or is about to, every 2 seconds while a job's
 * videos are still being read (its numbers fill in as they are), and every 10 seconds otherwise,
 * minimised or in the tray too: the rail's badge, the taskbar button and the tray follow them.
 */
export const useJobs = () => useEngineQuery<Jobs>("/jobs", jobsPoll, true, true);

export function jobsPoll(jobs: Jobs | undefined): number {
  const now = jobs?.now;
  // Running, or waiting for nothing: it starts any moment (after Start now, or Run now).
  if (now && now.state !== "paused" && !now.waitingFor) return 1000;
  if (now && [now, ...(jobs?.next ?? [])].some((job) => job.reading > 0)) return 2000;
  return 10_000;
}

/** How often Jobs asks the engine to look at the folders of the jobs in line again. */
const LOOK_EVERY = 60_000;

/**
 * While Jobs is on screen, asks the engine to look at the folders of the jobs in line again, now
 * and every minute: videos added since join the job that ticked their folder whole, and ones
 * moved, renamed or deleted leave it. The engine reads nothing when no job is in line.
 */
export function useLookAtJobs() {
  const engine = useEngine();
  const url = engine.state === "ready" ? engine.url : null;
  const token = engine.state === "ready" ? engine.token : null;
  useEffect(() => {
    if (url === null || token === null) return;
    const look = () => {
      if (document.visibilityState !== "visible") return;
      // Nothing to show if it fails: the jobs are asked again anyway.
      callEngine<void>({ state: "ready", url, token }, "/jobs/look", { method: "POST" }).catch(
        () => undefined,
      );
    };
    look();
    const timer = window.setInterval(look, LOOK_EVERY);
    return () => window.clearInterval(timer);
  }, [url, token]);
}
/** Starts a job from the ticks and choices: `start.mutate({ path: "/jobs", body: { when } })`. */
export const useStartJob = () => useEngineAction<JobSummary>(["/jobs", "/sources", "/plan"]);
/** Pauses, resumes, cancels or runs a job again: `act.mutate({ path: "/jobs/7/pause" })`; sets
 * it to end after the video it's on (`{ path: "/jobs/7/end-after", body: { file: 129 } }`) or
 * takes that back ("/jobs/7/keep-going"); and starts the job now that waits for its night, or
 * runs one in place of the job now ("/jobs/7/run-now"). */
export const useJobAction = () => useEngineAction<JobSummary>(["/jobs", "/sources", "/plan"]);
/** Forgets finished jobs' records, keeping the last day's, week's or month's, or none:
 * `clear.mutate({ path: "/jobs/clear", body: { keep: "week" } })`. Videos never change. */
export const useClearJobs = () => useEngineAction<{ forgotten: number }>(["/jobs"]);

/** A video of a job's, as its list shows it. */
export interface FileRow {
  id: number;
  path: string;
  name: string;
  state:
    | "waiting"
    | "measuring"
    | "shrinking"
    | "checking"
    | "swapping"
    | "done"
    | "left"
    | "failed"
    | "putBack";
  /** Left alone or failed, in a sentence. */
  reason: string | null;
  bytesBefore: number;
  bytesAfter: number | null;
  /** How it scored (out of 100), and its worst second. */
  quality: number | null;
  worst: number | null;
  /** Seconds: what was said, and what it took. */
  estimate: number | null;
  took: number | null;
}

export interface JobDetail extends JobSummary {
  files: FileRow[];
}

/** A job and its videos, asked again every couple of seconds while it runs, and every 5 while
 * it waits or is paused: its turn may come, and its videos follow their folders meanwhile. */
export const useJob = (id: number | null) =>
  useEngineQuery<JobDetail>(`/jobs/${id}`, jobPoll, id !== null);

export function jobPoll(job: JobDetail | undefined): number | false {
  if (job?.state === "running") return 2000;
  return job?.state === "waiting" || job?.state === "paused" ? 5000 : false;
}

/** A finished video's card. */
export interface FileCard {
  id: number;
  jobId: number;
  path: string;
  /** "Concert 2015.mkv", "G:\Recordings" */
  name: string;
  folder: string;
  shrunkAt: string;
  /** "H.264", "HEVC" */
  before: { codec: string; bytes: number };
  after: { codec: string; bytes: number };
  /** Out of 100: how it scored, and its worst moment. */
  quality: number;
  worst: number;
  target: "same" | "closer" | "smaller";
  saved: number;
  savedPercent: number;
  /** Seconds. */
  duration: number;
  tracks: { sound: number; subtitles: number; chapters: boolean; attachments: number };
  /** What Only these languages left out of the copy: null when it kept every track. With
   * `everySound`, none of its sound was in a chosen language, so all of it was kept. */
  leftOut: { sound: number; subtitles: number; languages: string[]; everySound: boolean } | null;
  checks: { length: boolean; tracks: boolean; playsToEnd: boolean; nameAndDates: boolean };
  /** The extra layer the copy kept on every frame: "Dolby Vision", "HDR10+", or both. */
  layers: string | null;
  /** Seconds: the worst moment, where the compare opens. */
  moment: number;
  /** The original is still there to show. */
  canCompare: boolean;
  /** The day the kept original goes: null once it's deleted, or when the copy went to a folder. */
  keptUntil: string | null;
  canPutBack: boolean;
  /** The original is still kept, on a drive that isn't connected now: not deleted, and not to
   * be put back till the drive is there. */
  keptAway: boolean;
}

export const useFileCard = (jobId: number, fileId: number) =>
  useEngineQuery<FileCard>(`/jobs/${jobId}/files/${fileId}`);
/** Puts the original back: `putBack.mutate({ path: "/jobs/7/files/12/put-back" })`. */
export const usePutBack = () => useEngineAction<FileCard>(["/jobs", "/sources", "/plan"]);

/** The night's hours, from Settings › Shrinking: when a tonight job may run ("23:00", "07:00"). */
export interface NightHours {
  nightStart: string;
  nightEnd: string;
}

/** The night's hours, as Settings keeps them; Settings' own until it says (23:00 to 07:00). */
export function useNightHours(): NightHours {
  const settings = useEngineQuery<Partial<NightHours>>("/settings").data;
  return {
    nightStart: settings?.nightStart ?? "23:00",
    nightEnd: settings?.nightEnd ?? "07:00",
  };
}

/**
 * A picture the engine serves (a frame for a video's card), as an address the page can show (an
 * object URL), or why it can't: fetched with this launch's token, since the engine answers nothing
 * without it, and let go once it's no longer shown. A null `path` asks for nothing.
 */
export function useEngineImage(path: string | null): {
  address: string | null;
  problem: string | null;
} {
  const engine = useEngine();
  const [shown, setShown] = useState<{
    path: string;
    address: string | null;
    problem: string | null;
  } | null>(null);
  useEffect(() => {
    if (path === null || engine.state !== "ready") return;
    let address: string | null = null;
    let cancelled = false;
    const stop = new AbortController();
    fetch(new URL(path, engine.url), {
      headers: { Authorization: `Bearer ${engine.token}` },
      signal: stop.signal,
    })
      .then(async (response) => {
        if (cancelled) return;
        if (!response.ok) {
          const problem = (await problemIn(response)) ?? "Tatami couldn't make this frame.";
          if (!cancelled) setShown({ path, address: null, problem });
          return;
        }
        const blob = await response.blob();
        if (cancelled) return;
        address = URL.createObjectURL(blob);
        setShown({ path, address, problem: null });
      })
      .catch(() => {
        if (!cancelled)
          setShown({ path, address: null, problem: "Tatami's engine didn't answer." });
      });
    return () => {
      cancelled = true;
      stop.abort();
      if (address) URL.revokeObjectURL(address);
    };
  }, [engine, path]);
  if (shown === null || shown.path !== path) return { address: null, problem: null };
  return { address: shown.address, problem: shown.problem };
}
