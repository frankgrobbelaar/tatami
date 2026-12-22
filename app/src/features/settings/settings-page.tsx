import { Navigate, NavLink, useParams } from "react-router";
import { cn } from "@/lib/utils";
import { AboutSection } from "./about-section";
import { DataSection } from "./data-section";
import { GeneralSection } from "./general-section";
import { PcSection } from "./pc-section";
import { ShrinkingSection } from "./shrinking-section";

const SECTIONS = [
  { key: "general", label: "General" },
  { key: "shrinking", label: "Shrinking" },
  { key: "pc", label: "This PC" },
  { key: "data", label: "Your data" },
  { key: "about", label: "About" },
] as const;

type Section = (typeof SECTIONS)[number]["key"];

/** Sections that moved, by their old names: Updates is part of About. */
const MOVED: Record<string, Section> = { updates: "about" };

/**
 * Settings: what holds for the whole PC (each job's own choices are made on Shrink). Its sections
 * are listed beside them, as the Settings board draws it: how Tatami looks and starts, what every
 * job starts with, what this PC can do, Tatami's data, and Tatami itself with its updates.
 */
export function SettingsPage() {
  const { section = "" } = useParams();
  const known = SECTIONS.find((each) => each.key === section);
  if (!known) return <Navigate to={`/settings/${MOVED[section] ?? "general"}`} replace />;
  return (
    <>
      <header className="page-top flex animate-fade-up flex-col gap-1">
        <h1 className="type-title">Settings</h1>
        <p className="text-14 text-muted">
          What holds for the whole PC. Each job's own choices are made on Shrink.
        </p>
      </header>
      <div className="@container mt-0.5 flex flex-wrap items-start gap-7">
        {/* Beside the sections (not above them), it stays put while they scroll: under the
            page's top (22 px, the title's 29.9 px, 4 px and the line under it, 20.3 px, then the
            18 px gap). */}
        <nav
          aria-label="Settings"
          className="flex flex-[0_1_176px] animate-fade-up flex-col gap-1 @min-[800px]:sticky @min-[800px]:top-[94.2px]"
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
        <div className="flex min-w-0 flex-[999_1_560px] flex-col gap-3.5 pb-2">
          <Content section={known.key} />
        </div>
      </div>
    </>
  );
}

function Content({ section }: { section: Section }) {
  switch (section) {
    case "general":
      return <GeneralSection />;
    case "shrinking":
      return <ShrinkingSection />;
    case "pc":
      return <PcSection />;
    case "data":
      return <DataSection />;
    case "about":
      return <AboutSection />;
  }
}
