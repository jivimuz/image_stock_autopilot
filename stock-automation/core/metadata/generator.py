"""Metadata validation + CSV/JSON export, shared by both skills.

Claude (running the skill) drafts the actual title/description/keywords
text per image — that's a language task, not something a scoring
function should do. This module:
  1. validates the draft against the marketplace-agnostic rules the spec
     calls for (keyword count/stuffing/relevance-shape, no trademark
     terms, natural language titles), and
  2. serializes the validated metadata to JSON + the marketplace's CSV
     layout.

Marketplace-specific extra fields (Adobe's AI-disclosure flags, Envato's
item/category fields) are passed through as `extra` and merged into the
per-marketplace exporter in core/compliance/ + the skill's scripts.
"""
from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

GENERIC_FORBIDDEN_PHRASES = (
    "generative ai", "ai generated", "ai-generated", "midjourney", "dall-e",
    "dall·e", "stable diffusion", "firefly", "imagen", "gpt",
)

TRADEMARK_DENYLIST = (
    "nike", "apple", "coca-cola", "coca cola", "pepsi", "disney", "marvel",
    "ferrari", "porsche", "mercedes", "bmw", "google", "microsoft", "sony",
    "samsung", "adidas", "starbucks", "mcdonald", "lego",
)


@dataclass
class ImageMetadata:
    image_id: str
    shot_id: str
    title: str
    description: str
    keywords: list[str]
    category: str
    language: str = "en"
    is_ai_generated: bool = True
    release_required: bool = False
    release_type: str | None = None  # "model", "property", "both", None
    commercial_use_case: str = ""
    extra: dict = field(default_factory=dict)

    def validate(self, min_keywords: int = 5, max_keywords: int = 49) -> list[str]:
        problems = []
        title_l = self.title.lower()
        desc_l = self.description.lower()
        kw_l = [k.lower().strip() for k in self.keywords]

        if not (min_keywords <= len(self.keywords) <= max_keywords):
            problems.append(f"{len(self.keywords)} keywords outside {min_keywords}-{max_keywords} range")
        if len(kw_l) != len(set(kw_l)):
            problems.append("duplicate keywords present (keyword stuffing)")

        for phrase in GENERIC_FORBIDDEN_PHRASES:
            if phrase in title_l:
                problems.append(f"title contains forbidden phrase '{phrase}'")
            if any(phrase in k for k in kw_l):
                problems.append(f"keywords contain forbidden phrase '{phrase}'")

        for term in TRADEMARK_DENYLIST:
            if term in title_l or term in desc_l or any(term in k for k in kw_l):
                problems.append(f"possible trademark reference '{term}' — remove before submission")

        if not self.title.strip():
            problems.append("title is empty")
        if len(self.title) > 200:
            problems.append("title exceeds 200 characters")
        if not self.commercial_use_case.strip():
            problems.append("commercial_use_case description is required")

        return problems


def load_metadata_batch(path: str | Path) -> list[ImageMetadata]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [ImageMetadata(**item) for item in data["images"]]


def save_metadata_json(items: list[ImageMetadata], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"images": [asdict(i) for i in items]}, f, indent=2, ensure_ascii=False)


def save_adobe_csv(items: list[ImageMetadata], filenames: dict[str, str], path: str | Path) -> None:
    """Adobe Stock bulk-metadata CSV: Filename, Title, Keywords, Category,
    Releases. `filenames` maps image_id -> actual processed filename."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Filename", "Title", "Keywords", "Category", "Releases"])
        for item in items:
            writer.writerow([
                filenames.get(item.image_id, item.image_id),
                item.title,
                ", ".join(item.keywords),
                item.category,
                item.extra.get("release_filenames", ""),
            ])


def save_envato_csv(items: list[ImageMetadata], path: str | Path) -> None:
    """Envato item metadata CSV (used only for ORIGINAL_DOWNLOADABLE assets
    that passed the eligibility gate — see core/compliance/envato_rules.py).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["ItemID", "Title", "Description", "Tags", "Category", "License"])
        for item in items:
            writer.writerow([
                item.image_id,
                item.title,
                item.description,
                ", ".join(item.keywords),
                item.category,
                item.extra.get("license", "Royalty Free"),
            ])


