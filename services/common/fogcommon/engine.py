"""Model loading (versioned, pinned by MODEL_VERSION) and the A8 baseline engine.

S3 layout:  s3://<bucket>/models/<version>/manifest.json  (+ the files it names)

manifest.json
{
  "version": "baseline-v1",
  "engine": "baseline" | "fare",
  "files": {"model": "baseline.json"},          # relative to the version prefix
  "evidence_cap": "probability" | "band" | "facts",
  "variant_caps": {"primary": "...", "no_weather": "...", "h1_sameday": "...", "baseline": "..."},
  "gates": {"G1": "pass|fail|pending", "G3": "...", "G4": "...", "G5": "..."},
  "fog_proxy": {"intercept": -3.1, "coef": {"dewpoint_spread_min": -0.8, "rh_max": 0.05,
                 "wind_min": -0.4, "low_cloud_max": 0.01, "fog_code_any": 1.2},
                 "band_low_max": 0.2, "band_high_min": 0.5},      # optional; absent or G3 != pass -> fog hidden
  "pairs": ["12302-15017-CNB", ...],              # optional frozen population with >= 8 dev days
  "git_commit": "...", "data_hash": "...", "created_at": "...", "calibration": "platt"
}

baseline.json (written by the model pipeline from development data only)
{
  "delay": {"<train>|<station>|arr": {"p10": 0, "p50": 22, "p90": 95, "n": 7, "as_of": "2026-12-15"},
            "<train>|<station>|dep": {...}},
  "default_delay": {"p10": 0, "p50": 15, "p90": 120},
  "b1": {"intercept": 0.0, "slack": -0.03, "leg1_delay": 0.04}
}
"""

from __future__ import annotations

import json
import math
import os
import threading
from typing import Optional

from fare.serving_api import Engine, LegPrediction, ModelUnavailable, Prediction, Query
from fogcommon import aws

LOCAL_DIR = "/tmp/models"


class Manifest(dict):
    @property
    def version(self) -> str:
        return self["version"]

    def cap_for(self, variant: str, horizon: Optional[str] = None) -> str:
        """Highest evidence level for this prediction. 'primary'/'no_weather' are the
        per-horizon models, so their cap comes from evidence_levels_by_horizon when the
        manifest has it (G4/G5 are decided per horizon); other variants from variant_caps."""
        by_h = self.get("evidence_levels_by_horizon") or {}
        if variant in ("primary", "no_weather") and horizon in by_h:
            return by_h[horizon]
        caps = self.get("variant_caps") or {}
        return caps.get(variant) or self.get("evidence_cap", "facts")

    @property
    def fog_enabled(self) -> bool:
        g3 = (self.get("gates") or {}).get("G3", "pending")
        return bool(self.get("fog_proxy")) and g3 == "pass"

    def fog_score(self, features: Optional[dict]) -> Optional[float]:
        fp = self.get("fog_proxy")
        if not fp or features is None:
            return None
        z = float(fp.get("intercept", 0.0))
        for k, w in (fp.get("coef") or {}).items():
            if features.get(k) is None:
                return None
            z += float(w) * float(features[k])
        return 1.0 / (1.0 + math.exp(-z))

    def fog_band(self, score: Optional[float]) -> Optional[str]:
        if score is None:
            return None
        fp = self.get("fog_proxy") or {}
        if score < float(fp.get("band_low_max", 0.2)):
            return "low"
        if score > float(fp.get("band_high_min", 0.5)):
            return "high"
        return "medium"


def _sigmoid(z: float) -> float:
    if z < -40:
        return 0.0
    if z > 40:
        return 1.0
    return 1.0 / (1.0 + math.exp(-z))


