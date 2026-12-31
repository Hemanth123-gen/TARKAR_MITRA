"""Turns Locust's CSV stats into the JSON the Trust & Scale Centre stores (POST /trust/load-test)."""
import csv
import json
import sys


def main(prefix: str, target: str, users: int, duration: int) -> None:
    rows = list(csv.DictReader(open(f"{prefix}_stats.csv", encoding="utf-8")))
    total = next(r for r in rows if r["Name"] == "Aggregated")
    endpoints = [{"name": r["Name"], "requests": int(r["Request Count"]), "failures": int(r["Failure Count"]),
                  "p50_ms": float(r["50%"] or 0), "p95_ms": float(r["95%"] or 0)}
                 for r in rows if r["Name"] != "Aggregated"]
    print(json.dumps({"tool": "locust", "target": target, "users": users, "duration_s": duration,
                      "requests": int(total["Request Count"]), "failures": int(total["Failure Count"]),
                      "rps": round(float(total["Requests/s"]), 2), "p50_ms": float(total["50%"] or 0),
                      "p95_ms": float(total["95%"] or 0), "endpoints": endpoints}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
