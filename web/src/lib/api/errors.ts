export type ApiErrorCode =
  | "bad_request" | "invalid_station" | "invalid_train" | "invalid_date" | "not_running" | "cancelled" | "no_connection"
  | "forbidden" | "not_found" | "throttled" | "model_unavailable" | "internal" | "network" | "contract" | "not_configured";

export class ApiError extends Error {
  constructor(public code: ApiErrorCode, message: string, public status: number, public details?: unknown) {
    super(message);
  }
}

/** Plain-language, actionable copy for each error (R16). */
export function errorCopy(e: unknown): { title: string; body: string; retry: boolean; editJourney: boolean } {
  const err = e instanceof ApiError ? e : new ApiError("internal", e instanceof Error ? e.message : "Unknown error", 0);
  switch (err.code) {
    case "network":
      return { title: "Can't reach Fog Mode", body: "Check your connection and try again. Nothing was changed.", retry: true, editJourney: false };
    case "not_configured":
      return { title: "Live service not connected", body: "This copy of Fog Mode is not connected to its API, so it shows nothing rather than sample data.", retry: false, editJourney: false };
    case "throttled":
      return { title: "Too many requests", body: "The service limits requests to protect its data budget. Wait a few seconds and retry.", retry: true, editJourney: false };
    case "model_unavailable":
      return { title: "Prediction service unavailable", body: "The model could not be loaded, so Fog Mode shows nothing rather than a guess. Timetable facts are still correct; try again shortly.", retry: true, editJourney: false };
    case "contract":
      return { title: "Unexpected response", body: "The server answered in a format this page does not understand, so the result is hidden. This is a bug on our side.", retry: true, editJourney: false };
    case "not_running":
    case "no_connection":
    case "invalid_station":
    case "invalid_train":
    case "invalid_date":
    case "cancelled":
      return { title: "This journey can't be checked", body: err.message, retry: false, editJourney: true };
    case "forbidden":
      return { title: "Link not valid", body: err.message, retry: false, editJourney: false };
    case "not_found":
      return { title: "Not found", body: err.message, retry: false, editJourney: false };
    default:
      return { title: "Something went wrong", body: err.message, retry: true, editJourney: false };
  }
}
