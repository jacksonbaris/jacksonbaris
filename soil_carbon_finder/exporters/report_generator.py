"""
Report generator — exports results to CSV, JSON, and a rich
terminal summary table.
"""
from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

console = Console()


class ReportGenerator:
    def __init__(self, output_dir: str = "data"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # ------------------------------------------------------------------
    # Terminal display
    # ------------------------------------------------------------------

    def print_summary(
        self,
        projects: list[dict],
        people: list[Any],
        scope3_results: list[Any],
    ) -> None:
        console.print()
        console.print(Panel(
            Text("Soil Carbon Project Finder", style="bold green", justify="center"),
            subtitle=f"Run at {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            border_style="green",
        ))

        self._print_project_table(projects)
        self._print_scope3_table(scope3_results)
        self._print_people_table(people)

    def _print_project_table(self, projects: list[dict]) -> None:
        table = Table(
            title=f"[bold cyan]Soil Carbon Projects Found ({len(projects)} total)[/bold cyan]",
            box=box.ROUNDED,
            show_lines=True,
            header_style="bold magenta",
        )
        table.add_column("Registry", style="cyan", width=14)
        table.add_column("ID", style="dim", width=10)
        table.add_column("Project Name", width=38)
        table.add_column("Country", width=14)
        table.add_column("Methodology", width=14)
        table.add_column("Developer", width=22)
        table.add_column("Credits Issued", justify="right", width=14)
        table.add_column("Type", width=14)

        for p in projects[:50]:  # limit terminal output
            table.add_row(
                p.get("registry", ""),
                str(p.get("project_id", "")),
                p.get("name", "")[:36],
                p.get("country", "")[:12],
                p.get("methodology", "")[:12],
                p.get("developer", "")[:20],
                f"{p.get('credits_issued', 0):,}" if p.get("credits_issued") else "—",
                p.get("primary_subtype", p.get("project_type", ""))[:12],
            )

        if len(projects) > 50:
            table.add_row("...", "...", f"[dim]{len(projects) - 50} more — see CSV export[/dim]",
                          "", "", "", "", "")
        console.print(table)

    def _print_scope3_table(self, scope3_results: list[Any]) -> None:
        if not scope3_results:
            return
        table = Table(
            title="[bold cyan]Scope 3 & VCM Classification[/bold cyan]",
            box=box.ROUNDED,
            show_lines=True,
            header_style="bold magenta",
        )
        table.add_column("Project", width=38)
        table.add_column("VCM?", justify="center", width=6)
        table.add_column("Scope 3 Categories", width=32)
        table.add_column("Likely Buyer Sectors", width=28)
        table.add_column("Confidence", justify="center", width=10)

        for r in scope3_results[:40]:
            vcm_flag = "[green]Yes[/green]" if r.is_vcm else "[red]No[/red]"
            cats = ", ".join(
                f"Cat {c}" for c in r.scope3_categories
            ) or "Cat 1"
            sectors = ", ".join(r.likely_buyer_sectors[:2])
            conf_color = {"high": "green", "medium": "yellow", "low": "red"}.get(
                r.confidence, "white"
            )
            table.add_row(
                r.project_name[:36],
                vcm_flag,
                cats[:30],
                sectors[:26],
                f"[{conf_color}]{r.confidence}[/{conf_color}]",
            )
        console.print(table)

    def _print_people_table(self, people: list[Any]) -> None:
        if not people:
            return
        table = Table(
            title=f"[bold cyan]People & Organizations Involved ({len(people)} unique)[/bold cyan]",
            box=box.ROUNDED,
            show_lines=True,
            header_style="bold magenta",
        )
        table.add_column("Name", width=30)
        table.add_column("Type", width=12)
        table.add_column("Role", width=26)
        table.add_column("Scope 3 Buyer?", justify="center", width=14)
        table.add_column("VCM?", justify="center", width=6)
        table.add_column("Projects", width=8, justify="right")
        table.add_column("Priority", justify="center", width=8)

        # Sort: high priority first, then by number of projects
        sorted_people = sorted(
            people,
            key=lambda x: (
                {"high": 0, "medium": 1, "low": 2}.get(
                    getattr(x, "contact_priority", "medium"), 1
                ),
                -len(getattr(x, "project_ids", [])),
            ),
        )

        for p in sorted_people[:60]:
            buyer = (
                "[green]Yes[/green]" if p.is_scope3_buyer
                else "[dim]No[/dim]" if p.is_scope3_buyer is False
                else "[yellow]?[/yellow]"
            )
            vcm = (
                "[green]Yes[/green]" if p.is_vcm_participant
                else "[dim]No[/dim]" if p.is_vcm_participant is False
                else "[yellow]?[/yellow]"
            )
            pri_color = {"high": "green", "medium": "yellow", "low": "dim"}.get(
                p.contact_priority, "white"
            )
            table.add_row(
                p.name[:28],
                p.type,
                p.role[:24],
                buyer,
                vcm,
                str(len(p.project_ids)),
                f"[{pri_color}]{p.contact_priority}[/{pri_color}]",
            )
        console.print(table)

    # ------------------------------------------------------------------
    # File exports
    # ------------------------------------------------------------------

    def export_projects_csv(self, projects: list[dict]) -> str:
        path = self.output_dir / f"soil_carbon_projects_{self.timestamp}.csv"
        if not projects:
            console.print("[yellow]No projects to export.[/yellow]")
            return str(path)

        fieldnames = [
            "registry", "project_id", "name", "country", "methodology",
            "project_type", "primary_subtype", "soil_subtypes", "status",
            "developer", "validator", "verifier",
            "credits_issued", "credits_retired",
            "registration_date", "crediting_period_start", "crediting_period_end",
            "description", "url", "sectoral_scope", "is_soil_carbon",
        ]

        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for p in projects:
                row = {k: p.get(k, "") for k in fieldnames}
                if isinstance(row.get("soil_subtypes"), list):
                    row["soil_subtypes"] = "; ".join(row["soil_subtypes"])
                writer.writerow(row)

        console.print(f"[green]Projects exported:[/green] {path}")
        return str(path)

    def export_people_csv(self, people: list[Any]) -> str:
        path = self.output_dir / f"soil_carbon_people_{self.timestamp}.csv"
        if not people:
            console.print("[yellow]No people to export.[/yellow]")
            return str(path)

        fieldnames = [
            "name", "type", "role", "organization", "relevance",
            "is_scope3_buyer", "is_vcm_participant", "contact_priority",
            "project_count", "project_ids", "project_names",
        ]

        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for p in people:
                d = p.to_dict()
                d["project_count"] = len(d.get("project_ids", []))
                d["project_ids"] = "; ".join(d.get("project_ids", []))
                d["project_names"] = "; ".join(d.get("project_names", []))
                writer.writerow({k: d.get(k, "") for k in fieldnames})

        console.print(f"[green]People exported:[/green] {path}")
        return str(path)

    def export_scope3_csv(self, scope3_results: list[Any]) -> str:
        path = self.output_dir / f"soil_carbon_scope3_{self.timestamp}.csv"
        if not scope3_results:
            return str(path)

        fieldnames = [
            "project_id", "project_name", "is_vcm", "vcm_registries",
            "scope3_categories", "scope3_category_names",
            "likely_buyer_sectors", "confidence", "reasoning",
        ]

        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in scope3_results:
                writer.writerow({
                    "project_id": r.project_id,
                    "project_name": r.project_name,
                    "is_vcm": r.is_vcm,
                    "vcm_registries": "; ".join(r.vcm_registries),
                    "scope3_categories": "; ".join(str(c) for c in r.scope3_categories),
                    "scope3_category_names": "; ".join(r.scope3_category_names),
                    "likely_buyer_sectors": "; ".join(r.likely_buyer_sectors),
                    "confidence": r.confidence,
                    "reasoning": r.reasoning,
                })

        console.print(f"[green]Scope 3 analysis exported:[/green] {path}")
        return str(path)

    def export_full_json(
        self,
        projects: list[dict],
        people: list[Any],
        scope3_results: list[Any],
    ) -> str:
        path = self.output_dir / f"soil_carbon_full_{self.timestamp}.json"

        scope3_map = {r.project_id: {
            "is_vcm": r.is_vcm,
            "vcm_registries": r.vcm_registries,
            "scope3_categories": r.scope3_categories,
            "scope3_category_names": r.scope3_category_names,
            "likely_buyer_sectors": r.likely_buyer_sectors,
            "confidence": r.confidence,
            "reasoning": r.reasoning,
        } for r in scope3_results}

        output = {
            "generated_at": datetime.now().isoformat(),
            "summary": {
                "total_projects": len(projects),
                "total_people": len(people),
                "vcm_projects": sum(1 for r in scope3_results if r.is_vcm),
                "scope3_projects": len(scope3_results),
            },
            "projects": [
                {**p, "scope3": scope3_map.get(str(p.get("project_id", "")))}
                for p in projects
            ],
            "people": [p.to_dict() for p in people],
        }

        with open(path, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, default=str)

        console.print(f"[green]Full JSON exported:[/green] {path}")
        return str(path)
