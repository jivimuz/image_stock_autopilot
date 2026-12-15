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

# Per-marketplace niche research & asset-type rules:
# - Adobe Stock & Shutterstock: high demand (>=75), low competition (>=70),
#   asset type may be AI image ("ai_image") or vector ("vector").
# - Envato: MUST be vector graphics ("vector") only, with strong demand &
#   low competition.
MARKETPLACE_RESEARCH_RULES: dict[str, dict] = {
    "adobe": {
        "allowed_asset_types": ("ai_image", "vector"),
        "require_asset_type": False,
        "min_demand": 75,
        "min_competition_opportunity": 70,
    },
    "shutterstock": {
        "allowed_asset_types": ("ai_image", "vector"),
        "require_asset_type": False,
        "min_demand": 75,
        "min_competition_opportunity": 70,
    },
    "envato": {
        "allowed_asset_types": ("vector",),
        "require_asset_type": True,
        "min_demand": 70,
        "min_competition_opportunity": 65,
    },
    "vecteezy": {
        "allowed_asset_types": ("vector", "ai_image"),
        "require_asset_type": False,
        "min_demand": 75,
        "min_competition_opportunity": 70,
    },
    "etsy": {
        "allowed_asset_types": ("vector", "ai_image"),
        "require_asset_type": False,
        "min_demand": 75,
        "min_competition_opportunity": 70,
    },
    "magnific": {
        "allowed_asset_types": ("vector", "ai_image"),
        "require_asset_type": False,
        "min_demand": 75,
        "min_competition_opportunity": 70,
    },
}


@dataclass
class NicheCandidate:
    name: str
    category: str
    scores: dict[str, int]
    evidence: dict[str, str] = field(default_factory=dict)
    seasonal_window: str | None = None
    notes: str = ""
    asset_type: str | None = None  # "ai_image" | "vector" | "photo" | etc.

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
            asset_type=entry.get("asset_type"),
        )
        c.validate()
        candidates.append(c)
    return candidates


def check_marketplace_niche_rules(candidate: NicheCandidate, marketplace: str) -> list[str]:
    """Validate a niche candidate against per-marketplace research rules:
    - Adobe & Shutterstock: high demand (>=75), low competition (>=70),
      asset_type in ("ai_image", "vector").
    - Envato: asset_type MUST be "vector", with demand >=70 and
      competition_opportunity >=65.
    """
    mp = marketplace.strip().lower()
    rules = MARKETPLACE_RESEARCH_RULES.get(mp)
    if not rules:
        return []

    violations: list[str] = []
    allowed = rules["allowed_asset_types"]
    asset_type = (candidate.asset_type or "").strip().lower() or None

    if rules["require_asset_type"] and not asset_type:
        violations.append(
            f"{mp} requires 'asset_type' to be set explicitly (allowed: {', '.join(allowed)})."
        )
    elif asset_type and asset_type not in allowed:
        violations.append(
            f"asset_type '{asset_type}' is not allowed for {mp} (allowed: {', '.join(allowed)})."
        )

    demand = candidate.scores.get("demand", 0)
    comp = candidate.scores.get("competition_opportunity", 0)
    if demand < rules["min_demand"]:
        violations.append(
            f"demand score {demand} is below {mp}'s high-demand minimum ({rules['min_demand']})."
        )
    if comp < rules["min_competition_opportunity"]:
        violations.append(
            f"competition_opportunity score {comp} is below {mp}'s low-competition minimum "
            f"({rules['min_competition_opportunity']})."
        )
    return violations


def rank_candidates(
    candidates: list[NicheCandidate],
    marketplace: str | None = None,
) -> list[dict]:
    ranked = sorted(candidates, key=lambda c: c.weighted_score, reverse=True)
    out = []
    for i, c in enumerate(ranked, start=1):
        entry = {
            "rank": i,
            "name": c.name,
            "category": c.category,
            "asset_type": c.asset_type,
            "weighted_score": c.weighted_score,
            "scores": c.scores,
            "evidence": c.evidence,
            "seasonal_window": c.seasonal_window,
            "notes": c.notes,
        }
        if marketplace:
            entry["rule_violations"] = check_marketplace_niche_rules(c, marketplace)
        out.append(entry)
    return out


def select_top_niche(
    candidates: list[NicheCandidate],
    exclude: set[str] | None = None,
    marketplace: str | None = None,
    enforce_rules: bool = False,
) -> dict:
    """Pick the strongest opportunity, skipping niches whose collection was
    already produced recently (idempotency: `exclude` is the set of niche
    names already present in the submission tracker for this marketplace).
    When `marketplace` and `enforce_rules=True` are passed, candidates that
    violate `MARKETPLACE_RESEARCH_RULES[marketplace]` are skipped."""
    exclude = exclude or set()
    ranked = rank_candidates(candidates, marketplace=marketplace)
    for entry in ranked:
        if entry["name"] in exclude:
            continue
        if enforce_rules and marketplace and entry.get("rule_violations"):
            continue
        return entry
    if enforce_rules and marketplace:
        raise RuntimeError(
            f"No niche candidates satisfied {marketplace}'s research rules "
            f"({MARKETPLACE_RESEARCH_RULES.get(marketplace)}). Research fresh "
            "high-demand, low-competition niches matching the allowed asset types."
        )
    raise RuntimeError(
        "All researched niches have already been produced for this marketplace. "
        "Provide fresh niche candidates or clear the exclude list."
    )


def write_ranking_report(ranked: list[dict], out_path: str | Path) -> None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"ranked_niches": ranked}, f, indent=2, ensure_ascii=False)
