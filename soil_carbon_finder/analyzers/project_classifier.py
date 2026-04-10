"""
Project classifier — decides if a project is a genuine
soil carbon project and what sub-type it is.
"""
from __future__ import annotations

from typing import Any

SOIL_SUBTYPES = {
    "cropland": [
        "cropland", "crop", "agriculture", "no-till", "cover crop",
        "reduced tillage", "arable", "corn", "wheat", "soybean",
        "cereal", "rotation", "soil organic matter",
    ],
    "grassland": [
        "grassland", "pasture", "rangeland", "savanna", "prairie",
        "grazing", "grass", "meadow",
    ],
    "agroforestry": [
        "agroforestry", "silvopasture", "silvo", "shade-grown",
        "trees on farms", "farm tree", "alley cropping",
    ],
    "wetland_peatland": [
        "wetland", "peatland", "peat", "bog", "fen", "marsh",
        "rewetting", "drainage", "blue carbon",
    ],
    "livestock": [
        "livestock", "cattle", "beef", "dairy", "manure",
        "enteric", "ruminant", "herd",
    ],
    "biochar": [
        "biochar", "pyrolysis", "charcoal amendment",
    ],
    "compost": [
        "compost", "organic amendment", "organic matter addition",
    ],
}

CONFIDENCE_THRESHOLD = 0  # at least 1 keyword match needed


class ProjectClassifier:
    """Rule-based classifier for soil carbon project sub-types."""

    def classify(self, project: dict[str, Any]) -> dict[str, Any]:
        text = " ".join([
            str(project.get("name", "")),
            str(project.get("description", "")),
            str(project.get("methodology", "")),
            str(project.get("project_type", "")),
        ]).lower()

        subtypes = self._detect_subtypes(text)
        is_soil = bool(subtypes) or self._fallback_soil_check(text)

        return {
            **project,
            "is_soil_carbon": is_soil,
            "soil_subtypes": subtypes,
            "primary_subtype": subtypes[0] if subtypes else "general_soil_carbon",
        }

    def classify_many(self, projects: list[dict]) -> list[dict]:
        return [self.classify(p) for p in projects]

    def _detect_subtypes(self, text: str) -> list[str]:
        matched = []
        for subtype, keywords in SOIL_SUBTYPES.items():
            if any(kw in text for kw in keywords):
                matched.append(subtype)
        return matched

    def _fallback_soil_check(self, text: str) -> bool:
        fallback_keywords = [
            "soil", "carbon sequestration", "land use",
            "carbon removal", "carbon sink", "afolu",
        ]
        return any(kw in text for kw in fallback_keywords)
