"use client";
import { Suspense, use } from "react";
import { browser } from "react-dom";

function Gate({ children }: { children: React.ReactNode }) {
  use(browser("Workspace pages read the saved journey from localStorage and the current IST time."));
  return <>{children}</>;
}

/** Renders the workspace only in the browser; the fallback is the prerendered shell (Next 16 SPA pattern). */
export function BrowserOnly({ children, fallback }: { children: React.ReactNode; fallback?: React.ReactNode }) {
  return (
    <Suspense fallback={fallback ?? <div className="p-6"><div className="h-64 animate-pulse rounded-xl bg-graphite" /></div>}>
      <Gate>{children}</Gate>
    </Suspense>
  );
}
