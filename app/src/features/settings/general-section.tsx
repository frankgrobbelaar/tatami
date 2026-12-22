import { Problem } from "@/components/problem";
import { ThemePicker } from "@/components/theme-picker";
import { Toggle } from "@/components/toggle";
import { Segmented } from "@/components/ui/segmented";
import { useChangeSettings, useSettings } from "@/lib/engine";
import { LOOKS, useLook, useSetLook } from "@/lib/look";
import {
  useKeepInTray,
  useSetKeepInTray,
  useSetStartWithWindows,
  useStartWithWindows,
} from "@/lib/startup";
import { startingTheme, useSetTheme, useTheme } from "@/lib/theme";
import { ROW, Row, Rows, Section } from "./panel";

/** Settings › General: how Tatami looks (its theme, light or dark), how it starts and stays,
 * and whether it tells of a job's end. */
export function GeneralSection() {
  const start = useStartWithWindows();
  const changeStart = useSetStartWithWindows();
  const keep = useKeepInTray();
  const changeKeep = useSetKeepInTray();
  const look = useLook();
  const changeLook = useSetLook();
  const theme = useTheme();
  const changeTheme = useSetTheme();
  const settings = useSettings();
  const changeSettings = useChangeSettings();
  // The theme picked shows as chosen at once, and goes back should the shell not keep it.
  const chosen =
    (changeTheme.isPending ? changeTheme.variables : undefined) ?? theme.data ?? startingTheme();
  const problem =
    changeTheme.error ??
    theme.error ??
    changeStart.error ??
    start.error ??
    changeKeep.error ??
    keep.error ??
    changeLook.error ??
    look.error ??
    changeSettings.error;
  return (
    <Section title="General">
      <Rows>
        <div className="px-4.5 pt-3.5 pb-4">
          <ThemePicker value={chosen} onChange={(picked) => changeTheme.mutate(picked)} />
        </div>
        <Row label="Light or dark" note="Same as Windows changes when Windows does.">
          <Segmented
            label="Light or dark"
            value={look.data ?? "windows"}
            options={LOOKS}
            onChange={(picked) => changeLook.mutate(picked)}
          />
        </Row>
      </Rows>
      <Rows>
        <Toggle
          className={ROW}
          label="Start with Windows"
          text="Tatami waits in the tray, so nights run without opening it."
          checked={start.data ?? false}
          onChange={(on) => changeStart.mutate(on)}
        />
        <Toggle
          className={ROW}
          label="Keep running when the window closes"
          text="Closing the window leaves Tatami in the tray."
          checked={keep.data ?? false}
          onChange={(on) => changeKeep.mutate(on)}
        />
        <Toggle
          className={ROW}
          label="Notifications"
          text="When a job ends, or stops and needs you."
          checked={settings.data?.notifications ?? false}
          disabled={!settings.data}
          onChange={(on) => changeSettings.change({ notifications: on })}
        />
      </Rows>
      {problem && (
        <Problem role="alert" className="text-13">
          {problem === changeSettings.error
            ? `Tatami couldn't keep that: ${problem.message}`
            : String(problem)}
        </Problem>
      )}
    </Section>
  );
}
