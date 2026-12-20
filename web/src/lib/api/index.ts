/**
 * The one API surface the UI uses. Two adapters:
 *  - "api":  the deployed Fog Mode API (API Gateway + Lambda), when NEXT_PUBLIC_API_BASE_URL is set
 *  - "mock": labelled synthetic fixtures (lib/mock), for development and as a demo fallback
 * Every response is parsed with the shared zod contracts. No API keys ever live in browser code.
 */
import { z } from "zod";
import {
  ApiErrorBody, Corridor, Explanation, Health, JourneyRequest, RiskResponse, SubscribeResponse, SubscriptionStatus,
  type Sourced,
} from "@/lib/contracts";
import { ReplayIndex, ReplayResponse, type ScenarioId } from "@/lib/contracts/replay";
import { EvalReport } from "@/lib/contracts/eval";
import { fromApi, type CorridorModel } from "@/lib/corridor";
import { checkReplay } from "@/lib/replay/snapshot";
import { ApiError } from "./errors";
import * as mock from "@/lib/mock/api";


export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/$/, "");
/**
 * Synthetic fixtures run only when asked for: NEXT_PUBLIC_DEMO_MODE=on, or a development/test
 * build with no API configured. A production build with no API URL does NOT fall back to
 * fixtures: every call fails with "not_configured" and the pages show their unavailable state.
 * A failing API never switches to fixtures either.
 */
export const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "on";
export const API_MODE: "api" | "mock" | "offline" =
  DEMO_MODE ? "mock" : API_BASE ? "api" : process.env.NODE_ENV === "production" ? "offline" : "mock";
/** Where eval/report.json is served (S3/CloudFront or the app's public folder). */
export const EVAL_URL = process.env.NEXT_PUBLIC_EVAL_REPORT_URL ?? "/eval/report.json";
/** Where precomputed replays live in mock mode (the replay engine's sample output). */
const STATIC_REPLAYS = "/replays";

const stamp = <T,>(data: T, source: "api" | "mock"): Sourced<T> => ({ data, source, receivedAt: new Date().toISOString() });

async function call<T>(schema: z.ZodType<T>, path: string, init?: RequestInit): Promise<T> {
  if (API_MODE === "offline") throw new ApiError("not_configured", "This build has no Fog Mode API configured.", 0);
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...init, headers: { "content-type": "application/json", ...(init?.headers ?? {}) } });
  } catch {
    throw new ApiError("network", "Could not reach the Fog Mode API.", 0);
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const parsed = ApiErrorBody.safeParse(body);
    if (parsed.success) throw new ApiError(parsed.data.error.code, parsed.data.error.message, res.status, parsed.data.error.details);
    throw new ApiError(res.status === 429 ? "throttled" : res.status === 503 ? "model_unavailable" : "internal", `HTTP ${res.status}`, res.status);
  }
  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    console.error("Contract violation on", path, parsed.error.issues);
    throw new ApiError("contract", "Response did not match the API contract.", res.status, parsed.error.issues);
  }
  return parsed.data;
}

export const api = {
  mode: API_MODE,

  async corridor(): Promise<Sourced<CorridorModel>> {
    if (API_MODE === "mock") return stamp(mock.mockCorridor(), "mock");
    return stamp(fromApi(await call(Corridor, "/v1/corridor")), "api");
  },

  async risk(req: JourneyRequest): Promise<Sourced<RiskResponse>> {
    const body = JourneyRequest.parse(req);
    if (API_MODE === "mock") return stamp(RiskResponse.parse(await mock.mockRisk(body)), "mock");
    return stamp(await call(RiskResponse, "/v1/journeys/risk", { method: "POST", body: JSON.stringify(body) }), "api");
  },

  async explain(req: JourneyRequest, lang: "en" | "hi", current?: RiskResponse): Promise<Sourced<Explanation>> {
    if (API_MODE === "mock") return stamp(await mock.mockExplain(current ?? (await mock.mockRisk(req)), lang), "mock");
    return stamp(await call(Explanation, "/v1/journeys/explain", { method: "POST", body: JSON.stringify({ ...req, lang }) }), "api");
  },

  async subscribe(journey: JourneyRequest, email: string, lang: "en" | "hi" = "en"): Promise<Sourced<SubscribeResponse>> {
    if (API_MODE === "mock") return stamp(await mock.mockSubscribe(journey, email), "mock");
    return stamp(await call(SubscribeResponse, "/v1/subscriptions", { method: "POST", body: JSON.stringify({ journey, email, lang }) }), "api");
  },

  async subscription(id: string, token: string): Promise<Sourced<SubscriptionStatus>> {
    if (API_MODE === "mock") return stamp(await mock.mockGetSubscription(id, token), "mock");
    return stamp(await call(SubscriptionStatus, `/v1/subscriptions/${encodeURIComponent(id)}`, { headers: { "X-Subscription-Token": token } }), "api");
  },

  async unsubscribe(id: string, token: string): Promise<Sourced<SubscriptionStatus>> {
    if (API_MODE === "mock") return stamp(await mock.mockUnsubscribe(id, token), "mock");
    return stamp(await call(SubscriptionStatus, `/v1/subscriptions/${encodeURIComponent(id)}`, { method: "DELETE", headers: { "X-Subscription-Token": token } }), "api");
  },

  async health(): Promise<Sourced<Health>> {
    if (API_MODE === "mock") return stamp(Health.parse(await mock.mockHealth()), "mock");
    return stamp(await call(Health, "/v1/health"), "api");
  },

  async replays(): Promise<Sourced<ReplayIndex>> {
    if (API_MODE === "mock") {
      const fromEngine = await fetchStatic(ReplayIndex, `${STATIC_REPLAYS}/index.json`);
      const own = await mock.mockReplayIndex();
      return stamp({ replays: [...(fromEngine?.replays ?? []), ...own.replays] }, "mock");
    }
    return stamp(await call(ReplayIndex, "/v1/replays"), "api");
  },

  async replay(id: string, scenario: ScenarioId): Promise<Sourced<ReplayResponse>> {
    if (API_MODE === "mock") {
      const r = id.startsWith("fx-") ? await mock.mockReplay(id, scenario) : await fetchStatic(ReplayResponse, `${STATIC_REPLAYS}/${id}/${scenario}.json`);
      if (!r) throw new ApiError("not_found", "Replay not found.", 404);
      return stamp(checkReplay(ReplayResponse.parse(r)), "mock");
    }
    return stamp(checkReplay(await call(ReplayResponse, `/v1/replays/${encodeURIComponent(id)}?scenario=${scenario}`)), "api");
  },

  /** null = no evaluation artifact yet → the page shows "unavailable". */
  async evalReport(): Promise<EvalReport | null> {
    const r = await fetchStatic(EvalReport, EVAL_URL);
    if (r && r.status === "available") return r;
    return null;
  },
};

async function fetchStatic<T>(schema: z.ZodType<T>, url: string): Promise<T | null> {
  try {
    const res = await fetch(url, { cache: "no-store" });
    if (!res.ok) return null;
    const parsed = schema.safeParse(await res.json());
    if (!parsed.success) {
      console.error("Contract violation in", url, parsed.error.issues);
      throw new ApiError("contract", `File ${url} does not match its contract.`, 200, parsed.error.issues);
    }
    return parsed.data;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    return null;
  }
}
