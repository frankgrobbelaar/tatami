import { Fragment } from "react";
import { Link, useLocation } from "react-router";
import { useJobs } from "@/lib/engine";
import { cn } from "@/lib/utils";
import { sectionOf, sections } from "./sections";

/**
 * The main navigation: the rail, a column of tiles beside the page in the theme's chrome (ribbed
 * in Igusa, with Heri's band down its edge), Settings apart at its foot. In a compact window
 * (under 900 px) the tiles sit in a row on top instead. It never scrolls with the page. The
 * section a page sits in stays lit while it's open, and Jobs carries the running job's progress.
 */
export function NavRail() {
  const location = useLocation();
  const lit = sectionOf(location.pathname);
  return (
    <nav
      aria-label="Main"
      className="rail-ground flex shrink-0 items-center gap-1.5 border-chrome-edge border-b px-3.5 py-2 standard:w-19 standard:flex-col standard:border-r standard:border-b-0 standard:px-0 standard:pt-3 standard:pb-3.5 standard:shadow-rail"
    >
      {sections.map(({ path, label, icon: Icon, stroke, apart }) => (
        <Fragment key={path}>
          {apart && <span aria-hidden="true" className="flex-1" />}
          <Link
            to={path}
            aria-current={path === lit ? "page" : undefined}
            className={cn(
              "press flex h-14.5 w-15 shrink-0 flex-col items-center justify-center gap-1 rounded-field text-11",
              path === lit
                ? "bg-accent-soft font-semibold text-accent-fg"
                : "font-medium text-muted",
            )}
          >
            <Icon size={20} strokeWidth={stroke ?? 1.8} aria-hidden="true" />
            {label}
            {path === "/jobs" && <JobsBadge />}
          </Link>
        </Fragment>
      ))}
    </nav>
  );
}

/** How far the running job has got, at the Jobs tile's corner ("36%"): by work, never ahead.
 * A job that hasn't started yet (waiting for its first night) has none. */
function JobsBadge() {
  const now = useJobs().data?.now;
  if (!now?.startedAt) return null;
  const percent = Math.floor(now.progress * 100);
  return (
    <>
      <span
        aria-hidden="true"
        className="absolute top-0.75 right-px rounded-full bg-accent px-1.25 font-medium font-mono text-9.5 text-on-accent"
      >
        {percent}%
      </span>
      <span className="sr-only">
        , {percent}% done{now.state === "paused" ? ", paused" : ""}
      </span>
    </>
  );
}
