import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { createContext, type ReactNode, use, useCallback, useEffect, useState } from "react";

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
 * download in progress).
 */
export function useEngineQuery<T>(
  path: string,
  poll?: (data: T | undefined) => number | false,
  enabled = true,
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
  /** Told when a job ends, or stops and needs the owner. */
  notifications: boolean;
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
