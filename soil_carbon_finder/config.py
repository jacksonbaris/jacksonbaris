"""Configuration and constants for the Soil Carbon Project Finder."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class Config:
    # API keys
    anthropic_api_key: str = field(
        default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", "")
    )

    # Search settings
    max_results_per_registry: int = 200
    use_ai_extraction: bool = True
    registries: list[str] = field(
        default_factory=lambda: ["verra", "gold_standard", "acr"]
    )

    # Output
    output_dir: str = "data"
    export_csv: bool = True
    export_json: bool = True

    # Filtering
    only_vcm: bool = False      # if True, only return VCM projects
    only_scope3: bool = False   # if True, only return projects with Scope 3 relevance

    @property
    def has_anthropic_key(self) -> bool:
        return bool(self.anthropic_api_key)
