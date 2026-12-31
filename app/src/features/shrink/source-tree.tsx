import { ChevronDown, ChevronRight, Folder, HardDrive, Video } from "lucide-react";
import { type ReactNode, useId } from "react";
import { Skeleton } from "@/components/skeleton";
import { StatusMark } from "@/components/status-mark";
import { Tag } from "@/components/tag";
import { TickBox } from "@/components/tick-box";
import { Button } from "@/components/ui/button";
import { MenuItem, RowMenu } from "@/components/ui/menu";
import type { FolderNode, SourceNode, VideoNode } from "@/lib/engine";
import { useTree } from "@/lib/engine";
import { bytes, videoBytes } from "@/lib/figures";
import { cn } from "@/lib/utils";

/** What the tree's rows can ask for. */
export interface TreeActions {
  open: ReadonlySet<string>;
  toggle: (path: string) => void;
  tick: (node: SourceNode, ticked: boolean) => void;
  remove: (path: string) => void;
  /** Still reading in the background: open folders are asked again as it goes. */
  reading: boolean;
}

/**
 * The longest reason a tag holds beside a video's name: "Already small: it's HEVC". A longer one
 * is a sentence to read ("It's an MP4 inside, though it's named .mkv: rename it…"), so it has a line
 * of its own under the name, as in a job's videos.
 */
const TAG_LENGTH = 32;

/** A video that's not worth shrinking: never ticked, greyed, with why. */
export function standsAside(video: VideoNode): boolean {
  return video.state === "small" || video.state === "left" || video.state === "shrunk";
}

/** "1 video", "24 videos". */
function videosWord(count: number): string {
  return `${count} ${count === 1 ? "video" : "videos"}`;
}

/** A folder's counts as the boards write them: "288 of 312 · 2.2 TB", or "24 videos · 210 GB". */
export function folderCounts(folder: FolderNode): string {
  if (folder.ticked === 0 || folder.ticked === folder.videos) {
    return `${videosWord(folder.videos)} · ${bytes(folder.bytes)}`;
  }
  return `${folder.ticked} of ${folder.videos} · ${bytes(folder.tickedBytes)}`;
}

/** A video's line: "H.264 · 1080p · 38.2 GB", or its size alone till it's been read. */
function videoCounts(video: VideoNode): string {
  // One left alone has its reason beside it instead.
  return video.label && !standsAside(video)
    ? `${video.label} · ${videoBytes(video.bytes)}`
    : videoBytes(video.bytes);
}

const ROW = "group flex h-8.5 items-center gap-2 rounded-field pr-1 hover:bg-raised";
/** The room each level steps in: 24 px, from 6. */
const indent = (depth: number) => ({ paddingLeft: `${6 + depth * 24}px` });

/** The folders and videos in a tree, each folder's own once it's opened. */
export function TreeRows(props: { nodes: SourceNode[]; depth: number; actions: TreeActions }) {
  return props.nodes.map((node) =>
    node.kind === "folder" ? (
      <FolderRow key={node.path} folder={node} depth={props.depth} actions={props.actions} />
    ) : (
      <VideoRow key={node.path} video={node} depth={props.depth} actions={props.actions} />
    ),
  );
}

/** The ⋮ at a root's end, or the same room on every other row so their counts line up. */
function RowEnd({
  root,
  name,
  actions,
  path,
}: {
  root: boolean;
  name: string;
  path: string;
  actions: TreeActions;
}) {
  if (!root) return <span aria-hidden="true" className="w-8.5 shrink-0" />;
  // It shows while the row is pointed at, or the menu has the focus or is open, as the board
  // draws the tree at rest without it.
  return (
    <span className="opacity-0 transition-opacity duration-120 ease-tatami focus-within:opacity-100 group-hover:opacity-100 has-[[data-state=open]]:opacity-100">
      <RowMenu label={`More for ${name}`} className="outline-offset-[-2px]">
        <MenuItem onSelect={() => actions.remove(path)}>Remove</MenuItem>
      </RowMenu>
    </span>
  );
}

/** A row's tick: the box and what it's for, the whole row wide, so a click anywhere ticks it. */
function TickButton(props: {
  tick: "all" | "some" | "none";
  disabled?: boolean;
  onTick: () => void;
  name: string;
  /** The id of its counts, read after its name. */
  counts?: string;
  children: ReactNode;
}) {
  return (
    // biome-ignore lint/a11y/useSemanticElements: a tick the row wide, its box drawn and part ticked too, which an input can't hold
    <button
      type="button"
      role="checkbox"
      aria-checked={props.tick === "all" ? true : props.tick === "some" ? "mixed" : false}
      aria-disabled={props.disabled || undefined}
      aria-label={props.name}
      aria-describedby={props.counts}
      onClick={props.disabled ? undefined : props.onTick}
      className={cn(
        "flex h-full min-w-0 flex-1 items-center gap-2 rounded-field text-left outline-offset-[-2px]",
        props.disabled ? "cursor-default" : "cursor-pointer",
      )}
    >
      <TickBox tick={props.tick} />
      {props.children}
    </button>
  );
}

