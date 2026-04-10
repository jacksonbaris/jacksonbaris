"""
Verra VCS Registry scraper.

Public API endpoint:
  POST https://registry.verra.org/uiapi/resource/resourceSummary/VCS
  with a JSON body to filter by project type / methodology.

Soil-carbon-relevant methodology families on Verra:
  VM0017, VM0021, VM0026, VM0032, VM0033, VM0036, VM0042 (soil / agriculture)
  AFOLU sectoral scope (agriculture, forestry, land use)
"""
from __future__ import annotations

import logging
from typing import Any

from .base_scraper import BaseScraper

logger = logging.getLogger(__name__)

# Verra public search API
VERRA_SEARCH_URL = "https://registry.verra.org/uiapi/resource/resourceSummary/VCS"
VERRA_PROJECT_URL = "https://registry.verra.org/uiapi/resource/resourceSummary/VCS/{resource_id}"

# Methodologies that cover soil organic carbon / agricultural soils
SOIL_METHODOLOGIES = [
    "VM0017",  # Adoption of Sustainable Agricultural Land Management
    "VM0021",  # Soil Carbon Quantification Methodology
    "VM0026",  # Sustainable Grassland Management
    "VM0032",  # Methodology for the Adoption of Sustainable Grasslands through Planting of Grasses
    "VM0033",  # Methodology for Tidal Wetland and Seagrass Restoration
    "VM0036",  # Methodology for Rewetting Drained Temperate Peatlands
    "VM0042",  # Improved Agricultural Land Management
    "VM0045",  # Improved Forest Management Methodology using Dynamic Matched Baselines
    "VT0001",  # Certification of Sustainable Grassland Practices
]

SOIL_KEYWORDS = [
    "soil carbon",
    "soil organic carbon",
    "agriculture",
    "grassland",
    "cropland",
    "agroforestry",
    "regenerative agriculture",
    "sustainable agriculture",
    "land management",
    "soil health",
    "cover crop",
    "no-till",
    "carbon farming",
    "soil sequestration",
]

SECTORAL_SCOPES = ["14"]  # AFOLU (Agriculture, Forestry and Other Land Use)


class VerraRegistryScraper(BaseScraper):
    """Fetch soil carbon projects from the Verra VCS Registry."""

    def search_projects(
        self,
        max_results: int = 200,
        keywords: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Query Verra registry for soil carbon / agricultural AFOLU projects.
        Returns a list of project dicts.
        """
        search_keywords = keywords or SOIL_KEYWORDS
        all_projects: list[dict] = []
        seen_ids: set[str] = set()

        # Search by sector (AFOLU = 14) — returns all land-use projects
        payload = {
            "resourceStatuses": ["REGISTERED"],
            "programObjectives": [],
            "sectoralScopes": SECTORAL_SCOPES,
            "searchTerms": "",
            "pageSize": max_results,
            "pageIndex": 0,
            "sortBy": "resourceName",
            "sortOrder": "asc",
        }

        try:
            logger.info("Querying Verra registry (AFOLU sector)…")
            resp = self.post(
                VERRA_SEARCH_URL,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            data = resp.json()
            projects = data.get("searchResults", data if isinstance(data, list) else [])
            for p in projects:
                pid = str(p.get("resourceIdentifier", p.get("id", "")))
                if pid and pid not in seen_ids:
                    if self._is_soil_carbon_project(p):
                        seen_ids.add(pid)
                        all_projects.append(self._normalise(p, "Verra VCS"))
        except Exception as exc:
            logger.warning("Verra sector search failed: %s", exc)

        # Also do keyword-based text searches
        for keyword in search_keywords[:6]:  # limit to avoid rate limits
            try:
                payload_kw = {**payload, "searchTerms": keyword, "sectoralScopes": []}
                logger.info("Verra keyword search: '%s'", keyword)
                resp = self.post(
                    VERRA_SEARCH_URL,
                    json=payload_kw,
                    headers={"Content-Type": "application/json"},
                )
                data = resp.json()
                projects = data.get("searchResults", data if isinstance(data, list) else [])
                for p in projects:
                    pid = str(p.get("resourceIdentifier", p.get("id", "")))
                    if pid and pid not in seen_ids:
                        seen_ids.add(pid)
                        all_projects.append(self._normalise(p, "Verra VCS"))
            except Exception as exc:
                logger.warning("Verra keyword search '%s' failed: %s", keyword, exc)

        logger.info("Verra: found %d soil carbon projects", len(all_projects))
        return all_projects

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _is_soil_carbon_project(self, project: dict) -> bool:
        """Return True if the project likely relates to soil carbon."""
        text = " ".join([
            str(project.get("resourceName", "")),
            str(project.get("resourceDescription", "")),
            str(project.get("methodology", "")),
            str(project.get("projectType", "")),
        ]).lower()

        if any(m.lower() in text for m in SOIL_METHODOLOGIES):
            return True
        return any(kw in text for kw in SOIL_KEYWORDS)

    def _normalise(self, raw: dict, registry: str) -> dict[str, Any]:
        """Map raw Verra API fields to a common schema."""
        return {
            "registry": registry,
            "project_id": raw.get("resourceIdentifier", raw.get("id", "")),
            "name": raw.get("resourceName", raw.get("name", "Unknown")),
            "country": raw.get("country", raw.get("countries", "")),
            "methodology": raw.get("methodology", ""),
            "project_type": raw.get("projectType", raw.get("type", "")),
            "status": raw.get("resourceStatus", raw.get("status", "")),
            "developer": raw.get("proponentName", raw.get("developer", "")),
            "validator": raw.get("validatorName", raw.get("validator", "")),
            "verifier": raw.get("verifierName", raw.get("verifier", "")),
            "credits_issued": raw.get("totalVCUsIssued", raw.get("creditsIssued", 0)),
            "credits_retired": raw.get("totalVCUsRetired", raw.get("creditsRetired", 0)),
            "registration_date": raw.get("registrationDate", ""),
            "crediting_period_start": raw.get("creditingPeriodStartDate", ""),
            "crediting_period_end": raw.get("creditingPeriodEndDate", ""),
            "description": raw.get("resourceDescription", raw.get("description", "")),
            "url": (
                f"https://registry.verra.org/app/projectDetail/VCS/"
                f"{raw.get('resourceIdentifier', raw.get('id', ''))}"
            ),
            "sectoral_scope": raw.get("sectoralScopes", raw.get("scope", "")),
            "sdg_goals": raw.get("sdgGoals", []),
            "raw": raw,
        }
