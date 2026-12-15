#!/usr/bin/env python3
"""Emit a machine-readable synthetic FSCP topology comparison."""
import argparse
import json

from fscp.architecture_scenarios import build_architecture_scenarios


def build_report(duration_ns: int) -> dict:
    if type(duration_ns) is not int or duration_ns <= 0:
        raise ValueError("duration_ns must be a positive integer")

    candidates = []
    for scenario in build_architecture_scenarios():
        result = scenario.simulator.run(start_ns=0, end_ns=duration_ns)
        candidates.append({
            "name": scenario.name,
            "description": scenario.description,
            "source_ids": list(scenario.source_ids),
            "totals": {
                "arrivals": result.total_arrivals,
                "completed": result.total_completed,
                "dropped": result.total_dropped,
                "deadline_misses": result.total_deadline_misses,
                "makespan_ns": result.makespan_ns,
            },
            "sources": [
                {
                    "source_id": item.source_id,
                    "arrivals": item.arrivals,
                    "completed": item.completed,
                    "dropped": item.dropped,
                    "deadline_misses": item.deadline_misses,
                    "max_end_to_end_ns": item.max_end_to_end_ns,
                    "max_total_queue_wait_ns": item.max_total_queue_wait_ns,
                }
                for item in result.source_metrics
            ],
            "resources": [
                {
                    "resource_id": item.resource_id,
                    "completed_stages": item.completed_stages,
                    "dropped_transfers": item.dropped_transfers,
                    "max_queue_depth": item.max_queue_depth,
                    "max_queue_wait_ns": item.max_queue_wait_ns,
                    "busy_time_ns": item.busy_time_ns,
                    "utilization_ppm": item.utilization_ppm,
                }
                for item in result.resource_metrics
            ],
        })

    return {
        "model": "synthetic-discrete-event-topology-trade-study",
        "duration_ns": duration_ns,
        "interpretation": (
            "Normalized synthetic workload only; not measured hardware data, "
            "aircraft requirements, timing guarantees, or a flight-safety claim."
        ),
        "candidates": candidates,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration-ns", type=int, default=2_000)
    args = parser.parse_args()
    print(json.dumps(build_report(args.duration_ns), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
