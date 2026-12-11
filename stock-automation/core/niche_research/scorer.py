"""Niche scoring and ranking.

This module does NOT perform web research itself — Claude (running the
skill) does that with its own WebSearch/WebFetch tools, because that is
the agentic part only the LLM can do well. This module takes the
*structured findings* Claude wrote to a JSON file and applies the fixed,
auditable scoring rubric from the spec:

    demand               30%
    competition_opportunity 20%   (higher score = LESS saturated)
    commercial_usefulness   20%
    visual_differentiation  15%
    production_feasibility  15%

Each sub-score must be an integer 0-100 that Claude assigns based on its
research (search volume signals, buyer intent, number of existing similar
collections it found, etc.) and justifies with `evidence` text. This
module just does the arithmetic and ranking deterministically, so the
ranking itself is reproducible and not re-litigated by the LLM each run.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

WEIGHTS = {
    "demand": 0.30,
    "competition_opportunity": 0.20,
    "commercial_usefulness": 0.20,
    "visual_differentiation": 0.15,
    "production_feasibility": 0.15,
}

REQUIRED_SCORE_FIELDS = tuple(WEIGHTS)


@dataclass
class NicheCandidate:
    name: str
    category: str
    scores: dict[str, int]
    evidence: dict[str, str] = field(default_factory=dict)
    seasonal_window: str | None = None
    notes: str = ""

    def validate(self) -> None:
        missing = [f for f in REQUIRED_SCORE_FIELDS if f not in self.scores]
        if missing:
            raise ValueError(f"Niche '{self.name}' missing score fields: {missing}")
        for field_name, value in self.scores.items():
            if not isinstance(value, (int, float)) or not (0 <= value <= 100):
                raise ValueError(
                    f"Niche '{self.name}' field '{field_name}' must be 0-100, got {value}"
                )

    @property
    def weighted_score(self) -> float:
        return round(sum(self.scores[k] * WEIGHTS[k] for k in WEIGHTS), 2)


def load_candidates(path: str | Path) -> list[NicheCandidate]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    candidates = []
    for entry in data["candidates"]:
        c = NicheCandidate(
            name=entry["name"],
            category=entry["category"],
            scores=entry["scores"],
            evidence=entry.get("evidence", {}),
            seasonal_window=entry.get("seasonal_window"),
            notes=entry.get("notes", ""),
        )
        c.validate()
        candidates.append(c)
    return candidates


def rank_candidates(candidates: list[NicheCandidate]) -> list[dict]:
    ranked = sorted(candidates, key=lambda c: c.weighted_score, reverse=True)
    out = []
    for i, c in enumerate(ranked, start=1):
        out.append(
            {
                "rank": i,
                "name": c.name,
                "category": c.category,
                "weighted_score": c.weighted_score,
                "scores": c.scores,
                "evidence": c.evidence,
                "seasonal_window": c.seasonal_window,
                "notes": c.notes,
            }
        )
    return out


def select_top_niche(candidates: list[NicheCandidate], exclude: set[str] | None = None) -> dict:
    """Pick the strongest opportunity, skipping niches whose collection was
    already produced recently (idempotency: `exclude` is the set of niche
    names already present in the submission tracker for this marketplace)."""
    exclude = exclude or set()
    ranked = rank_candidates(candidates)
    for entry in ranked:
        if entry["name"] not in exclude:
            return entry
    raise RuntimeError(
        "All researched niches have already been produced for this marketplace. "
        "Provide fresh niche candidates or clear the exclude list."
    )


def write_ranking_report(ranked: list[dict], out_path: str | Path) -> None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"ranked_niches": ranked}, f, indent=2, ensure_ascii=False)
