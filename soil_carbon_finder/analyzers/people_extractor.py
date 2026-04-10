"""
People extractor — uses Claude AI to identify and enrich
information about people involved in soil carbon projects.

Roles we track:
  - Project Developer / Proponent
  - Validation & Verification Body (VVB)
  - Carbon Registry contact
  - Buyer / Retirement entity
  - Investor / Funder
  - Technical advisor / Consultant
  - Government / Regulatory contact
  - NGO / Research partner
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field, asdict
from typing import Any

import anthropic

logger = logging.getLogger(__name__)

PERSON_EXTRACTION_PROMPT = """You are an expert in voluntary carbon markets and Scope 3 emissions.

Given the following soil carbon project information, extract ALL people and organizations involved.
For each person or organization, identify:
1. Name (person or organization)
2. Role (developer, validator, verifier, buyer, investor, consultant, NGO, government, registry contact, etc.)
3. Organization affiliation (if a person)
4. Contact relevance: why are they important for this project?
5. Is this a Scope 3 buyer? (yes/no/unknown)
6. Is this a VCM participant? (yes/no/unknown)

Project data:
{project_json}

Return your answer as a JSON array of objects with these fields:
[
  {{
    "name": "...",
    "type": "person" | "organization",
    "role": "...",
    "organization": "...",
    "relevance": "...",
    "is_scope3_buyer": true | false | null,
    "is_vcm_participant": true | false | null,
    "contact_priority": "high" | "medium" | "low"
  }}
]

Only return the JSON array, nothing else. If no people/organizations are identifiable, return [].
"""


@dataclass
class Person:
    name: str
    type: str  # "person" or "organization"
    role: str
    organization: str
    relevance: str
    is_scope3_buyer: bool | None
    is_vcm_participant: bool | None
    contact_priority: str  # "high" | "medium" | "low"
    project_ids: list[str] = field(default_factory=list)
    project_names: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class PeopleExtractor:
    """
    Extract people and organizations from project data.

    If ANTHROPIC_API_KEY is available, uses Claude for intelligent extraction.
    Falls back to rule-based extraction from structured fields.
    """

    def __init__(self, use_ai: bool = True):
        self.use_ai = use_ai and bool(os.getenv("ANTHROPIC_API_KEY"))
        self._client: anthropic.Anthropic | None = None
        if self.use_ai:
            self._client = anthropic.Anthropic()

    def extract_from_project(self, project: dict[str, Any]) -> list[Person]:
        """Extract people/orgs from a single project."""
        people = self._rule_based_extract(project)

        if self.use_ai and self._client:
            ai_people = self._ai_extract(project)
            people = self._merge_people(people, ai_people)

        # Tag all with this project
        pid = str(project.get("project_id", ""))
        pname = project.get("name", "")
        for p in people:
            if pid and pid not in p.project_ids:
                p.project_ids.append(pid)
            if pname and pname not in p.project_names:
                p.project_names.append(pname)

        return people

    def extract_from_projects(self, projects: list[dict]) -> list[Person]:
        """Extract and deduplicate people across all projects."""
        all_people: dict[str, Person] = {}

        for project in projects:
            people = self.extract_from_project(project)
            for person in people:
                key = f"{person.name.lower().strip()}|{person.role.lower().strip()}"
                if key in all_people:
                    # Merge project references
                    existing = all_people[key]
                    for pid in person.project_ids:
                        if pid not in existing.project_ids:
                            existing.project_ids.append(pid)
                    for pname in person.project_names:
                        if pname not in existing.project_names:
                            existing.project_names.append(pname)
                else:
                    all_people[key] = person

        return list(all_people.values())

    # ------------------------------------------------------------------
    # Rule-based extraction from structured fields
    # ------------------------------------------------------------------

    def _rule_based_extract(self, project: dict) -> list[Person]:
        people = []
        registry = project.get("registry", "")

        field_role_map = [
            ("developer", "Project Developer", True, True),
            ("validator", "Validation Body (VVB)", False, True),
            ("verifier", "Verification Body (VVB)", False, True),
        ]

        for field_name, role, is_buyer_flag, is_vcm_flag in field_role_map:
            value = project.get(field_name, "").strip()
            if value and value.lower() not in ("", "none", "n/a", "unknown"):
                people.append(Person(
                    name=value,
                    type="organization",
                    role=role,
                    organization=value,
                    relevance=f"{role} for project {project.get('project_id', '')} "
                              f"on {registry}",
                    is_scope3_buyer=None,
                    is_vcm_participant=is_vcm_flag,
                    contact_priority="high" if role == "Project Developer" else "medium",
                ))

        # Registry contact
        if registry:
            people.append(Person(
                name=registry,
                type="organization",
                role="Carbon Registry",
                organization=registry,
                relevance=f"Registry hosting the project",
                is_scope3_buyer=False,
                is_vcm_participant=True,
                contact_priority="medium",
            ))

        return people

    # ------------------------------------------------------------------
    # AI-powered extraction
    # ------------------------------------------------------------------

    def _ai_extract(self, project: dict) -> list[Person]:
        """Use Claude to extract richer people/org data."""
        # Only send relevant fields to Claude, not the raw blob
        project_summary = {
            k: v for k, v in project.items()
            if k != "raw" and v and v != 0
        }
        prompt = PERSON_EXTRACTION_PROMPT.format(
            project_json=json.dumps(project_summary, indent=2, default=str)
        )

        try:
            resp = self._client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=1024,
                messages=[{"role": "user", "content": prompt}],
            )
            content = resp.content[0].text.strip()
            # Strip markdown fences if present
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            data = json.loads(content)
            return [self._parse_ai_person(d) for d in data if isinstance(d, dict)]
        except Exception as exc:
            logger.warning("AI people extraction failed for %s: %s",
                           project.get("project_id", "?"), exc)
            return []

    def _parse_ai_person(self, data: dict) -> Person:
        return Person(
            name=data.get("name", ""),
            type=data.get("type", "organization"),
            role=data.get("role", ""),
            organization=data.get("organization", data.get("name", "")),
            relevance=data.get("relevance", ""),
            is_scope3_buyer=data.get("is_scope3_buyer"),
            is_vcm_participant=data.get("is_vcm_participant"),
            contact_priority=data.get("contact_priority", "medium"),
        )

    def _merge_people(
        self, rule_people: list[Person], ai_people: list[Person]
    ) -> list[Person]:
        """Merge rule-based and AI-extracted people, preferring AI enrichment."""
        merged: dict[str, Person] = {}

        for p in rule_people:
            key = p.name.lower().strip()
            merged[key] = p

        for p in ai_people:
            key = p.name.lower().strip()
            if key in merged:
                # Enrich existing entry with AI data
                existing = merged[key]
                if not existing.relevance and p.relevance:
                    existing.relevance = p.relevance
                if existing.is_scope3_buyer is None:
                    existing.is_scope3_buyer = p.is_scope3_buyer
                if existing.is_vcm_participant is None:
                    existing.is_vcm_participant = p.is_vcm_participant
            else:
                merged[key] = p

        return list(merged.values())
