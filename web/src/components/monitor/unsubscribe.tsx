"use client";
/** Landing page for the unsubscribe link in alert emails: {WEB}/unsubscribe?sub=…&token=… (A6). */
import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import { useSubs } from "@/lib/store";
import { errorCopy } from "@/lib/api/errors";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/misc";

export function Unsubscribe() {
  const q = useSearchParams();
  const sub = q.get("sub") ?? "";
  const token = q.get("token") ?? "";
  const remove = useSubs((s) => s.remove);
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const [err, setErr] = useState<unknown>(null);
  const valid = /^sub_[a-z0-9]{6,60}$/.test(sub) && token.length >= 20 && token.length <= 128;

  // Unsubscribing needs an explicit click, so link scanners and prefetchers never close it by accident.
  const go = async () => {
    setState("busy");
    setErr(null);
    try { await api.unsubscribe(sub, token); remove(sub); setState("done"); } catch (e) { setErr(e); setState("idle"); }
  };

  return (
    <div className="mx-auto max-w-md p-6">
      <div className="rounded-xl border border-line bg-graphite p-6">
        {state === "done" ? (
          <div className="text-center">
            <CheckCircle2 className="mx-auto size-10 text-reliable" aria-hidden />
            <h2 className="mt-3 font-display text-xl font-semibold">You are unsubscribed</h2>
            <p className="mt-1 text-sm text-steel">No further emails will be sent for this journey. The alert topic was deleted.</p>
            <Button asChild variant="secondary" className="mt-4"><Link href="/plan">Plan another journey</Link></Button>
          </div>
        ) : !valid ? (
          <Callout tone="error" title="This unsubscribe link is incomplete">Open the link from your email again, or unsubscribe from My Journeys on the device you subscribed from. SNS&apos;s own unsubscribe link in the email also works.</Callout>
        ) : (
          <>
            <h2 className="font-display text-xl font-semibold">Stop alerts for this journey?</h2>
            <p className="mt-1 text-sm text-steel">Subscription <span className="font-mono text-xs">{sub}</span></p>
            {err ? <Callout className="mt-3" tone="error" title={errorCopy(err).title}>{errorCopy(err).body}</Callout> : null}
            <Button className="mt-4 w-full" variant="danger" onClick={go} disabled={state === "busy"}>{state === "busy" ? "Unsubscribing…" : "Unsubscribe"}</Button>
          </>
        )}
      </div>
    </div>
  );
}
