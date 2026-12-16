"use client";
/** My Journeys (R11–R13, E06, E14): subscription states, alert history, unsubscribe. */
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { BellRing, Mail, ShieldCheck, RefreshCw, Trash2, FlaskConical } from "lucide-react";
import { api, API_MODE } from "@/lib/api";
import type { SubscriptionStatus } from "@/lib/contracts";
import { useSubs, type SavedSub } from "@/lib/store";
import { ApiError, errorCopy } from "@/lib/api/errors";
import { mockAdvance, mockConfirm } from "@/lib/mock/api";
import { istStamp } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Callout, Skeleton } from "@/components/ui/misc";
import { Dialog, DialogContent } from "@/components/ui/dialog";

const STATE: Record<SubscriptionStatus["state"], { label: string; tone: "neutral" | "reliable" | "medium" | "disruption" | "signal" | "fog"; text: string }> = {
  pending: { label: "Pending confirmation", tone: "signal", text: "Confirm the AWS email to start watching. Nothing is sent before that; unconfirmed requests expire after 48 hours." },
  watching: { label: "Watching", tone: "fog", text: "Confirmed. You will get an email if the risk rises on new evidence." },
  elevated: { label: "Elevated", tone: "medium", text: "Risk is rising. An alert follows only if a second, distinct observation confirms it." },
  alerted: { label: "Alerted", tone: "disruption", text: "An alert was sent. Consider the alternatives for leg 2." },
  cleared: { label: "Cleared", tone: "reliable", text: "Risk dropped on two distinct observations; an all-clear was sent." },
  closed: { label: "Closed", tone: "neutral", text: "No longer watching (journey ended, train cancelled or unsubscribed)." },
  expired: { label: "Expired", tone: "neutral", text: "The confirmation link was not used within 48 hours, so the request was deleted." },
};

export function Monitor() {
  const subs = useSubs((s) => s.subs);
  return (
    <div className="mx-auto flex max-w-[960px] flex-col gap-5 p-4 lg:p-6">
      <div>
        <h2 className="font-display text-2xl font-semibold tracking-tight">My Journeys</h2>
        <p className="mt-1 text-sm text-steel">Journeys you watch from this device. Only the subscription id and unsubscribe token are stored here, never your email address.</p>
      </div>
      {subs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-line p-8 text-center">
          <BellRing className="mx-auto size-8 text-steel" aria-hidden />
          <p className="mt-2 font-medium">You are not watching any journeys</p>
          <p className="mt-1 text-sm text-steel">Open a journey and choose “Watch this journey” to get email alerts.</p>
          <Button asChild className="mt-4"><Link href="/journey">Go to Journey Intelligence</Link></Button>
        </div>
      ) : (
        subs.map((s) => <SubCard key={s.sub_id} sub={s} />)
      )}
      <p className="text-xs text-steel">Alert policy: an alert needs new evidence (a new live reading or a new forecast issue). Re-checking the same cached data never sends an email. At most three alerts per journey, at least an hour apart. Delivery is at-least-once, so a rare duplicate can arrive; it carries the same alert id.</p>
    </div>
  );
}

