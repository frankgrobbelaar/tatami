import { ChevronsLeftRight } from "lucide-react";
import { type KeyboardEvent, type PointerEvent, type ReactNode, useRef, useState } from "react";
import { cn } from "@/lib/utils";

/**
 * Two frames of the same moment, before and after, one over the other, with a line between them
 * to drag: before shows left of the line, after right of it. Drag anywhere on the frames, or
 * focus the handle and use the arrow keys (Home and End for either end). A frame is shown as it
 * is, never tinted, on a dark ground whatever the theme. The after frame shows through a window
 * that slides as its picture slides back the same way, so only transforms move: a step from the
 * keyboard glides, a drag follows the pointer.
 */
export function Compare(props: {
  before: ReactNode;
  after: ReactNode;
  /** The labels on the frame: "Before · H.264 · 24.6 GB", and the line at its foot. */
  beforeLabel: ReactNode;
  afterLabel: ReactNode;
  caption: ReactNode;
  className?: string;
}) {
  const [wipe, setWipe] = useState(50);
  const [gliding, setGliding] = useState(false);
  const frame = useRef<HTMLDivElement>(null);
  const dragging = useRef(false);

  function follow(event: PointerEvent<HTMLDivElement>) {
    const box = frame.current?.getBoundingClientRect();
    if (!box || box.width <= 0) return;
    setGliding(false);
    setWipe(Math.min(100, Math.max(0, ((event.clientX - box.left) / box.width) * 100)));
  }

  function step(event: KeyboardEvent<HTMLDivElement>) {
    const by = event.shiftKey ? 10 : 5;
    const next =
      event.key === "ArrowLeft" || event.key === "ArrowDown"
        ? wipe - by
        : event.key === "ArrowRight" || event.key === "ArrowUp"
          ? wipe + by
          : event.key === "PageDown"
            ? wipe - 20
            : event.key === "PageUp"
              ? wipe + 20
              : event.key === "Home"
                ? 0
                : event.key === "End"
                  ? 100
                  : null;
    if (next === null) return;
    event.preventDefault();
    setGliding(true);
    setWipe(Math.min(100, Math.max(0, next)));
  }

  const glide = gliding ? "transition-transform duration-200 ease-tatami" : "";
  const tag =
    "pointer-events-none absolute rounded-full bg-frame-tag px-2.5 py-1 text-12.5 whitespace-nowrap";
  return (
    <div
      ref={frame}
      className={cn(
        "relative h-82.5 cursor-ew-resize touch-none overflow-hidden bg-frame-ink select-none",
        props.className,
      )}
      onPointerDown={(event) => {
        if (event.button !== 0) return;
        dragging.current = true;
        event.currentTarget.setPointerCapture?.(event.pointerId);
        follow(event);
      }}
      onPointerMove={(event) => {
        if (dragging.current) follow(event);
      }}
      onPointerUp={() => {
        dragging.current = false;
      }}
      onPointerCancel={() => {
        dragging.current = false;
      }}
    >
      <div className="absolute inset-0">{props.before}</div>
      {/* After: a window over the right of the line, its picture held in place inside it. */}
      <div
        className={cn("absolute inset-0 overflow-hidden", glide)}
        style={{ transform: `translateX(${wipe}%)` }}
      >
        <div
          className={cn("absolute inset-0", glide)}
          style={{ transform: `translateX(${-wipe}%)` }}
        >
          {props.after}
        </div>
      </div>

      <span className={cn(tag, "top-3 left-3 text-on-frame")}>{props.beforeLabel}</span>
      <span className={cn(tag, "top-3 right-3 text-on-frame")}>{props.afterLabel}</span>
      <span className={cn(tag, "bottom-3 left-3 px-3 text-on-frame-soft")}>{props.caption}</span>

      <div
        aria-hidden="true"
        className={cn("pointer-events-none absolute inset-0", glide)}
        style={{ transform: `translateX(${wipe}%)` }}
      >
        <span className="absolute inset-y-0 left-0 -ml-px w-0.5 bg-on-frame" />
      </div>
      {/* The handle stays whole inside the frame, its focus ring too, even at either end. */}
      <div
        className={cn("pointer-events-none absolute inset-0", glide)}
        style={{ transform: `translateX(clamp(23px, ${wipe}%, 100% - 23px))` }}
      >
        <div
          role="slider"
          tabIndex={0}
          aria-label="Move between before and after"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(wipe)}
          aria-valuetext={`Before on the left, after on the right, the line ${Math.round(wipe)}% across`}
          onKeyDown={step}
          className="pointer-events-auto absolute top-1/2 left-0 -mt-4.5 -ml-4.5 inline-flex size-9 cursor-ew-resize items-center justify-center rounded-full bg-on-frame text-frame-ink shadow-handle"
        >
          <ChevronsLeftRight size={18} strokeWidth={2.2} aria-hidden="true" />
        </div>
      </div>
    </div>
  );
}
