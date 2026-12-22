import { Component, type ReactNode } from "react";
import { Panel } from "@/components/panel";
import { Problem } from "@/components/problem";
import { Button } from "@/components/ui/button";

interface State {
  error: Error | null;
}

/**
 * Catches a screen that fails to draw, so the window says what happened and offers a way on
 * instead of going blank. A drawing error never touches your videos.
 */
export class ScreenError extends Component<{ children: ReactNode }, State> {
  override state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  override render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <Panel role="alert" className="flex animate-fade-up flex-col gap-3 px-5.5 pt-3.5 pb-4">
        <Problem>
          <strong className="font-semibold">This screen couldn't be shown.</strong> Nothing in your
          folders was touched.
        </Problem>
        <pre className="max-h-40 overflow-auto rounded-field bg-well px-3 py-2.5 font-mono text-11 text-muted leading-[1.7]">
          {error.message}
        </pre>
        <div className="flex flex-wrap gap-2">
          <Button variant="primary" size="sm" onClick={() => window.location.reload()}>
            Reload Tatami
          </Button>
          <Button size="sm" onClick={() => this.setState({ error: null })}>
            Try again
          </Button>
        </div>
      </Panel>
    );
  }
}
