import { Info } from "lucide-react";
import { Navigate, NavLink, useParams } from "react-router";
import { EngineProblem } from "@/components/engine-problem";
import { Problem } from "@/components/problem";
import { ThemePicker } from "@/components/theme-picker";
import { Toggle } from "@/components/toggle";
import { Button } from "@/components/ui/button";
import { Segmented } from "@/components/ui/segmented";
import { type DataSizes, useDataSizes, useHealth } from "@/lib/engine";
import { size } from "@/lib/format";
import { openDownloadsPage } from "@/lib/links";
import { LOOKS, useLook, useSetLook } from "@/lib/look";
import {
  useKeepInTray,
  useSetKeepInTray,
  useSetStartWithWindows,
  useStartWithWindows,
} from "@/lib/startup";
import { startingTheme, useSetTheme, useTheme } from "@/lib/theme";
import { updateStatus, useInstallUpdate, useReadyUpdate } from "@/lib/updates";
import { cn } from "@/lib/utils";
import { AboutPanel } from "./about-panel";
import { BackupsPanel } from "./backups-panel";
import { ExportPanel } from "./export-panel";
import { Panel, ROW } from "./panel";
import { WhereItLives } from "./where-it-lives";

const SECTIONS = [
  { key: "general", label: "General" },
  { key: "data", label: "Your data" },
  { key: "updates", label: "Updates" },
  { key: "about", label: "About" },
] as const;

type Section = (typeof SECTIONS)[number]["key"];

/** Settings: how Tatami looks and starts, Tatami's data, updates and what Tatami is made of.
 * Its sections are listed beside them, as the boards draw Settings. */
