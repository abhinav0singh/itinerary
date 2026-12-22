"""Compare a re-run alert_eval.json with the original development report, field by field.

  python -m eval.ari.compare_repro --rerun <alert_eval.json> --original reports/alert_eval_dev_baseline.json --out <json>

Writes only equality flags and the two records hashes; it reads no data files.
"""
from __future__ import annotations

import argparse
import json

from eval.ari.isolation import sha256_file


def compare(rerun: dict, original: dict) -> dict:
    keys = sorted(set(rerun) | set(original))
    fields = {k: (k in rerun and k in original and rerun[k] == original[k]) for k in keys}
    return {"fields_equal": fields, "all_equal": all(fields.values()),
            "records_sha256": {"rerun": rerun.get("records_sha256"), "original": original.get("records_sha256")}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rerun", required=True)
    ap.add_argument("--original", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    res = compare(json.load(open(a.rerun)), json.load(open(a.original)))
    res["files_sha256"] = {"rerun": sha256_file(a.rerun), "original": sha256_file(a.original)}
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    print(json.dumps({"all_equal": res["all_equal"]}))
    return 0 if res["all_equal"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
