"""
Scope 3 mapper for soil carbon projects.

GHG Protocol Scope 3 categories relevant to soil carbon:
  Cat 1  – Purchased goods and services (agricultural inputs)
  Cat 4  – Upstream transportation and distribution
  Cat 11 – Use of sold products (fertilizers, ag chemicals)
  Cat 12 – End-of-life treatment of sold products
  Cat 14 – Franchises (farm franchises)
  Cat 15 – Investments (agri-finance, carbon funds)

Companies typically use soil carbon projects/offsets to address:
  - Cat 1:  Scope 3.1 from their agricultural supply chain
  - Cat 11: Scope 3.11 from products used on farmland
  - Cat 15: Investment-linked nature-based solutions

This module classifies projects by likely Scope 3 relevance
and identifies common corporate buyers / supply-chain users.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Scope 3 category definitions
SCOPE3_CATEGORIES = {
    1:  "Purchased Goods & Services",
    2:  "Capital Goods",
    3:  "Fuel & Energy Related Activities",
    4:  "Upstream Transportation & Distribution",
    5:  "Waste Generated in Operations",
    6:  "Business Travel",
    7:  "Employee Commuting",
    8:  "Upstream Leased Assets",
    9:  "Downstream Transportation & Distribution",
    10: "Processing of Sold Products",
    11: "Use of Sold Products",
    12: "End-of-Life Treatment of Sold Products",
    13: "Downstream Leased Assets",
    14: "Franchises",
    15: "Investments",
}

# Keyword mappings to Scope 3 categories for soil/ag projects
CATEGORY_SIGNALS: dict[int, list[str]] = {
    1:  ["supply chain", "agricultural supply", "purchased goods", "commodity", "procurement",
         "food", "feed", "fertilizer", "pesticide", "livestock", "grain", "dairy", "beef"],
    11: ["fertilizer", "agrochemical", "seed", "crop protection", "farm input", "use of sold"],
    15: ["investment", "fund", "finance", "bank", "asset management", "portfolio", "endowment"],
    4:  ["transport", "logistics", "shipping", "distribution"],
    5:  ["waste", "manure", "biogas", "compost"],
}

# Sectors most likely buying soil carbon offsets for Scope 3
LIKELY_BUYER_SECTORS = [
    "Food & Beverage",
    "Agriculture & Farming",
    "Chemicals & Fertilizers",
    "Financial Services",
    "Retail (Food)",
    "Consumer Goods",
    "Energy",
    "Technology",
]

# VCM-specific project flags
VCM_INDICATOR_KEYWORDS = [
    "voluntary",
    "vcs",
    "gold standard",
    "acr",
    "car",
    "verified carbon",
    "vcm",
    "carbon offset",
    "carbon credit",
    "retirement",
    "nature-based solution",
    "nbs",
    "carbon market",
]


@dataclass
class Scope3Classification:
    project_id: str
    project_name: str
    is_vcm: bool
    vcm_registries: list[str]
    scope3_categories: list[int]
    scope3_category_names: list[str]
    likely_buyer_sectors: list[str]
    confidence: str  # "high" | "medium" | "low"
    reasoning: str
    extra: dict[str, Any] = field(default_factory=dict)


class Scope3Mapper:
    """Classify soil carbon projects by Scope 3 relevance and VCM status."""

    def classify(self, project: dict[str, Any]) -> Scope3Classification:
        text = self._project_text(project)
        text_lower = text.lower()

        # VCM check
        is_vcm = self._is_vcm(project, text_lower)
        vcm_registries = self._vcm_registries(project)

        # Scope 3 categories
        matched_cats = self._match_scope3(text_lower)
        # Soil carbon in supply chain always maps to Cat 1 at minimum
        if not matched_cats:
            matched_cats = [1]  # default: purchased goods/services (supply chain)

        cat_names = [SCOPE3_CATEGORIES[c] for c in matched_cats if c in SCOPE3_CATEGORIES]
        buyer_sectors = self._likely_buyers(text_lower)

        confidence = self._confidence(project, matched_cats)

        return Scope3Classification(
            project_id=str(project.get("project_id", "")),
            project_name=project.get("name", ""),
            is_vcm=is_vcm,
            vcm_registries=vcm_registries,
            scope3_categories=matched_cats,
            scope3_category_names=cat_names,
            likely_buyer_sectors=buyer_sectors,
            confidence=confidence,
            reasoning=self._reasoning(project, is_vcm, matched_cats, text_lower),
        )

    def classify_many(self, projects: list[dict]) -> list[Scope3Classification]:
        return [self.classify(p) for p in projects]

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _project_text(self, project: dict) -> str:
        return " ".join([
            str(project.get("name", "")),
            str(project.get("description", "")),
            str(project.get("methodology", "")),
            str(project.get("project_type", "")),
            str(project.get("sectoral_scope", "")),
            str(project.get("developer", "")),
        ])

    def _is_vcm(self, project: dict, text: str) -> bool:
        registry = project.get("registry", "").lower()
        if registry in ("verra vcs", "gold standard", "acr", "car", "verified carbon standard"):
            return True
        return any(kw in text for kw in VCM_INDICATOR_KEYWORDS)

    def _vcm_registries(self, project: dict) -> list[str]:
        reg = project.get("registry", "")
        return [reg] if reg else []

    def _match_scope3(self, text: str) -> list[int]:
        matched = []
        for cat, signals in CATEGORY_SIGNALS.items():
            if any(s in text for s in signals):
                matched.append(cat)
        return sorted(set(matched))

    def _likely_buyers(self, text: str) -> list[str]:
        sector_signals = {
            "Food & Beverage": ["food", "beverage", "dairy", "meat", "grain", "flour", "sugar"],
            "Agriculture & Farming": ["farm", "agriculture", "crop", "livestock", "ranching"],
            "Chemicals & Fertilizers": ["fertilizer", "chemical", "agrochemical", "nitrogen"],
            "Financial Services": ["fund", "bank", "investment", "finance", "asset"],
            "Retail (Food)": ["supermarket", "retail", "grocery", "restaurant"],
            "Consumer Goods": ["consumer", "packaging", "fmcg"],
            "Energy": ["energy", "oil", "gas", "utility"],
            "Technology": ["tech", "software", "data center"],
        }
        matched = []
        for sector, signals in sector_signals.items():
            if any(s in text for s in signals):
                matched.append(sector)
        return matched or ["Food & Beverage", "Agriculture & Farming"]  # default

    def _confidence(self, project: dict, cats: list[int]) -> str:
        has_desc = bool(project.get("description", "").strip())
        has_method = bool(project.get("methodology", "").strip())
        has_credits = (project.get("credits_issued", 0) or 0) > 0
        score = sum([has_desc, has_method, has_credits, len(cats) > 1])
        if score >= 3:
            return "high"
        if score >= 1:
            return "medium"
        return "low"

    def _reasoning(
        self, project: dict, is_vcm: bool, cats: list[int], text: str
    ) -> str:
        parts = []
        if is_vcm:
            parts.append(f"Listed on {project.get('registry', 'a')} voluntary carbon registry")
        cat_names = [SCOPE3_CATEGORIES[c] for c in cats if c in SCOPE3_CATEGORIES]
        if cat_names:
            parts.append(f"Relevant to Scope 3 categories: {', '.join(cat_names)}")
        methodology = project.get("methodology", "")
        if methodology:
            parts.append(f"Uses methodology: {methodology}")
        return ". ".join(parts) if parts else "Soil carbon project with supply-chain relevance."
