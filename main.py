#!/usr/bin/env python3
"""
Soil Carbon Project Finder
==========================
Discovers soil carbon projects across major voluntary carbon registries
(Verra VCS, Gold Standard, ACR), classifies them for Scope 3 emissions
relevance and VCM participation, and extracts the people and organizations
involved.

Usage
-----
    # Basic run (all registries, AI-assisted people extraction if API key set)
    python main.py

    # Specific registries
    python main.py --registries verra gold_standard

    # VCM projects only
    python main.py --vcm-only

    # Scope 3 projects only
    python main.py --scope3-only

    # Skip AI extraction (faster, rule-based only)
    python main.py --no-ai

    # Custom output directory
    python main.py --output-dir ./results
"""
from __future__ import annotations

import logging
import sys
import os
from pathlib import Path

import click
from dotenv import load_dotenv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn

# Load .env if present
load_dotenv()

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from soil_carbon_finder.config import Config
from soil_carbon_finder.scrapers import VerraRegistryScraper, GoldStandardScraper, ACRRegistryScraper
from soil_carbon_finder.analyzers import ProjectClassifier, PeopleExtractor, Scope3Mapper
from soil_carbon_finder.exporters import ReportGenerator

console = Console()
logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("soil_carbon_finder")


REGISTRY_MAP = {
    "verra": VerraRegistryScraper,
    "gold_standard": GoldStandardScraper,
    "acr": ACRRegistryScraper,
}


@click.command()
@click.option(
    "--registries",
    multiple=True,
    type=click.Choice(list(REGISTRY_MAP.keys()), case_sensitive=False),
    default=list(REGISTRY_MAP.keys()),
    show_default=True,
    help="Which registries to search.",
)
@click.option("--max-results", default=200, show_default=True,
              help="Max projects per registry.")
@click.option("--vcm-only", is_flag=True, default=False,
              help="Only include VCM-listed projects.")
@click.option("--scope3-only", is_flag=True, default=False,
              help="Only include projects with Scope 3 relevance.")
@click.option("--no-ai", is_flag=True, default=False,
              help="Disable Claude AI people extraction (faster).")
@click.option("--output-dir", default="data", show_default=True,
              help="Directory for CSV/JSON exports.")
