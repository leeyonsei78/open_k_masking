"""Draw the manuscript figures (PNG, 300 dpi) into paper/eswa/figures/.

TM values are read from repository artifacts and D61 values from the PR #6 branch
(see CI_REF); the open-vocabulary values are
copied from reports/open_vocab.md (dictionary, mean of 3 seeds) and
reports/open_vocab_external.md (external tools, seed 20261205), stage 3.
Run from the repository root: python paper/eswa/make_figures.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})


def fig1() -> None:
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 50)
    ax.axis("off")

    def box(x, y, w, h, text, fc="#ffffff"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6",
                                    fc=fc, ec="#333333", lw=0.9))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=8)

    def arrow(x1, y1, x2, y2):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                     mutation_scale=10, lw=0.9, color="#333333"))

    box(1, 20, 13, 10, "Korean text\n(STT transcript,\nnote)", "#f2f2f2")
    box(20, 36, 18, 9, "Digit regex\nTrain-only dictionary", "#e8f0fb")
    box(20, 23, 18, 9, "Korean-numeral\nnormalizer (+guard)", "#e8f0fb")
    box(20, 10, 18, 9, "Public NER / PII\nLocal LLM (spans only)", "#e8f0fb")
    ax.text(29, 3.5, "Detectors return\n(label, start, end)", ha="center", fontsize=7.5)
    box(44, 21, 15, 12, "Purpose policy\nP1–P5, uniform\n(mask / keep sets)", "#fdf1dc")
    box(64, 21, 14, 12, "Deterministic\nvault\n(label, value) →\npseudonym", "#e6f4ea")
    box(83, 30, 15, 10, "T0 reader:\nresidual, over-\nmasking, utility", "#fbe9e9")
    box(83, 12, 15, 12, "T1 linker:\nindependent\nprofiles, top-k,\nTRIR", "#fbe9e9")
    arrow(15.5, 25, 19, 40.5)
    arrow(15.5, 25, 19, 27.5)
    arrow(15.5, 25, 19, 14.5)
    for y in (40.5, 27.5, 14.5):
        arrow(39.5, y, 43.2, 27)
    arrow(60.2, 27, 63.2, 27)
    arrow(79.2, 28, 82.2, 35)
    arrow(79.2, 26, 82.2, 18)
    ax.text(71, 15.5, "Masked text", ha="center", fontsize=7.5)
    fig.tight_layout()
    fig.savefig(OUT / "fig1_pipeline.png", dpi=300)
    plt.close(fig)


def fig2() -> None:
    methods = ["Regex +\ndictionary", "spaCy", "HF PII\nNER", "Presidio\n+ HF"]
    f1_closed = [0.886, 0.216, 0.333, 0.508]
    f1_open = [0.651, 0.217, 0.331, 0.505]
    link_closed = [0.025, 0.637, 0.647, 0.647]
    link_open = [0.994, 0.618, 0.665, 0.665]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.9))
    x = range(len(methods))
    w = 0.38
    for ax, closed, opened, title in (
        (axes[0], f1_closed, f1_open, "Span F1 (higher is better)"),
        (axes[1], link_closed, link_open, "Linkage top-1, context masking\n(lower is better)"),
    ):
        ax.bar([i - w / 2 for i in x], closed, w, label="Closed vocabulary", color="#4c72b0")
        ax.bar([i + w / 2 for i in x], opened, w, label="Open vocabulary", color="#dd8452")
        ax.set_xticks(list(x))
        ax.set_xticklabels(methods)
        ax.set_ylim(0, 1.05)
        ax.set_title(title, fontsize=9)
        ax.grid(axis="y", lw=0.3)
    axes[0].legend(fontsize=7.5, loc="upper right")
    fig.tight_layout()
    fig.savefig(OUT / "fig2_open_vocab.png", dpi=300)
    plt.close(fig)


def fig3() -> None:
    tm = json.loads((ROOT / "artifacts/tm_stt/tm_stt_baseline_results.json").read_text(encoding="utf-8"))
    det = tm["deterministic"]
    pts = []
    names = {"regex_baseline": "Digit regex", "korean_num_norm_regex": "Normalizer",
             "korean_num_norm_regex_raw": "Normalizer, guard off",
             "purpose_policy_oracle": "Gold oracle"}
    markers = {"regex_baseline": "s", "korean_num_norm_regex": "o",
               "korean_num_norm_regex_raw": "^", "purpose_policy_oracle": "D"}
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    for method, label in names.items():
        for policy, colour in (("uniform_direct", "#4c72b0"), ("uniform_numeric_all", "#c44e52"),
                               ("P3", "#55a868")):
            r = det[method][policy]
            x = r["business_masked_rate"]
            y = r["required_unmasked_rate"]
            ax.scatter(x, y, marker=markers[method], color=colour, s=34, edgecolor="black", lw=0.4)
            pts.append((label, policy, x, y))
    for policy, colour in (("uniform_direct", "#4c72b0"), ("uniform_numeric_all", "#c44e52"),
                           ("P3 (underwriting)", "#55a868")):
        ax.scatter([], [], color=colour, label=policy, s=30)
    for method, label in names.items():
        ax.scatter([], [], marker=markers[method], color="white", edgecolor="black", label=label, s=30)
    ax.set_xlabel("Business numbers deleted (over-masking)")
    ax.set_ylabel("Policy-required masks left unmasked")
    ax.set_xlim(-0.03, 1.0)
    ax.set_ylim(-0.03, 1.0)
    ax.grid(lw=0.3)
    ax.legend(fontsize=6.5, loc="center right", ncol=1)
    fig.tight_layout()
    fig.savefig(OUT / "fig3_tm_tradeoff.png", dpi=300)
    plt.close(fig)


CI_REF = "origin/claude/add-confidence-intervals-vvpkzm"  # PR #6; D61 rerun with dialogue CIs


def load_eval(tag: str) -> dict:
    """Read eval_<tag>.json from the working tree if present, else from CI_REF."""
    path = ROOT / f"artifacts/aihub_counsel/eval_{tag}.json"
    import subprocess
    try:
        text = subprocess.run(["git", "-C", str(ROOT), "show", f"{CI_REF}:artifacts/aihub_counsel/eval_{tag}.json"],
                              check=True, capture_output=True, text=True).stdout
    except subprocess.CalledProcessError:
        text = path.read_text(encoding="utf-8")
    return json.loads(text)


def fig4() -> None:
    allm = load_eval("d61")["methods"]
    direct = load_eval("d61_direct")["methods"]
    fig, ax = plt.subplots(figsize=(5.6, 3.6))
    points = [
        ("Digit regex", allm["regex_baseline"], (6, -12)),
        ("Normalizer, numeric-all", allm["korean_num_norm_regex"], (6, -12)),
        ("Guard off, numeric-all", allm["korean_num_norm_regex_raw"], (-95, -14)),
        ("Normalizer, identifier-only", direct["korean_num_norm_regex"], (8, 4)),
    ]
    for label, method, offset in points:
        s = method["views"]["pronunciation"]["summary"]
        bx = s["business_like"]["masked_any_rate"]
        ax.scatter(bx, s["identifier_like"]["residual_rate"], marker="o", s=45,
                   color="#4c72b0", edgecolor="black", lw=0.4)
        ax.scatter(bx, s["bracket_digit_runs"]["residual_rate"], marker="s", s=45,
                   color="#dd8452", edgecolor="black", lw=0.4)
        ax.annotate(label, (bx, s["bracket_digit_runs"]["residual_rate"]),
                    textcoords="offset points", xytext=offset, fontsize=7)
    ax.scatter([], [], marker="o", color="#4c72b0", label="Identifier-like pairs (n=4,287)")
    ax.scatter([], [], marker="s", color="#dd8452", label="Bracketed digit runs (n=2,313)")
    ax.set_xlabel("Business-like numbers masked (n=165,957)")
    ax.set_ylabel("Residual (any digit readable)")
    ax.set_xlim(-0.05, 1.0)
    ax.set_ylim(0, 1.05)
    ax.grid(lw=0.3)
    ax.legend(fontsize=7, loc="lower left")
    fig.tight_layout()
    fig.savefig(OUT / "fig4_d61_tradeoff.png", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    fig1()
    fig2()
    fig3()
    fig4()
    print("figures written to", OUT)
