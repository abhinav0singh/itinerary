"use client";
/**
 * Replay Lab (R6 / D01, P0). Reads replays only through snapshotAt(), so nothing after the
 * playhead can reach the screen. Three lanes stay visually distinct: Observed, Simulated feed,
 * FARE prediction (V4 "Replay screen").
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play, RotateCcw, SkipBack, SkipForward, History, FlaskConical } from "lucide-react";
import { api } from "@/lib/api";
import type { ReplayIndex, ReplayResponse, ScenarioId } from "@/lib/contracts/replay";
import { bounds, snapshotAt } from "@/lib/replay/snapshot";
import { istDateLong, istStamp, istTime, toMs, humanAge } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Callout, Skeleton } from "@/components/ui/misc";
import { errorCopy } from "@/lib/api/errors";
import { ObservedLane, FeedLane, FareLane } from "./lanes";
import { RiskTimeline } from "./risk-timeline";
import { AlertLog, AlertStateRail } from "./alert-log";
import { stationName } from "@/lib/mock/reference";
import { LiveLine } from "./live-line";
import { OutcomeCard } from "./outcome-card";
import { cn } from "@/lib/utils";

const SCENARIOS: { id: ScenarioId; label: string; hint: string }[] = [
  { id: "base", label: "Normal", hint: "Updates arrive 5–30 min late" },
  { id: "slow", label: "Slow updates", hint: "Updates arrive 15–60 min late" },
  { id: "patchy", label: "Patchy", hint: "More updates missing" },
  { id: "degraded", label: "Poor", hint: "Slow and half missing" },
];
const SPEEDS = [1, 4, 12] as const; // replay steps per second

export function ReplayLab() {
  const [index, setIndex] = useState<ReplayIndex | null>(null);
  const [replayId, setReplayId] = useState<string | null>(null);
  const [scenario, setScenario] = useState<ScenarioId>("base");
  const [replay, setReplay] = useState<ReplayResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(false);
  const [tau, setTau] = useState<number>(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>(4);

  useEffect(() => {
    api
      .replays()
      .then((r) => {
        // Featured replays first (missed before held), then the rest in index order.
        const rank = (x: ReplayIndex["replays"][number]) => (x.featured ? (x.outcome === "missed" ? 0 : 1) : 2);
        const sorted = { ...r.data, replays: [...r.data.replays].sort((a, b) => rank(a) - rank(b)) };
        setIndex(sorted);
        if (sorted.replays[0]) setReplayId(sorted.replays[0].replay_id);
      })
      .catch(setError);
  }, []);

  const load = useCallback(async (id: string, sc: ScenarioId, keepTau: boolean) => {
    setLoading(true);
    setError(null);
    try {
      const r = (await api.replay(id, sc)).data;
      setReplay(r);
      const b = bounds(r);
      setTau((t) => (keepTau && t >= b.start && t <= b.end ? t : b.start));
    } catch (e) {
      setError(e);
      setReplay(null);
    } finally {
      setLoading(false);
    }
  }, []);

  const prevId = useRef<string | null>(null);
  useEffect(() => {
    if (!replayId) return;
    const same = prevId.current === replayId;
    prevId.current = replayId;
    setPlaying(false);
    load(replayId, scenario, same);
  }, [replayId, scenario, load]);

  const b = replay ? bounds(replay) : null;
  const snap = useMemo(() => (replay ? snapshotAt(replay, tau) : null), [replay, tau]);

  // Playback clock: advances τ on the 15-minute grid; stops at the end.
  useEffect(() => {
    if (!playing || !b) return;
    const id = setInterval(() => {
      setTau((t) => {
        const n = t + b.step;
        if (n >= b.end) {
          setPlaying(false);
          return b.end;
        }
        return n;
      });
    }, 1000 / speed);
    return () => clearInterval(id);
  }, [playing, speed, b]);

  const stepBy = (n: number) => b && setTau((t) => Math.min(b.end, Math.max(b.start, t + n * b.step)));
  const reset = () => {
    setPlaying(false);
    if (b) setTau(b.start);
  };

  // Keyboard: space play/pause, ←/→ step, Home reset.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (e.target as HTMLElement)?.isContentEditable) return;
      if (e.key === " ") {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (e.key === "ArrowRight") stepBy(e.shiftKey ? 4 : 1);
      else if (e.key === "ArrowLeft") stepBy(e.shiftKey ? -4 : -1);
      else if (e.key === "Home") reset();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const selected = index?.replays.find((r) => r.replay_id === replayId);
  const connectionMs = replay?.journey.connection_time
    ? toMs(replay.journey.connection_time)
    : replay?.stops?.find((s) => s.leg === 2 && s.station === replay.journey.change)?.sched_dep
      ? toMs(replay.stops!.find((s) => s.leg === 2 && s.station === replay.journey.change)!.sched_dep!)
      : null;
  const toChange = connectionMs !== null ? Math.round((connectionMs - tau) / 60_000) : null;

  return (
    <div className="mx-auto flex max-w-[1400px] flex-col gap-5 p-4 lg:p-6">
      {/* Mandatory banner (V4) */}
      <div role="note" className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-fog/40 bg-fog/[0.07] px-4 py-2.5 text-sm">
        <History className="size-4 text-fog" aria-hidden />
        <strong className="font-semibold text-winter">{replay?.banner ?? "Historical replay: simulated feed, not live data"}</strong>
        {replay?.synthetic && (
          <span className="inline-flex items-center gap-1 rounded border border-signal/40 bg-signal/10 px-1.5 py-px text-[11px] font-semibold uppercase tracking-wider text-signal">
            <FlaskConical className="size-3" aria-hidden /> Synthetic sample, not a real journey
          </span>
        )}
      </div>

      {/* Replay chooser */}
      <section aria-labelledby="pick" className="relative isolate flex flex-col gap-4 overflow-hidden rounded-[1.75rem] border border-white/10 bg-[#0d1419] p-5 md:p-7">
        <div className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_88%_28%,rgba(119,215,208,.1),transparent_34%)]" />
        <div className="min-w-0">
          <p className="mb-3 flex items-center gap-2 font-mono text-[10px] tracking-[.2em] text-[#77d7d0]"><History className="size-3.5" /> JOURNEY REPLAY / 04</p>
          <h2 id="pick" className="font-display text-3xl font-medium tracking-[-.035em] text-white md:text-4xl">
            {(replay?.journey.title ?? selected?.title ?? "Replay Lab").replace(/^SYNTHETIC:\s*/, "")}
          </h2>
          {replay && (
            <p className="mt-1 text-sm text-steel">
              {Math.round(replay.journey.scheduled_slack_min)} min to change at {stationName(replay.journey.change)} · {replay.journey.service_date}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="pick-journey" className="text-sm text-steel">
            Journey
          </label>
          {index ? (
            <select
              id="pick-journey"
              value={replayId ?? ""}
              onChange={(e) => setReplayId(e.target.value)}
              className="h-10 max-w-full rounded-lg border border-line bg-graphite px-3 text-sm text-winter"
            >
              {index.replays.map((r) => (
                <option key={r.replay_id} value={r.replay_id}>
                  {r.featured ? (r.outcome === "missed" ? "★ Missed: " : "★ Held: ") : r.outcome === "missed" ? "Missed: " : r.outcome === "connected" ? "Held: " : ""}
                  {r.title.replace(/^SYNTHETIC:\s*/, "")} · {r.service_date ?? r.window}
                  {r.synthetic ? " · synthetic" : ""}
                </option>
              ))}
            </select>
          ) : (
            !error && <Skeleton className="h-10 w-72" />
          )}
        </div>
      </section>

      {error ? (
        <Callout tone="error" title={errorCopy(error).title} action={replayId && <Button size="sm" variant="secondary" onClick={() => load(replayId, scenario, false)}>Retry</Button>}>
          {errorCopy(error).body}
        </Callout>
      ) : null}

      {/* Scenario + transport */}
      <section aria-label="Playback" className="rounded-xl border border-line bg-graphite p-4">
        <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
          <Tabs value={scenario} onValueChange={(v) => setScenario(v as ScenarioId)}>
            <TabsList aria-label="Feed scenario">
              {SCENARIOS.map((s) => (
                <TabsTrigger key={s.id} value={s.id} title={s.hint}>
                  {s.label}
                </TabsTrigger>
              ))}
            </TabsList>
          </Tabs>
          {replay?.scenario_params && (
            <p className="sr-only">
              Reporting latency{" "}
              {replay.scenario_params.latency_min.min !== null ? `${replay.scenario_params.latency_min.min}–${replay.scenario_params.latency_min.max} min` : "empirical (E2)"}
              {replay.scenario_params.latency_source === "placeholder" && " (placeholder until measured)"} · missing reports {Math.round(replay.scenario_params.missing_share * 100)}% · seed {replay.seed}
            </p>
          )}
        </div>

        <div className="mt-4 flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="flex items-center gap-1.5">
            <Button size="icon" variant="secondary" onClick={reset} aria-label="Reset to start" disabled={!replay}>
              <RotateCcw />
            </Button>
            <Button size="icon" variant="secondary" onClick={() => stepBy(-1)} aria-label="Back 15 minutes" disabled={!replay}>
              <SkipBack />
            </Button>
            <Button size="icon" onClick={() => setPlaying((p) => !p)} aria-label={playing ? "Pause" : "Play"} disabled={!replay || (snap?.ended ?? false)}>
              {playing ? <Pause /> : <Play />}
            </Button>
            <Button size="icon" variant="secondary" onClick={() => stepBy(1)} aria-label="Forward 15 minutes" disabled={!replay}>
              <SkipForward />
            </Button>
            <div className="ml-2 flex rounded-lg border border-line p-0.5" role="radiogroup" aria-label="Playback speed">
              {SPEEDS.map((s) => (
                <button key={s} role="radio" aria-checked={speed === s} onClick={() => setSpeed(s)} className={cn("rounded-md px-2 py-1 text-xs tabular", speed === s ? "bg-graphite-2 text-winter" : "text-steel")}>
                  {s === 1 ? "1×" : s === 4 ? "4×" : "12×"}
                </button>
              ))}
            </div>
          </div>

          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <label htmlFor="scrub" className="sr-only">
              Replay time
            </label>
            {b && (
              <input
                id="scrub"
                type="range"
                min={b.start}
                max={b.end}
                step={b.step}
                value={tau}
                onChange={(e) => {
                  setPlaying(false);
                  setTau(Number(e.target.value));
                }}
                aria-valuetext={istStamp(new Date(tau).toISOString())}
                className="h-2 w-full cursor-pointer appearance-none rounded-full bg-graphite-2 accent-[var(--signal)]"
              />
            )}
            {b && <ScrubMarks replay={replay!} b={b} connectionMs={connectionMs} />}
          </div>

          <div className="shrink-0 text-right">
            <p className="font-display text-xl font-semibold tabular">{replay ? `${istTime(new Date(tau).toISOString())} IST` : "—"}</p>
            <p className="text-xs text-steel tabular">
              {replay ? istDateLong(new Date(tau).toISOString()) : ""}
              {toChange !== null && (toChange > 0 ? ` · change in ${humanAge(toChange)}` : ` · change ${humanAge(-toChange)} ago`)}
            </p>
          </div>
        </div>
        <p className="sr-only">Space plays or pauses. Arrow keys step 15 minutes, with Shift one hour. Home resets.</p>
      </section>

      {loading && !replay && <Skeleton className="h-96 w-full" />}

      {replay && snap && (
        <>
          {snap.ended && snap.frame?.outcome && <OutcomeCard replay={replay} snap={snap} />}

          <LiveLine replay={replay} snap={snap} />

          <div className="grid gap-4 xl:grid-cols-[1.35fr_1fr]">
            <RiskTimeline replay={replay} snap={snap} connectionMs={connectionMs} />
            <div className="flex flex-col gap-4">
              <AlertStateRail state={snap.frame?.alert.state ?? "watching"} />
              <AlertLog history={snap.history} />
            </div>
          </div>

          <details className="group rounded-xl border border-line bg-graphite">
            <summary className="cursor-pointer list-none px-5 py-4 text-sm font-medium text-winter">
              <span className="mr-2 inline-block transition-transform group-open:rotate-90">›</span>
              Step by step: what happened, what the app saw, what it said
            </summary>
            <div className="grid gap-4 p-4 pt-0 lg:grid-cols-3">
              <ObservedLane replay={replay} snap={snap} />
              <FeedLane replay={replay} snap={snap} />
              <FareLane replay={replay} snap={snap} />
            </div>
          </details>
        </>
      )}
    </div>
  );
}

function ScrubMarks({ replay, b, connectionMs }: { replay: ReplayResponse; b: { start: number; end: number }; connectionMs: number | null }) {
  const pos = (ms: number) => `${((ms - b.start) / (b.end - b.start)) * 100}%`;
  const dep = replay.stops?.find((s) => s.leg === 1 && s.sched_dep)?.sched_dep;
  const marks = [
    dep ? { at: toMs(dep), label: "Departs" } : null,
    connectionMs ? { at: connectionMs, label: "Change" } : null,
  ].filter(Boolean) as { at: number; label: string }[];
  return (
    <div className="relative h-4 text-[10px] text-steel" aria-hidden>
      {marks.map((m) => (
        <span key={m.label} className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: pos(m.at) }}>
          <span className="mx-auto block h-1.5 w-px bg-steel/60" />
          {m.label}
        </span>
      ))}
    </div>
  );
}