@click.option("--no-csv", is_flag=True, default=False, help="Skip CSV export.")
@click.option("--no-json", is_flag=True, default=False, help="Skip JSON export.")
@click.option("--verbose", "-v", is_flag=True, default=False, help="Verbose logging.")
def main(
    registries: tuple[str, ...],
    max_results: int,
    vcm_only: bool,
    scope3_only: bool,
    no_ai: bool,
    output_dir: str,
    no_csv: bool,
    no_json: bool,
    verbose: bool,
) -> None:
    """Find soil carbon projects for Scope 3 and Voluntary Carbon Markets."""

    if verbose:
        logging.getLogger().setLevel(logging.INFO)

    config = Config(
        max_results_per_registry=max_results,
        use_ai_extraction=not no_ai,
        registries=list(registries),
        output_dir=output_dir,
        export_csv=not no_csv,
        export_json=not no_json,
        only_vcm=vcm_only,
        only_scope3=scope3_only,
    )

    if not config.has_anthropic_key:
        console.print(
            "[yellow]Note:[/yellow] ANTHROPIC_API_KEY not set. "
            "Using rule-based people extraction only.\n"
            "Set the key in .env or as an environment variable for AI-enhanced results."
        )
        config.use_ai_extraction = False

    console.print(
        f"\n[bold green]Soil Carbon Project Finder[/bold green]\n"
        f"Registries: [cyan]{', '.join(config.registries)}[/cyan]  |  "
        f"Max/registry: [cyan]{config.max_results_per_registry}[/cyan]  |  "
        f"AI extraction: [cyan]{config.use_ai_extraction}[/cyan]\n"
    )

    # ------------------------------------------------------------------ #
    # 1. Scrape registries
    # ------------------------------------------------------------------ #
    all_projects: list[dict] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:

        for registry_name in config.registries:
            task = progress.add_task(
                f"Searching [cyan]{registry_name}[/cyan]…", total=None
            )
            try:
                scraper_cls = REGISTRY_MAP[registry_name]
                scraper = scraper_cls()
                projects = scraper.search_projects(max_results=config.max_results_per_registry)
                all_projects.extend(projects)
                progress.update(
                    task,
                    description=f"[green]{registry_name}[/green] — "
                                f"found [bold]{len(projects)}[/bold] projects",
                    completed=True,
                )
            except Exception as exc:
                progress.update(
                    task,
                    description=f"[red]{registry_name}[/red] — error: {exc}",
                    completed=True,
                )
                logger.error("Registry %s failed: %s", registry_name, exc)

    if not all_projects:
        console.print(
            "\n[yellow]No projects found.[/yellow] "
            "Check your network connection or try again later.\n"
            "The registries may have rate limits or changed their APIs."
        )
        _show_example_data_message()
        sys.exit(0)

    # ------------------------------------------------------------------ #
    # 2. Classify projects
    # ------------------------------------------------------------------ #
    console.print(f"\n[bold]Classifying {len(all_projects)} projects…[/bold]")
    classifier = ProjectClassifier()
    classified = classifier.classify_many(all_projects)

    # ------------------------------------------------------------------ #
    # 3. Scope 3 + VCM mapping
    # ------------------------------------------------------------------ #
    mapper = Scope3Mapper()
    scope3_results = mapper.classify_many(classified)

    # Apply filters
    if vcm_only:
        filtered_ids = {r.project_id for r in scope3_results if r.is_vcm}
        classified = [p for p in classified if str(p.get("project_id", "")) in filtered_ids]
        scope3_results = [r for r in scope3_results if r.is_vcm]
        console.print(f"After VCM filter: [bold]{len(classified)}[/bold] projects")

    if scope3_only:
        classified = [p for p in classified if p.get("is_soil_carbon")]
        console.print(f"After Scope 3 filter: [bold]{len(classified)}[/bold] projects")

    # ------------------------------------------------------------------ #
    # 4. People extraction
    # ------------------------------------------------------------------ #
    console.print(
        f"\n[bold]Extracting people & organizations "
        f"({'AI-assisted' if config.use_ai_extraction else 'rule-based'})…[/bold]"
    )
    extractor = PeopleExtractor(use_ai=config.use_ai_extraction)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Extracting people…", total=len(classified))
        people = []
        batch = classified[:50] if not config.use_ai_extraction else classified[:20]
        people = extractor.extract_from_projects(batch)
        progress.update(task, completed=len(classified))

    # ------------------------------------------------------------------ #
    # 5. Print summary
    # ------------------------------------------------------------------ #
    reporter = ReportGenerator(output_dir=config.output_dir)
    reporter.print_summary(classified, people, scope3_results)

    # ------------------------------------------------------------------ #
    # 6. Export
    # ------------------------------------------------------------------ #
    console.print("\n[bold]Exporting results…[/bold]")
    if config.export_csv:
        reporter.export_projects_csv(classified)
        reporter.export_people_csv(people)
        reporter.export_scope3_csv(scope3_results)
    if config.export_json:
        reporter.export_full_json(classified, people, scope3_results)

    # Summary stats
    vcm_count = sum(1 for r in scope3_results if r.is_vcm)
    console.print(
        f"\n[bold green]Done![/bold green]\n"
        f"  Total projects  : [cyan]{len(classified)}[/cyan]\n"
        f"  VCM projects    : [cyan]{vcm_count}[/cyan]\n"
        f"  People/orgs     : [cyan]{len(people)}[/cyan]\n"
        f"  Output dir      : [cyan]{config.output_dir}/[/cyan]\n"
    )


def _show_example_data_message() -> None:
    console.print(
        "\n[dim]Tip: You can also manually add project data to data/manual_projects.json "
        "and re-run with --no-csv to analyse it.[/dim]"
    )


if __name__ == "__main__":
    main()