class BaselineEngine:
    """A8 baseline engine (development-data fits written by the model pipeline):

    * leg delays: last-7-run median per (train, station) with its p10/p90;
    * without live state: B1 logistic on scheduled slack and leg 1's last-7 median delay
      (variant 'baseline');
    * with a fresh leg-1 live reading within 12 h: 'b1_live' logistic over sched_slack_run_min,
      live_delay, hrs_to_change, live_x_hrs, l1_med7, l2_med7 (variant 'h0_live').
    A missing history key means no prediction (facts), never a default guess.
    """

    def __init__(self, manifest: Manifest, model: dict):
        self.manifest = manifest
        self.version = manifest.version
        try:
            self.delay = model["delay"]
            b1 = model["b1"]
            self.b1 = (float(b1["intercept"]), float(b1["slack"]), float(b1["leg1_delay"]))
            bl = model.get("b1_live")
            self.b1_live = None if not bl else (float(bl["intercept"]), {k: float(v) for k, v in bl["coef"].items()})
        except (KeyError, TypeError, ValueError) as e:
            raise ModelUnavailable(f"baseline model invalid: {e}")
        self.pairs = set(manifest.get("pairs") or [])

    def _hist(self, train: str, station: str, kind: str) -> Optional[dict]:
        h = self.delay.get(f"{train}|{station}|{kind}")
        return h if h and h.get("p50") is not None else None

    def predict(self, q: Query) -> Prediction:
        l1, l2 = q.legs
        h1 = self._hist(l1.train, l1.at, "arr")
        h2 = self._hist(l2.train, l2.at, "dep")
        notes = []
        if h2 is None and not l2.origin_is_at:
            h2 = self._hist(l2.train, l2.at, "arr")  # departure delay taken as arrival delay (V4)
            notes.append("departure_from_arrival")
        pair_known = (not self.pairs) or (q.pair_id in self.pairs)
        if h1 is None or h2 is None:
            empty = LegPrediction(None, None, None)
            return Prediction(None, [empty, empty], "baseline", pair_known=False, notes=notes + ["no_history"])

        legs = [LegPrediction(h1.get("p10"), h1["p50"], h1.get("p90")), LegPrediction(h2.get("p10"), h2["p50"], h2.get("p90"))]
        live = l1.live
        use_live = (
            self.b1_live is not None and live is not None and live.fresh and live.hrs_to_change is not None
            and (l1.scheduled - q.t).total_seconds() <= 12 * 3600
        )
        if use_live:
            a, c = self.b1_live
            x = {
                "sched_slack_run_min": q.slack_min,
                "live_delay": live.delay_min,
                "hrs_to_change": live.hrs_to_change,
                "live_x_hrs": live.delay_min * live.hrs_to_change,
                "l1_med7": h1["p50"],
                "l2_med7": h2["p50"],
            }
            p = _sigmoid(a + sum(c[k] * x[k] for k in c))
            shift = live.delay_min - h1["p50"]
            legs[0] = LegPrediction(
                None if h1.get("p10") is None else max(h1["p10"] + shift, live.delay_min - 30),
                float(live.delay_min),
                None if h1.get("p90") is None else h1["p90"] + shift,
            )
            return Prediction(p, legs, "h0_live", pair_known=pair_known, used_live=True, notes=notes)
        a, b_slack, b_d1 = self.b1
        p = _sigmoid(a + b_slack * q.slack_min + b_d1 * h1["p50"])
        return Prediction(p, legs, "baseline", pair_known=pair_known, used_live=False, notes=notes)


# ------------------------------------------------------------------------- loading

_lock = threading.Lock()
_loaded: dict = {}


def _fetch(bucket: str, key: str, dest: str) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    aws.client("s3").download_file(bucket, key, dest)


def load(bucket: str, version: str) -> tuple[Manifest, Engine]:
    """Load once per container. Any problem raises ModelUnavailable (-> HTTP 503)."""
    with _lock:
        if version in _loaded:
            return _loaded[version]
        base = f"models/{version}"
        local = os.path.join(LOCAL_DIR, version)
        try:
            _fetch(bucket, f"{base}/manifest.json", os.path.join(local, "manifest.json"))
            with open(os.path.join(local, "manifest.json"), encoding="utf-8") as f:
                manifest = Manifest(json.load(f))
            if manifest.get("version") != version:
                raise ModelUnavailable(f"manifest version {manifest.get('version')!r} != pinned {version!r}")
            hashes = manifest.get("files_sha256") or {}
            for name, rel in (manifest.get("files") or {}).items():
                dest = os.path.join(local, rel)
                _fetch(bucket, f"{base}/{rel}", dest)
                want = hashes.get(rel) or hashes.get(name)
                if want:
                    import hashlib

                    with open(dest, "rb") as fh:
                        got = hashlib.sha256(fh.read()).hexdigest()
                    if got != want:
                        raise ModelUnavailable(f"{rel} sha256 mismatch")
        except ModelUnavailable:
            raise
        except Exception as e:  # noqa: BLE001
            raise ModelUnavailable(f"model files for {version} not readable: {type(e).__name__}")

        kind = manifest.get("engine")
        if kind == "baseline":
            with open(os.path.join(local, manifest["files"]["model"]), encoding="utf-8") as f:
                engine: Engine = BaselineEngine(manifest, json.load(f))
        elif kind == "fare":
            try:
                from fare.serving import load_engine  # provided by the model package
            except ImportError as e:
                raise ModelUnavailable(f"fare engine not packaged: {e}")
            engine = load_engine(manifest, local)
        else:
            raise ModelUnavailable(f"unknown engine {kind!r}")
        _loaded[version] = (manifest, engine)
        return manifest, engine


def clear() -> None:
    _loaded.clear()
