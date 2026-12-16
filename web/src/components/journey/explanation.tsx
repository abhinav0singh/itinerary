"use client";
import { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import type { Explanation as Ex, JourneyRequest, RiskResponse } from "@/lib/contracts";
import { Spinner } from "@/components/ui/misc";

/**
 * Grounded explanation (E10 / D03 / D04). The API rewords response fields only (Bedrock, with a
 * deterministic template fallback); the UI labels which one produced the text.
 */
export function Explanation({ req, risk }: { req: JourneyRequest; risk: RiskResponse }) {
  const [lang, setLang] = useState<"en" | "hi">("en");
  const [ex, setEx] = useState<Ex | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    setEx(null);
    setFailed(false);
    api
      .explain(req, lang, risk)
      .then((r) => alive && setEx(r.data))
      .catch(() => alive && setFailed(true));
    return () => {
      alive = false;
    };
  }, [req, risk, lang]);

  return (
    <section aria-label="Explanation" className="rounded-xl border border-line bg-graphite p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="flex items-center gap-2 font-display text-sm font-semibold">
          <Sparkles className="size-4 text-signal" aria-hidden /> In plain words
        </p>
        <div className="flex rounded-md border border-line p-0.5 text-xs" role="radiogroup" aria-label="Language">
          {(["en", "hi"] as const).map((l) => (
            <button key={l} role="radio" aria-checked={lang === l} onClick={() => setLang(l)} className={"rounded px-2 py-0.5 " + (lang === l ? "bg-graphite-2 text-winter" : "text-steel")}>
              {l === "en" ? "English" : "हिन्दी"}
            </button>
          ))}
        </div>
      </div>
      {ex ? (
        <>
          <p className="mt-2 text-sm leading-relaxed text-winter/90" lang={ex.lang}>
            {ex.text}
          </p>
          <p className="mt-2 text-[11px] text-steel">
            {ex.source === "bedrock" ? `Worded by Amazon Bedrock${ex.bedrock_model ? ` (${ex.bedrock_model})` : ""} from the result fields only; numbers checked against the result.` : "Deterministic template from the result fields."} Train facts are never translated or changed.
          </p>
        </>
      ) : failed ? (
        <p className="mt-2 text-sm text-steel">The explanation is unavailable right now. The result above is complete without it.</p>
      ) : (
        <Spinner className="mt-2" label="Writing explanation" />
      )}
    </section>
  );
}
