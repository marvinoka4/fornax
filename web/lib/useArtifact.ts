"use client";

import { useEffect, useState } from "react";
import { loadArtifact } from "./data";
import type { ArtifactMap } from "./types";

export type LoadState<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: T };

export function useArtifact<K extends keyof ArtifactMap>(key: K): LoadState<ArtifactMap[K]> {
  const [state, setState] = useState<LoadState<ArtifactMap[K]>>({ status: "loading" });
  useEffect(() => {
    let alive = true;
    loadArtifact(key)
      .then((data) => alive && setState({ status: "ready", data }))
      .catch((e: unknown) => alive && setState({ status: "error", message: e instanceof Error ? e.message : String(e) }));
    return () => {
      alive = false;
    };
  }, [key]);
  return state;
}
