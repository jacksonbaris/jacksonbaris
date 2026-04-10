"""
American Carbon Registry (ACR) scraper.

ACR uses a public APX-based search portal:
  https://acr2.apx.com/myModule/rpt/myrpt.asp

The ACR also publishes Excel/CSV project lists at:
  https://americancarbonregistry.org/carbon-accounting/registered-projects

We use both the public search and fallback to their Excel download.
"""
from __future__ import annotations

import logging
from typing import Any

from .base_scraper import BaseScraper

logger = logging.getLogger(__name__)

ACR_SEARCH_URL = "https://acr2.apx.com/myModule/rpt/myrpt.asp"
ACR_API_URL = "https://americancarbonregistry.org/carbon-accounting/registered-projects"

# ACR protocol names for soil carbon
SOIL_PROTOCOLS = [
    "Soil Enrichment Protocol",
    "Improved Agricultural Land Management",
    "Grassland Protocol",
    "Upland Livestock Management",
    "Improved Forest Management",
    "Avoided Conversion of Grasslands",
]

SOIL_KEYWORDS = [
    "soil",
    "agriculture",
    "grassland",
    "cropland",
    "agroforestry",
    "rangeland",
    "carbon farming",
    "soil organic carbon",
    "regenerative",
]


class ACRRegistryScraper(BaseScraper):
    """Fetch soil carbon projects from the American Carbon Registry."""

    def search_projects(
        self,
        max_results: int = 200,
        keywords: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        all_projects: list[dict] = []
        seen_ids: set[str] = set()

        # Try the APX portal search
        try:
            all_projects.extend(self._search_apx(seen_ids))
        except Exception as exc:
            logger.warning("ACR APX search failed: %s", exc)

        # Try ACR direct API if available
        try:
            all_projects.extend(self._search_acr_direct(seen_ids))
        except Exception as exc:
            logger.warning("ACR direct search failed: %s", exc)

        logger.info("ACR: found %d soil carbon projects", len(all_projects))
        return all_projects

    def _search_apx(self, seen_ids: set[str]) -> list[dict]:
        """Query the APX portal for ACR projects."""
        projects = []
        for kw in SOIL_KEYWORDS[:5]:
            try:
                params = {
                    "r": "111",  # All projects report
                    "Type": "PRO",
                    "Sch": kw,
                }
                resp = self.get(ACR_SEARCH_URL, params=params)
                # APX returns HTML; parse basic project info
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(resp.text, "lxml")
                rows = soup.find_all("tr", class_=["evenrow", "oddrow"])
                for row in rows:
                    cells = row.find_all("td")
                    if len(cells) >= 4:
                        pid = cells[0].get_text(strip=True)
                        if pid and pid not in seen_ids:
                            seen_ids.add(pid)
                            projects.append(self._normalise_apx(cells))
            except Exception as exc:
                logger.debug("APX keyword '%s' error: %s", kw, exc)
        return projects

    def _search_acr_direct(self, seen_ids: set[str]) -> list[dict]:
        """Try ACR website for project listings."""
        projects = []
        try:
            resp = self.get(
                "https://americancarbonregistry.org/carbon-accounting/registered-projects"
            )
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "lxml")
            # Look for project tables or lists
            tables = soup.find_all("table")
            for table in tables:
                rows = table.find_all("tr")[1:]  # skip header
                for row in rows:
                    cells = row.find_all("td")
                    if len(cells) >= 3:
                        name = cells[0].get_text(strip=True) if cells else ""
                        if any(kw in name.lower() for kw in SOIL_KEYWORDS):
                            pid = cells[0].find("a")
                            pid_val = pid["href"].split("/")[-1] if pid and pid.get("href") else name[:20]
                            if pid_val not in seen_ids:
                                seen_ids.add(pid_val)
                                projects.append({
                                    "registry": "ACR",
                                    "project_id": pid_val,
                                    "name": name,
                                    "country": cells[1].get_text(strip=True) if len(cells) > 1 else "",
                                    "methodology": cells[2].get_text(strip=True) if len(cells) > 2 else "",
                                    "project_type": "Soil Carbon / Agriculture",
                                    "status": "Registered",
                                    "developer": cells[3].get_text(strip=True) if len(cells) > 3 else "",
                                    "validator": "",
                                    "verifier": "",
                                    "credits_issued": 0,
                                    "credits_retired": 0,
                                    "registration_date": "",
                                    "crediting_period_start": "",
                                    "crediting_period_end": "",
                                    "description": "",
                                    "url": f"https://americancarbonregistry.org/carbon-accounting/registered-projects",
                                    "sectoral_scope": "Agriculture",
                                    "sdg_goals": [],
                                    "raw": {},
                                })
        except Exception as exc:
            logger.debug("ACR direct parse error: %s", exc)
        return projects

    def _normalise_apx(self, cells: list) -> dict[str, Any]:
        texts = [c.get_text(strip=True) for c in cells]
        return {
            "registry": "ACR",
            "project_id": texts[0] if len(texts) > 0 else "",
            "name": texts[1] if len(texts) > 1 else "Unknown",
            "country": texts[3] if len(texts) > 3 else "",
            "methodology": texts[4] if len(texts) > 4 else "",
            "project_type": texts[2] if len(texts) > 2 else "",
            "status": "Registered",
            "developer": texts[5] if len(texts) > 5 else "",
            "validator": "",
            "verifier": "",
            "credits_issued": 0,
            "credits_retired": 0,
            "registration_date": "",
            "crediting_period_start": "",
            "crediting_period_end": "",
            "description": "",
            "url": f"https://acr2.apx.com/myModule/rpt/myrpt.asp",
            "sectoral_scope": "Agriculture",
            "sdg_goals": [],
            "raw": {"cells": texts},
        }
