import { useEffect, useState } from "react";
import { type Choices, useSaveChoices } from "@/lib/engine";

/** Whether two sets of choices are the same, whatever order their fields came in. */
function same(a: Choices, b: Choices): boolean {
  const fields = new Set([...Object.keys(a), ...Object.keys(b)]) as Set<keyof Choices>;
  return [...fields].every((field) => a[field] === b[field]);
}

/**
 * Shrink's choices as the owner makes them: a change shows at once and is kept by the engine
 * (`PUT /choices`), the plan following. Only the change is sent: what this screen still shows of
 * the others may be from before (the folder copies go to, once its drive has another letter).
 * What shows is the change till the engine's own choices have caught up with it, so nothing
 * flickers back between, and a second change builds on the first. A change the engine refuses
 * goes back to what it keeps, and says why.
 */
export function useChosen(saved: Choices | undefined) {
  const save = useSaveChoices();
  const [draft, setDraft] = useState<Choices | null>(null);
  const caughtUp = draft !== null && saved !== undefined && same(draft, saved);
  useEffect(() => {
    if (caughtUp) setDraft(null);
  }, [caughtUp]);
  const shown = draft ?? saved;
  function choose(change: Partial<Choices>) {
    if (!shown) return;
    const next = { ...shown, ...change };
    setDraft(next);
    save.mutate(
      { path: "/choices", body: change },
      {
        // The engine answers with what it keeps, which may tidy what it was sent.
        onSuccess: (kept) => setDraft((now) => (now === next && kept ? kept : now)),
        onError: () => setDraft((now) => (now === next ? null : now)),
      },
    );
  }
  return { shown, choose, problem: save.error?.message ?? null };
}

export type Choose = (change: Partial<Choices>) => void;
