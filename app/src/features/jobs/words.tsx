import { Fragment } from "react";
import { Arrow } from "@/components/arrow";
import type { FileStep, JobSummary } from "@/lib/engine";
import { cn } from "@/lib/utils";

/** A job's roots as the boards write them, each path in the mono and the commas in words. */
export function Roots({ title }: { title: string }) {
  const roots = title.split(", ");
  return roots.map((root, at) => (
    <Fragment key={root}>
      {at > 0 && ", "}
      <span className="font-medium font-mono">{root}</span>
    </Fragment>
  ));
}

/**
 * Where a job's copies go, after its roots: "replace the originals" on Now, "replace, kept 7 days"
 * in a list, or the folder ("E:\Smaller").
 */
export function Destination({ job, short }: { job: JobSummary; short?: boolean }) {
  if (job.to === "folder") {
    return <span className="font-medium font-mono">{job.folder ?? "a new folder"}</span>;
  }
  if (!short) return "replace the originals";
  return job.originals === "keep" ? "replace, kept 7 days" : "replace, deleted once checked";
}

/** "D:\Videos, F:\Phone → replace the originals". */
export function JobTitle(props: { job: JobSummary; short?: boolean; className?: string }) {
  return (
    // Relative, so the arrow's words for screen readers stay inside it when it's cut short:
    // otherwise they'd sit past its end, unclipped, and the list would scroll sideways.
    <span className={cn("relative min-w-0", props.className)}>
      <Roots title={props.job.title} /> <Arrow />{" "}
      <Destination job={props.job} short={props.short} />
    </span>
  );
}

/** A step's name: done in the past ("Measured"), else as it goes ("Shrinking"). Saving to a
 * folder, the last step saves the copy rather than swapping it in. */
export function stepName(step: FileStep, done: boolean, folder: boolean): string {
  switch (step) {
    case "measuring":
      return done ? "Measured" : "Measuring";
    case "shrinking":
      return done ? "Shrunk" : "Shrinking";
    case "checking":
      return done ? "Checked" : "Checking";
    case "swapping":
      if (folder) return done ? "Saved" : "Saving";
      return done ? "Swapped" : "Swapping";
  }
}

/** "1 video", "312 videos". */
export function videos(count: number): string {
  return `${count} ${count === 1 ? "video" : "videos"}`;
}

/** A sentence's words after a colon: its first letter small, unless it starts a name ("D:"). */
export function afterColon(words: string): string {
  const [first = "", second = ""] = words;
  return second && second === second.toLowerCase() && second !== ":"
    ? first.toLowerCase() + words.slice(1)
    : words;
}
