import { ExternalLink } from "lucide-react";
import { useState } from "react";
import { Problem } from "@/components/problem";
import { TatamiLogo } from "@/components/tatami-logo";
import { Button } from "@/components/ui/button";
import { useHealth, useTools } from "@/lib/engine";
import { openDownloadsPage, openNotices } from "@/lib/links";
import { updateStatus, useInstallUpdate, useReadyUpdate } from "@/lib/updates";
import { Rows, Section } from "./panel";

const LINK =
  "inline-flex cursor-pointer items-center gap-1.5 font-semibold text-accent-fg underline-offset-3 hover:underline";

/**
 * Settings › About: this copy of Tatami and where its updates stand (checking now, rather than
 * waiting for the daily check; a version found installs from here too, though its card was put
 * off), what's inside it with each part's licence, and what it's for.
 */
export function AboutSection() {
  const health = useHealth();
  const tools = useTools();
  const update = useReadyUpdate();
  const install = useInstallUpdate();
  const [noNotices, setNoNotices] = useState<string | null>(null);
  const tool = (id: string) => tools.data?.find((each) => each.id === id);
  const ffmpeg = tool("ffmpeg");
  const dovi = tool("dovi-tool");
  const hdr10plus = tool("hdr10plus-tool");
  const whisper = tool("whisper-small");
  return (
    <Section title="About">
      <Rows>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3 px-4.5 py-4">
          <TatamiLogo size={40} />
          <div className="flex min-w-0 flex-[1_1_200px] flex-col gap-px">
            <span className="font-bold font-display text-18">
              Tatami <span className="font-medium font-mono">{health.data?.version ?? "…"}</span>
            </span>
            <span role="status" className="text-13 text-muted">
              {updateStatus(update)}
            </span>
          </div>
          <div className="flex shrink-0 items-center gap-4">
            <button
              type="button"
              className={`${LINK} text-13.5`}
              onClick={() => void openDownloadsPage()}
            >
              Every version
              <ExternalLink size={14} strokeWidth={2} aria-hidden="true" />
            </button>
            {update.data ? (
              <Button
                size="sm"
                variant="primary"
                disabled={install.isPending}
                onClick={() => install.mutate()}
              >
                Restart and update
              </Button>
            ) : (
              import.meta.env.PROD && (
                <Button
                  size="sm"
                  disabled={update.isFetching}
                  onClick={() => void update.refetch()}
                >
                  Check now
                </Button>
              )
            )}
          </div>
        </div>
        <h3 className="border-rule border-t px-4.5 pt-2.5 pb-0.5 font-normal text-12.5 text-muted">
          What's inside
        </h3>
        <ul className="flex flex-col pb-1">
          <Part
            name="ffmpeg"
            version={ffmpeg?.version}
            text="Reads, shrinks and checks every video. Downloaded in Setup."
            licence={ffmpeg?.licence ?? "LGPL-3.0-or-later"}
          />
          <Part
            name="dovi_tool"
            version={dovi?.version}
            text="Keeps a Dolby Vision video's extra layer in its copy, frame by frame. Downloaded with ffmpeg."
            licence={dovi?.licence ?? "MIT"}
          />
          <Part
            name="hdr10plus_tool"
            version={hdr10plus?.version}
            text="Keeps an HDR10+ video's extra layer in its copy, frame by frame. Downloaded with ffmpeg."
            licence={hdr10plus?.licence ?? "MIT"}
          />
          <Part
            name="VMAF"
            tag="an AI model"
            text="Scores each copy the way people see video, so only one that looks the same replaces anything."
            licence="BSD-2-Clause-Patent"
          />
          <Part
            name="Whisper small"
            tag="an AI model"
            text={`Names the language of sound tracks that don't say theirs, for Only these languages. ${
              whisper?.state === "ready"
                ? "Downloaded."
                : "Downloaded once that's turned on in Shrinking."
            }`}
            licence={whisper?.licence ?? "MIT"}
          />
          <Part
            name="SVT-AV1"
            version="4.3"
            text="Makes AV1 on the processor."
            licence="BSD-3-Clause-Clear"
          />
        </ul>
        <div className="flex flex-col gap-1 border-rule border-t px-4.5 pt-3 pb-3.5 text-13">
          <p className="text-soft">
            For videos you have the right to keep. Everything happens on this PC: nothing is
            uploaded.
          </p>
          <p className="text-muted">
            Free and open source under the MIT licence ·{" "}
            <button
              type="button"
              className={LINK}
              onClick={() => {
                setNoNotices(null);
                openNotices().catch((error: unknown) => setNoNotices(String(error)));
              }}
            >
              Third-party notices
            </button>
          </p>
        </div>
      </Rows>
      {(install.isError || noNotices) && (
        <Problem role="alert" className="text-13">
          {install.isError ? `The update didn't start: ${String(install.error)}` : noNotices}
        </Problem>
      )}
    </Section>
  );
}

/** One of what's inside Tatami: its name and version (or what it is), what it does, and its
 * licence. */
function Part(props: {
  name: string;
  version?: string;
  tag?: string;
  text: string;
  licence: string;
}) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1.5 px-4.5 py-2">
      <div className="flex min-w-0 flex-[1_1_240px] flex-col gap-px">
        <span className="font-semibold">
          {props.name}
          {props.version && (
            <>
              {" "}
              <span className="font-medium font-mono">{props.version}</span>
            </>
          )}
          {props.tag && (
            <>
              {" "}
              <span className="font-medium text-12.5 text-accent-fg">{props.tag}</span>
            </>
          )}
        </span>
        <span className="text-12.5 text-muted">{props.text}</span>
      </div>
      <span className="shrink-0 rounded-full border border-field-edge px-2.5 py-0.5 font-mono text-12 text-soft">
        {props.licence}
      </span>
    </li>
  );
}
