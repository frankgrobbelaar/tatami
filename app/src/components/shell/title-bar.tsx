import { getCurrentWindow } from "@tauri-apps/api/window";
import { Minus, Square, X } from "lucide-react";
import type { ReactNode } from "react";
import { TatamiLogo } from "@/components/tatami-logo";

/**
 * Tatami draws its own title bar (the window has no Windows frame), in the theme's chrome. Drag it
 * to move the window; double-click it to maximise. It takes the pointer even while a card holds
 * the rest of the window, which a press here closes. It's 36 px with its edge below it (37 in
 * all): a card's dimming starts under it (components/ui/dialog.tsx).
 */
export function TitleBar({ title = "Tatami" }: { title?: string }) {
  return (
    <header
      data-tauri-drag-region
      className="pointer-events-auto box-content flex h-9 shrink-0 items-center gap-3 border-chrome-edge border-b bg-chrome pl-3.5 select-none"
    >
      <div data-tauri-drag-region className="flex min-w-0 flex-[1_1_160px] items-center">
        <span className="pointer-events-none flex items-center gap-2.25">
          <TatamiLogo />
          <span className="font-semibold text-13 tracking-[0.01em]">{title}</span>
        </span>
      </div>
      <div data-tauri-drag-region className="flex flex-[1_1_160px] justify-end text-muted">
        <WindowButton label="Minimize" onClick={() => getCurrentWindow().minimize()}>
          <Minus size={14} strokeWidth={1.8} />
        </WindowButton>
        <WindowButton label="Maximize" onClick={() => getCurrentWindow().toggleMaximize()}>
          <Square size={13} strokeWidth={1.8} />
        </WindowButton>
        <WindowButton label="Close" onClick={() => getCurrentWindow().close()}>
          <X size={14} strokeWidth={1.8} />
        </WindowButton>
      </div>
    </header>
  );
}

function WindowButton(props: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-label={props.label}
      onClick={props.onClick}
      // Flush with the window's edge and the page below it: its focus ring is drawn inside it. On
      // hover a wash of its own colour fades in behind its icon.
      className="relative inline-flex h-9 w-11.5 cursor-pointer items-center justify-center outline-offset-[-2px] before:absolute before:inset-0 before:bg-current before:opacity-0 before:transition-opacity before:duration-120 hover:text-fg hover:before:opacity-8"
    >
      {props.children}
    </button>
  );
}
