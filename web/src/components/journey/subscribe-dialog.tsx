"use client";
import { useState } from "react";
import Link from "next/link";
import { MailCheck, Copy, Check } from "lucide-react";
import { api } from "@/lib/api";
import type { JourneyRequest, SubscribeResponse } from "@/lib/contracts";
import { useSubs } from "@/lib/store";
import { errorCopy } from "@/lib/api/errors";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/misc";
import { istStamp } from "@/lib/time";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

/** Email subscription (R11–R13, A6). Only sub_id + token are kept on this device, never the email. */
export function SubscribeDialog({ open, onOpenChange, journey }: { open: boolean; onOpenChange: (o: boolean) => void; journey: JourneyRequest }) {
  const add = useSubs((s) => s.add);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const [done, setDone] = useState<SubscribeResponse | null>(null);
  const [copied, setCopied] = useState(false);
  const valid = EMAIL.test(email) && email.length <= 254;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!valid || busy) return;
    setBusy(true);
    setErr(null);
    try {
      const r = (await api.subscribe(journey, email.trim())).data;
      add({ sub_id: r.sub_id, token: r.unsubscribe_token, label: `${journey.from} → ${journey.change} → ${journey.to} · ${journey.leg1_train}/${journey.leg2_train} · ${journey.date}`, journey, created_at: new Date().toISOString(), expires_at: r.expires_at });
      setDone(r);
      setEmail("");
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { onOpenChange(o); if (!o) { setDone(null); setErr(null); } }}>
      <DialogContent title={done ? "Confirm your email" : "Watch this journey"} description={done ? undefined : "Get an email when the connection risk changes on new evidence, and an all-clear when it drops."}>
        {done ? (
          <div className="space-y-4">
            <Callout tone="info" title="One more step">
              {done.message} Until you confirm, the state is <strong>pending</strong> and nothing is sent. Unconfirmed requests expire after 48 hours.
            </Callout>
            <div className="rounded-lg border border-line bg-obsidian/50 p-3">
              <p className="text-xs text-steel">Your unsubscribe token, shown once. It is saved on this device for My Journeys and is also in every alert email.</p>
              <div className="mt-2 flex items-center gap-2">
                <code className="min-w-0 flex-1 truncate font-mono text-xs">{done.unsubscribe_token}</code>
                <Button size="sm" variant="secondary" onClick={() => { navigator.clipboard?.writeText(done.unsubscribe_token); setCopied(true); setTimeout(() => setCopied(false), 1500); }}>
                  {copied ? <Check /> : <Copy />} {copied ? "Copied" : "Copy"}
                </Button>
              </div>
            </div>
            <p className="text-xs text-steel">Watching ends {istStamp(done.expires_at)}. Alerts are delivered at least once; a rare duplicate shows the same alert id.</p>
            <Button asChild className="w-full">
              <Link href="/monitor">
                <MailCheck /> Go to My Journeys
              </Link>
            </Button>
          </div>
        ) : (
          <form onSubmit={submit} className="space-y-4" noValidate>
            <div>
              <label htmlFor="sub-email" className="mb-1.5 block text-xs font-medium text-steel">
                Email address
              </label>
              <input
                id="sub-email"
                type="email"
                inputMode="email"
                autoComplete="email"
                maxLength={254}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                aria-invalid={email.length > 3 && !valid ? true : undefined}
                aria-describedby="sub-privacy"
                className="h-11 w-full rounded-lg border border-line bg-obsidian/60 px-3 text-sm focus:border-signal focus:outline-none"
                placeholder="you@example.com"
              />
              {email.length > 3 && !valid && <p className="mt-1 text-xs text-disruption">Enter a valid email address.</p>}
            </div>
            <ul id="sub-privacy" className="space-y-1 text-xs text-steel">
              <li>Your address goes only to Amazon SNS for delivery; Fog Mode stores a salted hash, never the address.</li>
              <li>Alerts need new evidence (a new live reading or forecast), so re-checks of the same data never email you.</li>
              <li>Watching ends 48 hours after the journey. Unsubscribe any time from the email or My Journeys.</li>
            </ul>
            {err ? <Callout tone="error" title={errorCopy(err).title}>{errorCopy(err).body}</Callout> : null}
            <Button type="submit" className="w-full" disabled={!valid || busy}>
              {busy ? "Sending…" : "Send confirmation email"}
            </Button>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