def save_shutterstock_csv(
    items: list[ImageMetadata],
    filenames: dict[str, str],
    path: str | Path,
) -> None:
    """Shutterstock bulk-metadata CSV (UTF-8):
    Filename, Description, Keywords, Categories, Editorial, Mature content, Illustration.
    `filenames` maps image_id -> actual processed filename (e.g. shot_01.jpg).
    Upload image files first via web uploader or FTPS, then upload this CSV
    via the portal's CSV button on submit.shutterstock.com.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Filename",
            "Description",
            "Keywords",
            "Categories",
            "Editorial",
            "Mature content",
            "Illustration",
        ])
        for item in items:
            categories = item.extra.get("categories")
            if isinstance(categories, list):
                cat_str = ",".join(categories)
            else:
                cat_str = item.category
            description = item.description.strip() or item.title.strip()
            editorial = "yes" if item.extra.get("editorial") else "no"
            mature = "yes" if item.extra.get("mature_content") else "no"
            illustration = "yes" if item.extra.get("illustration") else "no"
            writer.writerow([
                filenames.get(item.image_id, item.image_id),
                description,
                ",".join(item.keywords),
                cat_str,
                editorial,
                mature,
                illustration,
            ])


def save_vecteezy_csv(
    items: list[ImageMetadata],
    filenames: dict[str, str],
    path: str | Path,
) -> None:
    """Vecteezy bulk-metadata CSV (UTF-8):
    Filename, Title, Description, Keywords, AI Generated, AI Software, Editorial.
    `filenames` maps image_id -> actual processed filename (e.g. vector-001.eps or shot-001.jpg).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Filename",
            "Title",
            "Description",
            "Keywords",
            "AI Generated",
            "AI Software",
            "Editorial",
        ])
        for item in items:
            ai_flag = "yes" if item.is_ai_generated else "no"
            ai_software = item.extra.get("ai_software", "") if item.is_ai_generated else ""
            editorial = "yes" if item.extra.get("editorial") else "no"
            writer.writerow([
                filenames.get(item.image_id, item.image_id),
                item.title.strip(),
                item.description.strip(),
                ", ".join(item.keywords),
                ai_flag,
                ai_software,
                editorial,
            ])


def save_etsy_csv(
    items: list[ImageMetadata],
    filenames: dict[str, str],
    path: str | Path,
) -> None:
    """Etsy digital listing metadata CSV (UTF-8):
    Filename, Title, Description, Tags, Price USD, Category, Digital Files, AI Disclosed.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Filename",
            "Title",
            "Description",
            "Tags",
            "Price USD",
            "Category",
            "Digital Files",
            "AI Disclosed",
        ])
        for item in items:
            price = item.extra.get("price_usd", 3.99)
            digital_files = item.extra.get("digital_files", [filenames.get(item.image_id, item.image_id)])
            if isinstance(digital_files, list):
                df_str = "; ".join(str(x) for x in digital_files)
            else:
                df_str = str(digital_files)
            writer.writerow([
                filenames.get(item.image_id, item.image_id),
                item.title.strip(),
                item.description.strip(),
                ", ".join(item.keywords[:13]),
                f"{float(price):.2f}",
                item.category,
                df_str,
                "yes" if item.is_ai_generated else "no",
            ])


def save_magnific_csv(
    items: list[ImageMetadata],
    filenames: dict[str, str],
    path: str | Path,
) -> None:
    """Magnific Contributor bulk-metadata CSV (UTF-8, semicolon-friendly standard):
    File name, Title, Keywords, Prompt, Model.
    Appends `_ai_generated` tag automatically when `item.is_ai_generated` is True.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["File name", "Title", "Keywords", "Prompt", "Model"])
        for item in items:
            kws = list(item.keywords)
            if item.is_ai_generated and "_ai_generated" not in [k.lower() for k in kws]:
                kws.append("_ai_generated")
            writer.writerow([
                filenames.get(item.image_id, item.image_id),
                item.title.strip(),
                ",".join(kws),
                item.extra.get("ai_prompt", "") if item.is_ai_generated else "",
                item.extra.get("ai_model", "") if item.is_ai_generated else "",
            ])


def validate_batch(items: list[ImageMetadata]) -> dict[str, list[str]]:
    return {item.image_id: item.validate() for item in items if item.validate()}
