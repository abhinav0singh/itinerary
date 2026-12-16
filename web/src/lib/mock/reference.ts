/**
 * SYNTHETIC FIXTURE — reference data for the mock adapter only.
 *
 * Station coordinates are approximate public locations used to draw the corridor.
 * Train timetables below are hand-made fixtures for UI development, NOT the NTES timetable.
 * The real adapter loads stations and timetables from the API (timetable table, A7).
 * Every screen fed by this file shows a "Synthetic fixture" badge.
 */
import type { Station, Train } from "@/lib/corridor";

export const FIXTURE_TIMETABLE_VERSION = "fixture-2026-12-17+00000000";

export const STATIONS: Station[] = [
  { code: "NDLS", name: "New Delhi", city: "Delhi", lat: 28.6428, lon: 77.2197, change_station: false },
  { code: "GZB", name: "Ghaziabad", city: "Ghaziabad", lat: 28.6475, lon: 77.4275, change_station: false },
  { code: "ALJN", name: "Aligarh Jn", city: "Aligarh", lat: 27.8862, lon: 78.0705, change_station: false },
  { code: "TDL", name: "Tundla Jn", city: "Tundla", lat: 27.2096, lon: 78.2357, change_station: false },
  { code: "ETW", name: "Etawah Jn", city: "Etawah", lat: 26.7856, lon: 79.0158, change_station: false },
  { code: "CNB", name: "Kanpur Central", city: "Kanpur", lat: 26.4537, lon: 80.351, change_station: true },
  { code: "LKO", name: "Lucknow Charbagh", city: "Lucknow", lat: 26.8318, lon: 80.9224, change_station: true },
  { code: "LJN", name: "Lucknow Jn", city: "Lucknow", lat: 26.8358, lon: 80.9246, change_station: true },
  { code: "FTP", name: "Fatehpur", city: "Fatehpur", lat: 25.93, lon: 80.81, change_station: false },
  { code: "PRYJ", name: "Prayagraj Jn", city: "Prayagraj", lat: 25.4446, lon: 81.8257, change_station: true },
  { code: "MZP", name: "Mirzapur", city: "Mirzapur", lat: 25.15, lon: 82.57, change_station: false },
  { code: "BSB", name: "Varanasi Jn", city: "Varanasi", lat: 25.327, lon: 82.987, change_station: true },
  { code: "DDU", name: "Pt DD Upadhyaya Jn", city: "Mughalsarai", lat: 25.2783, lon: 83.1194, change_station: false },
  { code: "BXR", name: "Buxar", city: "Buxar", lat: 25.567, lon: 83.9783, change_station: false },
  { code: "ARA", name: "Ara Jn", city: "Ara", lat: 25.556, lon: 84.664, change_station: false },
  { code: "PNBE", name: "Patna Jn", city: "Patna", lat: 25.603, lon: 85.137, change_station: false },
];

const daily = [0, 1, 2, 3, 4, 5, 6];
type S = [string, string | null, string | null, number];
const mk = (number: string, name: string, days: number[], stops: S[], verified = true, last = "2026-12-16"): Train => ({
  number,
  name,
  operating_days: days,
  verified,
  timetable_version: FIXTURE_TIMETABLE_VERSION,
  last_seen_running: last,
  stops: stops.map(([station, sched_arr, sched_dep, day_offset], i) => ({ seq: i + 1, station, sched_arr, sched_dep, day_offset })),
});

export const TRAINS: Train[] = [
  mk("12004", "Lucknow Swarna Shatabdi", daily, [
    ["NDLS", null, "06:10", 0],
    ["ALJN", "07:56", "07:58", 0],
    ["ETW", "09:38", "09:40", 0],
    ["CNB", "11:08", "11:13", 0],
    ["LKO", "12:35", null, 0],
  ]),
  mk("12560", "Shiv Ganga Express", daily, [
    ["NDLS", null, "20:05", 0],
    ["ALJN", "22:28", "22:30", 0],
    ["CNB", "01:10", "01:20", 1],
    ["FTP", "02:30", "02:32", 1],
    ["PRYJ", "03:45", "03:55", 1],
    ["BSB", "07:00", null, 1],
  ]),
  mk("12394", "Sampoorna Kranti Express", [0, 2, 4, 5], [
    ["NDLS", null, "17:30", 0],
    ["CNB", "22:35", "22:40", 0],
    ["PRYJ", "01:10", "01:15", 1],
    ["DDU", "03:45", "03:55", 1],
    ["BXR", "05:08", "05:10", 1],
    ["ARA", "05:53", "05:55", 1],
    ["PNBE", "06:50", null, 1],
  ]),
  mk("12310", "Patna Rajdhani Express", daily, [
    ["NDLS", null, "17:10", 0],
    ["CNB", "21:58", "22:03", 0],
    ["PRYJ", "00:23", "00:28", 1],
    ["DDU", "02:45", "02:55", 1],
    ["PNBE", "05:30", null, 1],
  ]),
  mk("04403", "Kanpur–Varanasi Winter Special", daily, [
    ["CNB", null, "02:40", 0],
    ["FTP", "03:43", "03:45", 0],
    ["PRYJ", "05:15", "05:20", 0],
    ["MZP", "06:48", "06:50", 0],
    ["BSB", "08:10", null, 0],
  ]),
  mk("14119", "Kanpur–Varanasi Intercity", daily, [
    ["CNB", null, "13:00", 0],
    ["FTP", "14:00", "14:02", 0],
    ["PRYJ", "15:25", "15:30", 0],
    ["BSB", "18:40", null, 0],
  ]),
  mk("15204", "Lucknow–Patna Intercity", [0, 1, 2, 3, 4], [
    ["LKO", null, "14:50", 0],
    ["BSB", "20:20", "20:30", 0],
    ["DDU", "21:20", "21:30", 0],
    ["BXR", "22:40", "22:42", 0],
    ["PNBE", "01:05", null, 1],
  ]),
  mk("12420", "Gomti Express", daily, [
    ["NDLS", null, "12:20", 0],
    ["ALJN", "14:18", "14:20", 0],
    ["ETW", "16:18", "16:20", 0],
    ["CNB", "18:25", "18:30", 0],
    ["LKO", "20:05", null, 0],
  ]),
  mk(
    "04019",
    "Fog Relief Special",
    [1, 3],
    [
      ["NDLS", null, "22:15", 0],
      ["CNB", "04:10", "04:20", 1],
      ["PRYJ", "07:05", "07:10", 1],
      ["BSB", "10:30", null, 1],
    ],
    false,
    "2026-12-01",
  ),
];

export const stationByCode = (code: string) => STATIONS.find((s) => s.code === code);
export const trainByNumber = (n: string) => TRAINS.find((t) => t.number === n);

/** The corridor line, west to east, for map drawing. */
export const CORRIDOR_LINE = ["NDLS", "GZB", "ALJN", "TDL", "ETW", "CNB", "FTP", "PRYJ", "MZP", "BSB", "DDU", "BXR", "ARA", "PNBE"];
export const LUCKNOW_SPUR = ["CNB", "LKO", "BSB"];

export const stationName = (code: string) => stationByCode(code)?.name ?? code;
