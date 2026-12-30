"""Draw the README charts from the saved evaluation results (no extra packages).

    python evaluation/scripts/plot_results.py

Reads evaluation/results/*latest.json and writes SVG files to docs/evaluation/.
Every number is taken from those files; nothing is entered by hand.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "evaluation" / "results"
OUT = REPO / "docs" / "evaluation"
SETS = [("latest", "Golden", "development"), ("holdout_latest", "Held-out v1", "partly tuned on"),
        ("holdout_v2_latest", "Held-out v2", "single run"), ("holdout_v3_latest", "Held-out v3", "single run")]
CONFIGS = [("A_vector_only", "Vector only", "#257de0"), ("B_bm25_only", "BM25 only", "#f47230"),
           ("C_hybrid_rrf", "Hybrid (RRF)", "#00b894"), ("D_hybrid_rerank", "Hybrid + reranker", "#f2a600")]
INK, MUTED, GRID = "#0f172a", "#64748b", "#e2e8f0"


def text(x, y, s, size=12, fill=INK, anchor="start", weight=400) -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{escape(str(s))}</text>')


def svg(w, h, title, body) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'font-family="system-ui, Segoe UI, Helvetica, Arial, sans-serif"><title>{escape(title)}</title>'
            f'<rect width="{w}" height="{h}" fill="#fff"/>' + "".join(body) + "</svg>\n")


def legend(items, x, y) -> list[str]:
    out = []
    for label, color in items:
        out.append(f'<rect x="{x}" y="{y - 9}" width="10" height="10" rx="2" fill="{color}"/>')
        out.append(text(x + 15, y, label, 12, MUTED))
        x += 30 + 7 * len(label)
    return out


def column(x, y0, w, h, color) -> str:
    r = min(4, h)
    return (f'<path d="M{x:.1f},{y0:.1f} v{-(h - r):.1f} q0,{-r} {r},{-r} h{w - 2 * r:.1f} q{r},0 {r},{r} '
            f'v{h - r:.1f} z" fill="{color}"/>')


def mrr_chart(data) -> str:
    w, left, top, plot_h, bar, gap = 860, 40, 104, 210, 34, 2
    base = top + plot_h
    body = [text(16, 28, "Ranking quality (MRR) by search method", 16, weight=600),
            text(16, 48, "How close to the top the first correct passage appears. 1.0 = always first.", 12, MUTED)]
    body += legend([(n, c) for _, n, c in CONFIGS], 16, 72)
    for v in (0, 0.25, 0.5, 0.75, 1.0):
        y = base - v * plot_h
        body += [f'<line x1="{left}" x2="{w - 16}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}"/>',
                 text(left - 6, y + 4, f"{v:g}", 11, MUTED, "end")]
    slot = (w - 16 - left) / len(data)
    for i, (name, note, res) in enumerate(data):
        x = left + i * slot + (slot - 4 * bar - 3 * gap) / 2
        for key, _, color in CONFIGS:
            v = res["retrieval"][key]["aggregate"]["mrr"]
            body += [column(x, base, bar, v * plot_h, color), text(x + bar / 2, base - v * plot_h - 5, f"{v:.2f}", 11, INK, "middle")]
            x += bar + gap
        cx = left + (i + 0.5) * slot
        n = res["retrieval"]["D_hybrid_rerank"]["aggregate"]["n_questions"]
        body += [text(cx, base + 18, name, 12, INK, "middle", 600), text(cx, base + 34, f"{n} questions, {note}", 11, MUTED, "middle")]
    return svg(w, base + 50, "MRR by search method and question set", body)


def outcome_chart(data) -> str:
    kinds = [("Answered correctly", "#257de0", "#fff"), ("Refused, had an answer", "#f47230", INK),
             ("Refused correctly", "#cbd5e1", INK), ("Wrong or unsupported", "#d03b3b", "#fff")]
    w, left, row = 860, 150, 46
    body = [text(16, 28, "What happened to each question, end to end", 16, weight=600),
            text(16, 48, "Without an LLM: answers are quoted from the policy. Numbers are question counts.", 12, MUTED)]
    body += legend([(k, c) for k, c, _ in kinds], 16, 72)
    y = 92
    for name, _, res in data:
        rows = res["answers"]["per_query"]
        right = sum(r["expected"] == "answer" and r["answered"] and not r["missing_facts"] and r["verified"] for r in rows)
        refused = sum(r["expected"] == "answer" and not r["answered"] for r in rows)
        ok_refusal = sum(r["expected"] == "abstain" and not r["answered"] for r in rows)
        counts = [right, refused, ok_refusal, len(rows) - right - refused - ok_refusal]
        body += [text(left - 10, y + 13, name, 12, INK, "end", 600), text(left - 10, y + 27, f"{len(rows)} questions", 11, MUTED, "end")]
        x, scale = left, (w - 16 - left) / len(rows)
        for (_, color, ink), n in zip(kinds, counts, strict=True):
            if n:
                body += [f'<rect x="{x + 1:.1f}" y="{y}" width="{n * scale - 2:.1f}" height="28" fill="{color}"/>',
                         text(x + n * scale / 2, y + 19, n, 12, ink, "middle", 600)]
                x += n * scale
        y += row
    return svg(w, y + 4, "Answer outcomes by question set", body)


def main() -> None:
    data = [(name, note, json.loads((RESULTS / f"{f}.json").read_text(encoding="utf-8"))) for f, name, note in SETS]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "mrr.svg").write_text(mrr_chart(data), encoding="utf-8", newline="\n")
    (OUT / "answer-outcomes.svg").write_text(outcome_chart(data), encoding="utf-8", newline="\n")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
