import { useId } from "react";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";

/** A choice that's on or off: its name with what it does under it, and its switch at the end. */
export function Toggle(props: {
  label: string;
  text: string;
  checked: boolean;
  onChange: (on: boolean) => void;
  /** Not to be changed yet, as while what it shows hasn't come. */
  disabled?: boolean;
  className?: string;
}) {
  const id = useId();
  return (
    <div className={cn("flex items-center gap-6", props.className)}>
      <span className="flex min-w-0 flex-1 flex-col gap-px">
        <label htmlFor={id} className="cursor-pointer font-semibold">
          {props.label}
        </label>
        <span id={`${id}-text`} className="text-12.5 text-muted">
          {props.text}
        </span>
      </span>
      <Switch
        id={id}
        checked={props.checked}
        disabled={props.disabled}
        onCheckedChange={props.onChange}
        aria-describedby={`${id}-text`}
      />
    </div>
  );
}
