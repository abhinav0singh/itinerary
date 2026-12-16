"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { CorridorModel } from "@/lib/corridor";

let cache: Promise<CorridorModel> | null = null;

export function useCorridor() {
  const [data, setData] = useState<CorridorModel | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    cache ??= api.corridor().then((r) => r.data);
    let alive = true;
    cache.then((d) => alive && setData(d)).catch((e) => {
      cache = null;
      if (alive) setError(e);
    });
    return () => {
      alive = false;
    };
  }, [nonce]);
  return { corridor: data, error, retry: () => { setError(null); setNonce((n) => n + 1); } };
}
