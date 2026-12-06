from __future__ import annotations

import argparse
import json
from pathlib import Path


UTILITY_KEYS = (
    "disease_information_retention",
    "event_information_retention",
)


def _point(method: str, metrics: dict) -> dict:
    return {
        "method": method,
        "span_f1": metrics["span"]["micro_f1"],
        "direct_residual": metrics["masking"]["direct_identifier_residual_rate"],
        "linkage_top1": metrics["linkage"]["document_top1_accuracy"],
        "disease_retention": metrics["utility"]["disease_information_retention"],
        "event_retention": metrics["utility"]["event_information_retention"],
        "latency_seconds_per_document": metrics["mean_seconds_per_document"],
        "failed_documents": metrics["failed_documents"],
    }


def _dominates(left: dict, right: dict) -> bool:
    """Dominance for lower residual and higher F1/utility."""

    left_values = (
        left["span_f1"],
        -left["direct_residual"],
        left["disease_retention"],
        left["event_retention"],
    )
    right_values = (
        right["span_f1"],
        -right["direct_residual"],
        right["disease_retention"],
        right["event_retention"],
    )
    return all(a >= b for a, b in zip(left_values, right_values)) and any(
        a > b for a, b in zip(left_values, right_values)
    )


def analyze(payload: dict) -> dict:
    stages = {}
    for stage, stage_payload in payload["stages"].items():
        points = [
            _point(method, metrics)
            for method, metrics in stage_payload["results"].items()
        ]
        frontier = [
            point["method"]
            for point in points
            if not any(
                other["method"] != point["method"]
                and other["failed_documents"] == 0
                and _dominates(other, point)
                for other in points
            )
        ]
        context_effects = {}
        by_method = {point["method"]: point for point in points}
        for method in by_method:
            if not method.startswith("llm_") or not method.endswith("_context"):
                continue
            blind = method[:-len("_context")] + "_blind"
            if blind not in by_method:
                continue
            context = by_method[method]
            blind_point = by_method[blind]
            context_effects[method] = {
                "span_f1_difference_context_minus_blind": (
                    context["span_f1"] - blind_point["span_f1"]
                ),
                "direct_residual_difference_context_minus_blind": (
                    context["direct_residual"] - blind_point["direct_residual"]
                ),
                "disease_retention_difference_context_minus_blind": (
                    context["disease_retention"] - blind_point["disease_retention"]
                ),
                "event_retention_difference_context_minus_blind": (
                    context["event_retention"] - blind_point["event_retention"]
                ),
            }
        stages[stage] = {
            "points": points,
            "pareto_frontier_methods": sorted(frontier),
            "context_effects": context_effects,
        }
    return {
        "source_manifest": payload["manifest"],
        "dataset": payload["dataset"],
        "stages": stages,
        "interpretation": (
            "Descriptive Pareto and paired-policy analysis. No superiority or "
            "clinical utility claim is made from the small LLM comparison."
        ),
    }


def render_report(result: dict) -> str:
    lines = [
        "# Privacy–utility Pareto and context-policy analysis",
        "",
        "Descriptive analysis of the same held-out documents. Lower direct residual "
        "is better; higher span F1 and information retention are better.",
        "",
    ]
    for stage, stage_result in result["stages"].items():
        lines.extend(
            [
                f"## Stage {stage}",
                "",
                "| Method | Span F1 | Direct residual | Disease retention | Event retention | Linkage top-1 | Latency | Failed |",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for point in stage_result["points"]:
            lines.append(
                f"| {point['method']} | {point['span_f1']:.3f} | "
                f"{point['direct_residual']:.3f} | "
                f"{point['disease_retention']:.3f} | "
                f"{point['event_retention']:.3f} | "
                f"{point['linkage_top1']:.3f} | "
                f"{point['latency_seconds_per_document']:.2f} | "
                f"{point['failed_documents']} |"
            )
        lines.extend(
            [
                "",
                "**Non-dominated methods:** "
                + ", ".join(stage_result["pareto_frontier_methods"]),
                "",
                "| Context policy | Δ Span F1 | Δ Direct residual | Δ Disease retention | Δ Event retention |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for method, effect in stage_result["context_effects"].items():
            lines.append(
                f"| {method} | "
                f"{effect['span_f1_difference_context_minus_blind']:.3f} | "
                f"{effect['direct_residual_difference_context_minus_blind']:.3f} | "
                f"{effect['disease_retention_difference_context_minus_blind']:.3f} | "
                f"{effect['event_retention_difference_context_minus_blind']:.3f} |"
            )
        lines.append("")
    lines.extend(
        [
            "The frontier is descriptive and should be confirmed on the larger "
            "held-out LLM run and, ultimately, an approved external challenge set.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("artifacts/detector_comparison.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/pareto_analysis.json"),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("reports/pareto_analysis.md"),
    )
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    result = analyze(payload)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_report(result), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
