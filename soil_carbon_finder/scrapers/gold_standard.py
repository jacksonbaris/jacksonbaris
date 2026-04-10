"""
Gold Standard Registry scraper.

Gold Standard public API:
  GET https://registry.goldstandard.org/api/projects?keyword=soil+carbon&...
"""
from __future__ import annotations

import logging
from typing import Any

from .base_scraper import BaseScraper

logger = logging.getLogger(__name__)

GS_SEARCH_URL = "https://registry.goldstandard.org/api/projects"

SOIL_KEYWORDS = [
    "soil carbon",
    "soil organic carbon",
    "agriculture",
    "grassland",
    "agroforestry",
    "regenerative agriculture",
    "land management",
    "cropland",
    "soil health",
    "cover crop",
]


class GoldStandardScraper(BaseScraper):
    """Fetch soil carbon projects from the Gold Standard Registry."""

    def search_projects(
        self,
        max_results: int = 200,
        keywords: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        search_keywords = keywords or SOIL_KEYWORDS
        all_projects: list[dict] = []
        seen_ids: set[str] = set()

        for keyword in search_keywords[:8]:
            try:
                logger.info("Gold Standard search: '%s'", keyword)
                params = {
                    "keyword": keyword,
                    "limit": 50,
                    "offset": 0,
                    "status": "Registered",
                }
                resp = self.get(GS_SEARCH_URL, params=params)
                data = resp.json()

                projects = (
                    data.get("projects", [])
                    or data.get("data", [])
                    or (data if isinstance(data, list) else [])
                )
                for p in projects:
                    pid = str(p.get("id", p.get("project_id", "")))
                    if pid and pid not in seen_ids:
                        seen_ids.add(pid)
                        all_projects.append(self._normalise(p))
            except Exception as exc:
                logger.warning("Gold Standard search '%s' failed: %s", keyword, exc)

        logger.info("Gold Standard: found %d soil carbon projects", len(all_projects))
        return all_projects

    def _normalise(self, raw: dict) -> dict[str, Any]:
        return {
            "registry": "Gold Standard",
            "project_id": raw.get("id", raw.get("project_id", "")),
            "name": raw.get("name", raw.get("title", "Unknown")),
            "country": raw.get("country", raw.get("countries", "")),
            "methodology": raw.get("methodology", raw.get("standard", "")),
            "project_type": raw.get("type", raw.get("category", "")),
            "status": raw.get("status", ""),
            "developer": raw.get("developer", raw.get("proponent", raw.get("organization", ""))),
            "validator": raw.get("validator", raw.get("auditor", "")),
            "verifier": raw.get("verifier", ""),
            "credits_issued": raw.get("credits_issued", raw.get("goldCreditsIssued", 0)),
            "credits_retired": raw.get("credits_retired", raw.get("goldCreditsRetired", 0)),
            "registration_date": raw.get("registration_date", raw.get("registeredDate", "")),
            "crediting_period_start": raw.get("crediting_period_start", ""),
            "crediting_period_end": raw.get("crediting_period_end", ""),
            "description": raw.get("description", raw.get("summary", "")),
            "url": (
                raw.get("url")
                or f"https://registry.goldstandard.org/projects/details/{raw.get('id', '')}"
            ),
            "sectoral_scope": raw.get("sector", raw.get("sectoral_scope", "")),
            "sdg_goals": raw.get("sdgs", raw.get("sustainable_development_goals", [])),
            "raw": raw,
        }