function FolderRow({
  folder,
  depth,
  actions,
}: {
  folder: FolderNode;
  depth: number;
  actions: TreeActions;
}) {
  const there = folder.connected && folder.found;
  const open = actions.open.has(folder.path) && there;
  const root = depth === 0;
  const Chevron = open ? ChevronDown : ChevronRight;
  const counts = useId();
  return (
    <li>
      <div className={ROW} style={indent(depth)}>
        <button
          type="button"
          aria-label={`${open ? "Close" : "Open"} ${folder.name}`}
          aria-expanded={open}
          disabled={!there}
          onClick={() => actions.toggle(folder.path)}
          className="press inline-flex size-4 shrink-0 cursor-pointer items-center justify-center rounded-4 text-muted after:absolute after:-inset-2.5 hover:text-fg disabled:cursor-default disabled:opacity-40"
        >
          <Chevron size={14} strokeWidth={2} aria-hidden="true" />
        </button>
        <TickButton
          tick={folder.tick}
          name={folder.name}
          counts={counts}
          onTick={() => actions.tick(folder, folder.tick !== "all")}
        >
          {root ? (
            <HardDrive
              size={16}
              strokeWidth={1.8}
              aria-hidden="true"
              className="shrink-0 text-muted"
            />
          ) : (
            <Folder
              size={16}
              strokeWidth={1.8}
              aria-hidden="true"
              className="shrink-0 text-muted"
            />
          )}
          <span
            className={cn(
              "min-w-0 flex-1 truncate",
              root && "font-mono text-13.5",
              !there && "text-faint",
            )}
          >
            {folder.name}
          </span>
          {!there && (
            <Tag className="text-muted">
              {folder.connected ? "Folder not found" : "Drive not connected"}
            </Tag>
          )}
          {folder.reading && folder.videos === 0 ? (
            <span id={counts} className="flex items-center gap-2 text-12.5 text-muted">
              <StatusMark status="working" />
              Reading
            </span>
          ) : (
            <span
              id={counts}
              className="flex shrink-0 items-center gap-2 font-mono text-12.5 text-muted"
            >
              {folder.reading && <StatusMark status="working" />}
              {folderCounts(folder)}
            </span>
          )}
        </TickButton>
        <RowEnd root={root} name={folder.name} path={folder.path} actions={actions} />
      </div>
      {open && <FolderChildren folder={folder} depth={depth + 1} actions={actions} />}
    </li>
  );
}

/** What's in an open folder, asked for as it opens. */
function FolderChildren({
  folder,
  depth,
  actions,
}: {
  folder: FolderNode;
  depth: number;
  actions: TreeActions;
}) {
  const tree = useTree(folder.path, actions.reading || folder.reading);
  if (tree.isError) {
    return (
      <div
        className="flex min-h-8.5 items-center gap-3 text-13 text-muted"
        style={indent(depth + 1)}
      >
        <StatusMark status="problem" />
        <span className="min-w-0 flex-1">
          Tatami couldn't read {folder.name}. {tree.error.message}
        </span>
        <Button variant="ghost" size="sm" disabled={tree.isFetching} onClick={() => tree.refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  if (!tree.data) {
    return (
      <div role="status" aria-label={`Opening ${folder.name}`} className="flex flex-col">
        {["first", "second"].map((place) => (
          <div key={place} className="flex h-8.5 items-center gap-2 pr-11" style={indent(depth)}>
            <span className="w-4 shrink-0" />
            <Skeleton className="size-4 rounded-5" />
            <Skeleton className="h-3 w-40" />
            <Skeleton className="ml-auto h-3 w-24" />
          </div>
        ))}
      </div>
    );
  }
  if (tree.data.children.length === 0) {
    return (
      <p className="flex h-8.5 items-center text-13 text-faint" style={indent(depth + 1)}>
        {folder.reading || actions.reading ? "Still reading what's in it" : "No videos in it"}
      </p>
    );
  }
  return (
    <ul>
      <TreeRows nodes={tree.data.children} depth={depth} actions={actions} />
    </ul>
  );
}

function VideoRow({
  video,
  depth,
  actions,
}: {
  video: VideoNode;
  depth: number;
  actions: TreeActions;
}) {
  const aside = standsAside(video);
  const reason = aside ? video.reason : null;
  const brief = reason !== null && reason.length <= TAG_LENGTH;
  const counts = useId();
  return (
    <li>
      <div
        className={cn(ROW, aside && "text-faint", reason && !brief && "h-auto py-1.5")}
        style={indent(depth)}
      >
        <span aria-hidden="true" className="w-4 shrink-0" />
        <TickButton
          tick={video.ticked ? "all" : "none"}
          disabled={aside}
          name={reason ? `${video.name}, left alone: ${reason}` : video.name}
          counts={counts}
          onTick={() => actions.tick(video, !video.ticked)}
        >
          <Video
            size={16}
            strokeWidth={1.8}
            aria-hidden="true"
            className={cn("shrink-0", aside ? "text-faint" : "text-muted")}
          />
          <span className="flex min-w-0 flex-1 flex-col gap-0.5">
            <span className="truncate">{video.name}</span>
            {reason && !brief && <span className="text-12.5 text-muted">{reason}</span>}
          </span>
          {brief && <Tag>{reason.replace(/\.$/, "")}</Tag>}
          <span id={counts} className={cn("shrink-0 font-mono text-12.5", !aside && "text-muted")}>
            {videoCounts(video)}
          </span>
        </TickButton>
        <RowEnd root={depth === 0} name={video.name} path={video.path} actions={actions} />
      </div>
    </li>
  );
}
