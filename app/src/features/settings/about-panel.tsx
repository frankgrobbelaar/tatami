import { StatusMark } from "@/components/status-mark";
import { useEngine, useHealth } from "@/lib/engine";
import { openDownloadsPage } from "@/lib/links";
import { updateStatus, useReadyUpdate } from "@/lib/updates";
import { Panel } from "./panel";

const LINK = "cursor-pointer font-semibold text-accent-fg underline-offset-3 hover:underline";

/** About Tatami: this copy at a glance (engine, data folder, database and updates), its licence,
 * and whose work it stands on. */
export function AboutPanel() {
  const engine = useEngine();
  const health = useHealth();
  const update = useReadyUpdate();

  const engineText = { starting: "Starting…", ready: "Running", failed: "Not running" }[
    engine.state
  ];

  return (
    <Panel
      title="About Tatami"
      note="Named after the mats a room is measured in: a personal tool that makes one person's videos smaller."
    >
      <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2.5 text-13">
        <dt className="text-muted">Version</dt>
        <dd className="font-mono">{health.data?.version ?? "…"}</dd>
        <dt className="text-muted">Engine</dt>
        <dd className="flex items-center gap-2">
          {engine.state === "starting" && <StatusMark status="working" />}
          {engineText}
        </dd>
        <dt className="text-muted">Data folder</dt>
        <dd className="font-mono text-12 text-soft [overflow-wrap:anywhere]">
          {health.data?.dataDir ?? "…"}
        </dd>
        <dt className="text-muted">Database</dt>
        <dd>{health.data ? `Ready · schema version ${health.data.schemaVersion}` : "…"}</dd>
        <dt className="text-muted">Updates</dt>
        <dd>{updateStatus(update)}</dd>
        <dt className="text-muted">Versions</dt>
        <dd>
          <button type="button" className={LINK} onClick={() => void openDownloadsPage()}>
            Every version and what changed
          </button>
        </dd>
        <dt className="text-muted">Licence</dt>
        <dd>MIT. Anyone may fork it; the repo takes no contributions.</dd>
      </dl>
      <p className="text-13 text-muted">
        Tatami works on videos already on this PC. Everything it does happens here: nothing is
        uploaded, and it never searches for or downloads videos.
      </p>
      <p className="text-13 text-muted">
        Tatami stands on others' work, ffmpeg first. THIRD-PARTY-NOTICES.txt, next to Tatami, lists
        every part with its licence.
      </p>
    </Panel>
  );
}