export function SettingsPage() {
  const { section } = useParams();
  const known = SECTIONS.find((each) => each.key === section);
  if (!known) return <Navigate to="/settings/general" replace />;
  return (
    <>
      <h1 className="page-top type-title animate-fade-up">Settings</h1>
      <div className="@container mt-0.5 flex flex-wrap items-start gap-7">
        {/* Beside the sections (not above them), it stays put while they scroll: under the
            page's title (22 px, the title's 29.9 px and the 18 px gap). */}
        <nav
          aria-label="Settings"
          className="flex flex-[0_1_176px] animate-fade-up flex-col gap-1 @min-[800px]:sticky @min-[800px]:top-[69.9px]"
        >
          {SECTIONS.map(({ key, label }) => (
            <NavLink
              key={key}
              to={`/settings/${key}`}
              className={({ isActive }) =>
                cn(
                  "press flex min-h-10 items-center justify-between rounded-card px-3.5 font-bold text-14",
                  isActive ? "bg-accent-soft text-accent-fg" : "text-soft",
                )
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="flex min-w-0 flex-[999_1_560px] flex-col gap-3.5">
          <Content section={known.key} />
        </div>
      </div>
    </>
  );
}

function Content({ section }: { section: Section }) {
  switch (section) {
    case "general":
      return <General />;
    case "data":
      return <YourData />;
    case "updates":
      return <Updates />;
    case "about":
      return <AboutPanel />;
  }
}

function General() {
  const start = useStartWithWindows();
  const change = useSetStartWithWindows();
  const keep = useKeepInTray();
  const changeKeep = useSetKeepInTray();
  const look = useLook();
  const changeLook = useSetLook();
  const theme = useTheme();
  const changeTheme = useSetTheme();
  // The theme picked shows as chosen at once, and goes back should the shell not keep it.
  const chosen =
    (changeTheme.isPending ? changeTheme.variables : undefined) ?? theme.data ?? startingTheme();
  const problem =
    changeTheme.error ??
    theme.error ??
    change.error ??
    start.error ??
    changeKeep.error ??
    keep.error ??
    changeLook.error ??
    look.error;
  return (
    <Panel title="General">
      <ThemePicker value={chosen} onChange={(picked) => changeTheme.mutate(picked)} />
      <div className={cn(ROW, "flex flex-wrap items-center justify-between gap-x-6 gap-y-3")}>
        <span className="flex min-w-0 flex-[1_1_240px] flex-col gap-px">
          <span className="font-semibold">Light or dark</span>
          <span className="text-12.5 text-muted">Same as Windows changes when Windows does.</span>
        </span>
        <Segmented
          label="Light or dark"
          value={look.data ?? "windows"}
          options={LOOKS}
          onChange={(picked) => changeLook.mutate(picked)}
        />
      </div>
      <Toggle
        className={ROW}
        label="Start Tatami when Windows starts"
        text="It waits in the tray from when you sign in, so the nightly backup carries on, and it tells you what it finished."
        checked={start.data ?? false}
        onChange={(on) => change.mutate(on)}
      />
      <Toggle
        className={ROW}
        label="Keep Tatami running when you close the window"
        text="Closing the window leaves Tatami in the tray, still at work; quit from there. Off, closing the window quits Tatami."
        checked={keep.data ?? false}
        onChange={(on) => changeKeep.mutate(on)}
      />
      {problem && (
        <Problem role="alert" className="text-13">
          {String(problem)}
        </Problem>
      )}
    </Panel>
  );
}

/** What Tatami's data folder holds, each part in a colour of the theme's: the database in the
 * accent, the rest from the strongest of its greys to the faintest. */
const PARTS: {
  key: Exclude<keyof DataSizes, "folder">;
  label: string;
  note: string;
  color: string;
}[] = [
  { key: "database", label: "Database", note: "tatami.db, one SQLite file", color: "bg-accent" },
  { key: "backups", label: "Backups", note: "last 7 nights", color: "bg-muted" },
  { key: "cache", label: "Cache", note: "can be made again", color: "bg-faint" },
  { key: "tools", label: "Tools", note: "ffmpeg", color: "bg-wait" },
  { key: "logs", label: "Logs", note: "kept 30 days", color: "bg-used" },
];

function YourData() {
  const sizes = useDataSizes();
  const found = sizes.data;
  return (
    <>
      <EngineProblem queries={[sizes]} />
      <WhereItLives found={found ?? null}>
        {found && <Breakdown sizes={found} />}
        <p className="text-13 text-muted">
          What Tatami knows lives in one database file. There's no server to install, nothing
          listens beyond this PC, and none of it is uploaded.
        </p>
      </WhereItLives>
      <div className="flex flex-wrap items-stretch gap-3.5">
        <BackupsPanel className="flex-[1_1_300px]" />
        <ExportPanel />
      </div>
      <p className="flex items-start gap-2.5 rounded-panel border border-field-edge border-dashed px-5.5 py-4 text-13 text-soft">
        <Info size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-muted" />
        Uninstalling asks you to export first, and keeps this folder unless you choose to delete it.
        Your videos are never touched.
      </p>
    </>
  );
}

function Breakdown({ sizes }: { sizes: DataSizes }) {
  const total = PARTS.reduce((sum, part) => sum + sizes[part.key], 0) || 1;
  return (
    <>
      <div aria-hidden="true" className="bar-track flex h-3 gap-0.5 overflow-hidden rounded-full">
        {PARTS.map((part) => (
          <span
            key={part.key}
            className={cn("h-full animate-grow-x origin-left", part.color)}
            style={{ width: `${(sizes[part.key] / total) * 100}%` }}
          />
        ))}
      </div>
      <dl className="grid grid-cols-[repeat(auto-fit,minmax(140px,1fr))] gap-3">
        {PARTS.map((part) => (
          <div key={part.key} className="flex flex-col gap-0.5">
            <dt className="inline-flex items-center gap-1.5 text-12 text-muted">
              <span aria-hidden="true" className={cn("size-2.5 rounded-2", part.color)} />
              {part.label}
            </dt>
            <dd className="font-semibold text-14">{size(sizes[part.key])}</dd>
            <dd className="font-mono text-11 text-faint">{part.note}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}

/** This copy's version, where the update check stands, and checking now rather than waiting for
 * the daily check. A version found can be installed from here too, though its card was put off. */
function Updates() {
  const health = useHealth();
  const update = useReadyUpdate();
  const install = useInstallUpdate();
  return (
    <Panel
      title="Updates"
      note="Tatami looks for a new version when it starts and once a day, and downloads it in the background. When one is ready, it shows what's new and asks before restarting."
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="flex flex-col gap-0.5">
          <span className="text-14">
            This is Tatami <span className="font-mono">{health.data?.version ?? "…"}</span>
          </span>
          <span role="status" className="text-13 text-muted">
            {updateStatus(update)}
          </span>
        </span>
        <div className="flex flex-wrap gap-2.5">
          {update.data ? (
            <Button
              variant="primary"
              size="sm"
              disabled={install.isPending}
              onClick={() => install.mutate()}
            >
              Restart and update
            </Button>
          ) : (
            import.meta.env.PROD && (
              <Button size="sm" disabled={update.isFetching} onClick={() => void update.refetch()}>
                Check for a new version
              </Button>
            )
          )}
          <Button size="sm" onClick={() => void openDownloadsPage()}>
            Every version
          </Button>
        </div>
      </div>
      {install.isError && (
        <Problem role="alert" className="text-13">
          The update didn't start: {String(install.error)}
        </Problem>
      )}
    </Panel>
  );
}
