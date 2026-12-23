import { Check } from "lucide-react";
import { Problem } from "@/components/problem";
import { ProgressBar } from "@/components/progress-bar";
import { Button } from "@/components/ui/button";
import { type Tool, useDownloadTool, useTools } from "@/lib/engine";
import { Panel } from "./parts";

/** The tools Tatami needs in Setup (ffmpeg, with the two small tools that keep Dolby Vision and
 * HDR10+), fetched together once and each checked against the list it ships with. Whether
 * they're all here: `useToolsReady`. */
export function ToolsStep() {
  const needed = useNeeded();
  const download = useDownloadTool();
  const waiting = needed?.filter((tool) => tool.state === "missing" || tool.state === "failed");
  const failed = waiting?.some((tool) => tool.state === "failed") ?? false;
  return (
    <Panel
      title="Tools"
      labelledBy="tools-title"
      intro="Tatami fetches ffmpeg, and two small tools that keep Dolby Vision and HDR10+, once, and checks each against the list it ships with before using it."
    >
      <ul className="flex flex-col gap-3">
        {needed?.map((tool) => (
          <li key={tool.id}>
            <ToolRow tool={tool} />
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-13 text-muted">
          The installer's first page lists everything Tatami downloads.
        </p>
        {waiting && waiting.length > 0 && (
          <Button
            variant={failed ? "secondary" : "primary"}
            disabled={download.isPending}
            onClick={() => {
              for (const tool of waiting) download.mutate({ path: `/tools/${tool.id}/download` });
            }}
          >
            {failed ? "Try again" : "Download"}
          </Button>
        )}
      </div>
    </Panel>
  );
}

/** What Setup fetches: what's fetched the first time it's asked for comes then, not now. */
function useNeeded() {
  return useTools().data?.filter((tool) => tool.when === "setup");
}

/** Whether everything Setup fetches is here, so the next step can start. */
export function useToolsReady(): boolean {
  return useNeeded()?.every((tool) => tool.state === "ready") ?? false;
}

function ToolRow({ tool }: { tool: Tool }) {
  const busy = tool.state === "downloading" || tool.state === "unpacking";
  const percent = tool.size ? Math.round((tool.done / tool.size) * 100) : 0;

  return (
    <div className="flex flex-col gap-3 rounded-card border border-field-edge bg-raised px-4 py-3.5">
      <div className="flex flex-wrap items-center gap-4">
        <div className="flex min-w-0 flex-[1_1_320px] flex-col gap-0.5">
          <span className="font-semibold text-15">
            {tool.name} <span className="font-mono font-normal text-muted">{tool.version}</span>
          </span>
          <span className="text-13 text-muted">{tool.purpose}</span>
          <span className="font-mono text-11 text-faint">
            {megabytes(tool.size)} · {tool.licence}
          </span>
        </div>
        {tool.state === "ready" && (
          <span className="inline-flex items-center gap-2 font-semibold text-13 text-accent-fg">
            <Check size={16} strokeWidth={3} aria-hidden="true" />
            Ready
          </span>
        )}
        {busy && (
          <span className="font-mono text-12 text-muted">
            {tool.state === "unpacking" ? "Unpacking…" : `${percent}%`}
          </span>
        )}
      </div>
      {busy && <ProgressBar value={percent} label={`Downloading ${tool.name}`} />}
      {tool.state === "failed" && tool.problem && (
        <Problem role="alert" className="text-13">
          {tool.problem}
        </Problem>
      )}
    </div>
  );
}

function megabytes(bytes: number): string {
  return `${Math.max(1, Math.round(bytes / 1e6))} MB`;
}
