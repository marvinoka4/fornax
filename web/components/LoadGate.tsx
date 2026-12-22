"use client";

import type { ReactNode } from "react";
import type { LoadState } from "@/lib/useArtifact";
import { Card } from "./Card";

export function LoadGate<T>({
  state,
  children,
  label,
}: {
  state: LoadState<T>;
  children: (data: T) => ReactNode;
  label: string;
}) {
  if (state.status === "loading") {
    return (
      <Card>
        <p role="status" className="text-muted">
          Loading {label}.
        </p>
      </Card>
    );
  }
  if (state.status === "error") {
    return (
      <Card title="Data could not be loaded">
        <p role="alert" className="text-bad">
          {state.message}
        </p>
        <p className="mt-2 text-sm text-muted">
          The simulator reads the engine artefacts from /data. Run the pipeline and sync the artefacts, then reload.
        </p>
      </Card>
    );
  }
  return <>{children(state.data)}</>;
}
