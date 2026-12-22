import { useState } from "react";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

const DAY = 24 * 60;
const STEP = 30; // minutes the arrow keys move a time

/**
 * A time as the owner types it, kept as the 24-hour clock: "23:00" from "23:00", "23", "2300" or
 * "23.00"; "07:30" from "7:30" or "730". Null when it isn't a time.
 */
export function readTime(typed: string): string | null {
  const found = /^(\d{1,2})(?:[:.h ]?(\d{2}))?$/.exec(
    typed.trim().replace(/^(\d)(\d{2})$/, "$1:$2"),
  );
  if (!found) return null;
  const hours = Number(found[1]);
  const minutes = Number(found[2] ?? "0");
  if (hours > 24 || minutes > 59 || (hours === 24 && minutes > 0)) return null;
  return clock((hours % 24) * 60 + minutes);
}

/** "07:00" from 420 minutes into the day. */
function clock(minutes: number): string {
  const within = ((minutes % DAY) + DAY) % DAY;
  const hours = String(Math.floor(within / 60)).padStart(2, "0");
  return `${hours}:${String(within % 60).padStart(2, "0")}`;
}

/** A time moved a half hour on (1) or back (-1), to the half hour. */
function stepped(time: string, way: 1 | -1): string {
  const [hours = 0, minutes = 0] = time.split(":").map(Number);
  const now = hours * 60 + minutes;
  const onTheHalf = way > 0 ? Math.floor(now / STEP) * STEP : Math.ceil(now / STEP) * STEP;
  return clock(onTheHalf + way * STEP);
}

/**
 * A time of day in the numbers' face, as the Settings board draws Nights' "23:00" and "07:00":
 * typed in any of the ways `readTime` reads, and kept as it's left (Enter, Tab or a click away);
 * the arrow keys move it a half hour, Escape puts back what's kept. What isn't a time is put back
 * too, and `onWrong` hears what was typed, to say so.
 */
export function TimeField(props: {
  label: string;
  value: string;
  onChange: (time: string) => void;
  onWrong: (typed: string | null) => void;
  disabled?: boolean;
  className?: string;
}) {
  const [typed, setTyped] = useState<string | null>(null);
  const shown = typed ?? props.value;

  function keep() {
    if (typed === null) return;
    const time = readTime(typed);
    setTyped(null);
    props.onWrong(time ? null : typed);
    if (time && time !== props.value) props.onChange(time);
  }

  return (
    <Input
      aria-label={props.label}
      value={shown}
      disabled={props.disabled}
      inputMode="numeric"
      autoComplete="off"
      spellCheck={false}
      maxLength={5}
      onChange={(event) => setTyped(event.target.value)}
      onBlur={keep}
      onKeyDown={(event) => {
        if (event.key === "Enter") keep();
        else if (event.key === "Escape") {
          setTyped(null);
          props.onWrong(null);
        } else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
          event.preventDefault();
          setTyped(stepped(readTime(shown) ?? props.value, event.key === "ArrowUp" ? 1 : -1));
        }
      }}
      className={cn("w-17.5 text-center font-mono tabular-nums", props.className)}
    />
  );
}
