import { Outlet, useLocation } from "react-router";
import { ScreenError } from "@/components/screen-error";
import { DamagedRecords } from "@/features/records/damaged-records";
import { useRecords } from "@/lib/engine";
import { useWindowFocus } from "@/lib/focus";
import { NavRail } from "./nav-rail";
import { Notices } from "./notices";
import { Offline } from "./offline";
import { ProgressOutside } from "./progress-outside";
import { TitleBar } from "./title-bar";
import { UpdateCard } from "./update-card";

/**
 * The window: title bar on top, the nav rail and the current page below. Only the page scrolls:
 * the title bar and the nav rail stay where they are. While Tatami's records are damaged, the way
 * back stands in for every page. Screens ask the engine again as the window gets the focus back,
 * and the running job shows on the taskbar button and in the tray.
 */
export function AppShell() {
  const location = useLocation();
  const damage = useRecords().data;
  useWindowFocus();

  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <TitleBar />
      <div className="flex min-h-0 flex-1 flex-col standard:flex-row">
        <NavRail />
        {/* A fresh start on every screen: it opens at its top, and one that failed to draw
          doesn't follow you around. Every part of a page keeps its full height, so a long
          page scrolls instead of squashing a panel that clips its corners. */}
        <main
          key={location.pathname}
          id="main"
          className="flex min-h-0 min-w-0 flex-1 flex-col gap-4 overflow-y-auto px-8 pb-6 *:shrink-0"
        >
          <ScreenError>{damage ? <DamagedRecords damage={damage} /> : <Outlet />}</ScreenError>
        </main>
      </div>
      <UpdateCard />
      <ProgressOutside />
      {/* Notes at the foot of the window, over the page: being offline, and what the engine
        tells of. */}
      <div className="pointer-events-none fixed bottom-6 left-1/2 z-10 flex w-[min(30rem,calc(100vw-3rem))] -translate-x-1/2 flex-col gap-3 *:pointer-events-auto">
        <Offline />
        <Notices />
      </div>
    </div>
  );
}