function SubCard({ sub }: { sub: SavedSub }) {
  const remove = useSubs((s) => s.remove);
  const [st, setSt] = useState<SubscriptionStatus | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setErr(null);
    try { setSt((await api.subscription(sub.sub_id, sub.token)).data); } catch (e) { setErr(e); } finally { setLoading(false); }
  }, [sub]);
  useEffect(() => { load(); }, [load]);

  const unsubscribe = async () => {
    setBusy(true);
    try { setSt((await api.unsubscribe(sub.sub_id, sub.token)).data); setConfirmOpen(false); } catch (e) { setErr(e); setConfirmOpen(false); } finally { setBusy(false); }
  };

  const gone = err instanceof ApiError && err.code === "not_found";
  const meta = st ? STATE[st.state] : null;
  return (
    <section aria-label={sub.label} className="rounded-xl border border-line bg-graphite p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium">{sub.label}</p>
          <p className="font-mono text-[11px] text-steel">{sub.sub_id}</p>
        </div>
        <div className="flex items-center gap-2">
          {meta && <Badge tone={meta.tone}>{meta.label}</Badge>}
          <Button size="icon" variant="ghost" onClick={load} aria-label="Refresh status" disabled={loading}><RefreshCw className={loading ? "animate-spin" : ""} /></Button>
        </div>
      </div>

      {loading && !st && <Skeleton className="mt-3 h-16" />}
      {gone ? (
        <Callout className="mt-3" tone="info" title="This subscription no longer exists" action={<Button size="sm" variant="secondary" onClick={() => remove(sub.sub_id)}>Remove from this device</Button>}>
          It expired or was closed on the server (for example through the unsubscribe link in an email).
        </Callout>
      ) : err ? (
        <Callout className="mt-3" tone="error" title={errorCopy(err).title} action={<Button size="sm" variant="secondary" onClick={load}>Retry</Button>}>{errorCopy(err).body}</Callout>
      ) : null}

      {st && meta && (
        <>
          <p className="mt-3 text-sm text-steel">{meta.text}{st.closed_reason ? ` Reason: ${st.closed_reason.replaceAll("_", " ")}.` : ""}</p>
          <dl className="mt-3 grid grid-cols-2 gap-y-1 text-xs sm:grid-cols-4">
            <dt className="text-steel">Alerts sent</dt><dd className="tabular">{st.alerts_sent} of 3</dd>
            <dt className="text-steel">Watching until</dt><dd className="tabular">{istStamp(st.expires_at)}</dd>
          </dl>
          <div className="mt-4">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-steel">Alert history</p>
            {st.alerts === undefined ? (
              <p className="mt-1 text-sm text-steel">History not available from the service; only the latest alert time is known{st.last_alert_at ? ` (${istStamp(st.last_alert_at)})` : ""}.</p>
            ) : st.alerts.length === 0 ? (
              <p className="mt-1 text-sm text-steel">No alerts so far.</p>
            ) : (
              <ol className="mt-2 space-y-1.5">
                {st.alerts.map((a) => (
                  <li key={a.alert_id} className="flex items-start gap-2 text-sm">
                    {a.kind === "all_clear" ? <ShieldCheck className="mt-0.5 size-4 text-reliable" aria-hidden /> : <Mail className="mt-0.5 size-4 text-disruption" aria-hidden />}
                    <span>{a.kind === "all_clear" ? "All-clear email" : "Alert email"} · {istStamp(a.at)} <span className="font-mono text-[11px] text-steel">{a.alert_id}</span></span>
                  </li>
                ))}
              </ol>
            )}
            <p className="mt-2 text-[11px] text-steel">Delivery status shown is what the service recorded; Fog Mode cannot see whether an email reached your inbox.</p>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {st.state !== "closed" && st.state !== "expired" && <Button size="sm" variant="danger" onClick={() => setConfirmOpen(true)}><Trash2 /> Unsubscribe</Button>}
            {(st.state === "closed" || st.state === "expired") && <Button size="sm" variant="ghost" onClick={() => remove(sub.sub_id)}>Remove from this device</Button>}
            {API_MODE === "mock" && st.state === "pending" && <Button size="sm" variant="secondary" onClick={() => { mockConfirm(sub.sub_id); load(); }}><FlaskConical /> Simulate email confirmation</Button>}
            {API_MODE === "mock" && ["watching", "elevated", "alerted"].includes(st.state) && <Button size="sm" variant="secondary" onClick={() => { mockAdvance(sub.sub_id); load(); }}><FlaskConical /> Simulate next state</Button>}
          </div>
        </>
      )}
      <Dialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <DialogContent title="Stop watching this journey?" description="This deletes the alert topic and closes the subscription. You will not receive further emails for it.">
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setConfirmOpen(false)}>Keep watching</Button>
            <Button variant="danger" onClick={unsubscribe} disabled={busy}>{busy ? "Unsubscribing…" : "Unsubscribe"}</Button>
          </div>
        </DialogContent>
      </Dialog>
    </section>
  );
}
