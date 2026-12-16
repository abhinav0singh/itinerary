/**
 * UI corridor model: stations with coordinates and trains with full stop times.
 * Built from GET /v1/corridor (real adapter) or the labelled fixture (mock adapter).
 */
import type { Corridor } from "@/lib/contracts";
import { STATIONS as FIXTURE_STATIONS } from "@/lib/mock/reference";

export type Station = { code: string; name: string; city: string; lat: number; lon: number; change_station: boolean; name_hi?: string | null };
export type TimetableStop = { seq: number; station: string; sched_arr: string | null; sched_dep: string | null; day_offset: number };
export type Train = {
  number: string;
  name: string;
  /** 0 = Monday … 6 = Sunday */
  operating_days: number[];
  verified: boolean;
  timetable_version: string;
  last_seen_running: string | null;
  stops: TimetableStop[];
};
export type CorridorModel = { stations: Station[]; trains: Train[]; timetable_version: string; synthetic: boolean };

const DAY = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;

export function fromApi(c: Corridor): CorridorModel {
  const stations: Station[] = c.stations.map((s) => {
    const fx = FIXTURE_STATIONS.find((f) => f.code === s.code);
    return {
      code: s.code,
      name: s.name,
      name_hi: s.name_hi,
      city: fx?.city ?? s.name,
      lat: s.lat ?? fx?.lat ?? NaN,
      lon: s.lon ?? fx?.lon ?? NaN,
      change_station: c.change_stations.includes(s.code),
    };
  });
  const trains: Train[] = c.trains.map((t) => ({
    number: t.number,
    name: t.name,
    verified: t.verified,
    operating_days: t.running_days ? t.running_days.map((d) => DAY.indexOf(d)) : [0, 1, 2, 3, 4, 5, 6],
    timetable_version: c.timetable_version,
    last_seen_running: t.latest_observed_run ?? null,
    stops: t.stops.map((code, i) => {
      const tm = t.times?.find((x) => x.station === code);
      return { seq: i + 1, station: code, sched_arr: tm?.arr ?? null, sched_dep: tm?.dep ?? null, day_offset: tm?.day_offset ?? 0 };
    }),
  }));
  return { stations, trains, timetable_version: c.timetable_version, synthetic: false };
}
