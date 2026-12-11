"""Builds a commercially coherent image collection (shot list) for a
selected niche.

Like the niche scorer, this module does not invent creative content
itself — it validates and structures the shot list that Claude drafts
(visual consistency + distinct commercial use-case per shot), and
enforces the "avoid excessive variations of the same composition" rule
mechanically: no two shots in a collection may share the same
(subject, composition, angle) fingerprint.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Shot:
    shot_id: str
    subject: str                 # e.g. "professional working from home"
    use_case: str                # e.g. "corporate blog hero image"
    composition: str             # e.g. "medium shot, rule-of-thirds, desk left"
    camera_angle: str            # e.g. "eye-level, 35mm equivalent"
    lighting: str                # e.g. "soft natural window light, morning"
    negative_space: str          # e.g. "right third clear for text overlay"
    aspect_ratios: list[str]
    prompt: str
    negative_prompt: str = ""

    def fingerprint(self) -> tuple[str, str, str]:
        return (self.subject.strip().lower(), self.composition.strip().lower(), self.camera_angle.strip().lower())


@dataclass
class Collection:
    niche: str
    category: str
    shots: list[Shot] = field(default_factory=list)

    def validate(self, min_shots: int = 5) -> list[str]:
        problems = []
        if len(self.shots) < min_shots:
            problems.append(f"Collection has {len(self.shots)} shots, minimum is {min_shots}.")

        seen_fp: dict[tuple, str] = {}
        seen_use_cases: dict[str, str] = {}
        for shot in self.shots:
            fp = shot.fingerprint()
            if fp in seen_fp:
                problems.append(
                    f"Shot '{shot.shot_id}' duplicates subject/composition/angle of "
                    f"'{seen_fp[fp]}' — excessive variation of the same composition."
                )
            else:
                seen_fp[fp] = shot.shot_id

            uc = shot.use_case.strip().lower()
            if uc in seen_use_cases:
                problems.append(
                    f"Shot '{shot.shot_id}' has the same commercial use case as "
                    f"'{seen_use_cases[uc]}' ('{shot.use_case}'). Each shot needs a "
                    "distinct commercial use case."
                )
            else:
                seen_use_cases[uc] = shot.shot_id
        return problems


def load_collection(path: str | Path) -> Collection:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    shots = [Shot(**s) for s in data["shots"]]
    return Collection(niche=data["niche"], category=data["category"], shots=shots)


def save_collection(collection: Collection, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "niche": collection.niche,
        "category": collection.category,
        "shots": [shot.__dict__ for shot in collection.shots],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def assert_valid_collection(collection: Collection, min_shots: int = 5) -> None:
    problems = collection.validate(min_shots=min_shots)
    if problems:
        raise ValueError("Collection plan rejected:\n" + "\n".join(f"- {p}" for p in problems))
