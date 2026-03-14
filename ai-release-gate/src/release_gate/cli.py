"""CLI for the AI Release Gate."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from release_gate.config import load_config
from release_gate.core.gate import Gate
from release_gate.core.registry import Registry
from release_gate.core.report import generate_report, generate_report_text
from release_gate.core.runner import DummyBackend
from release_gate.models import ThresholdPolicy
from release_gate.store import Store

console = Console()


@click.group()
@click.option("--db", default="release_gate.db", help="Path to SQLite database.")
@click.pass_context
def cli(ctx, db):
    """AI Release Gate — release control for private LLM systems."""
    ctx.ensure_object(dict)
    ctx.obj["db"] = db


@cli.command()
@click.argument("config_path", type=click.Path(exists=True))
@click.option("--output", "-o", type=click.Path(), help="Write report to file.")
@click.option("--format", "fmt", type=click.Choice(["text", "markdown"]), default="text")
@click.pass_context
def evaluate(ctx, config_path, output, fmt):
    """Run a release gate evaluation from a config file."""
    store = Store(ctx.obj["db"])
    config = load_config(config_path)

    registry = Registry(store=store)
    baseline = registry.register_baseline(
        name=config.baseline.get("name", "baseline"),
        config=config.baseline,
        description=config.baseline.get("description", ""),
    )
    candidate = registry.register_candidate(
        name=config.candidate.get("name", "candidate"),
        config=config.candidate,
        description=config.candidate.get("description", ""),
    )

    policy = ThresholdPolicy(**config.policy) if config.policy else ThresholdPolicy()

    # Use DummyBackend for now — real integrations plug in here
    backend = DummyBackend()
    gate = Gate(policy=policy, store=store)
    decision = gate.evaluate(baseline, candidate, config.suites, backend)

    if fmt == "markdown":
        report = generate_report(decision)
    else:
        report = generate_report_text(decision)

    if output:
        Path(output).write_text(report)
        console.print(f"Report written to {output}")
    else:
        console.print(report)

    # Print summary
    color = "green" if decision.status.value == "passed" else "red"
    console.print(
        Panel(
            f"[bold {color}]{decision.status.value.upper()}[/bold {color}]",
            title="Release Decision",
            subtitle=f"ID: {decision.id}",
        )
    )

    store.close()
    sys.exit(0 if decision.status.value == "passed" else 1)


@cli.command()
@click.pass_context
def history(ctx):
    """Show recent release decisions."""
    store = Store(ctx.obj["db"])
    decisions = store.list_decisions()

    if not decisions:
        console.print("No release decisions found.")
        store.close()
        return

    table = Table(title="Release History")
    table.add_column("ID", style="dim")
    table.add_column("Status")
    table.add_column("Candidate")
    table.add_column("Baseline")
    table.add_column("Decided At")

    for d in decisions:
        status = d["status"]
        color = "green" if status == "passed" else "red" if status == "failed" else "yellow"
        table.add_row(
            d["id"],
            f"[{color}]{status}[/{color}]",
            d.get("candidate_name", "?"),
            d.get("baseline_name", "?"),
            d.get("decided_at", "?"),
        )

    console.print(table)
    store.close()


@cli.command()
@click.argument("decision_id")
@click.pass_context
def show(ctx, decision_id):
    """Show details of a specific release decision."""
    store = Store(ctx.obj["db"])
    d = store.get_decision(decision_id)

    if not d:
        console.print(f"Decision {decision_id} not found.")
        store.close()
        return

    console.print(Panel(json.dumps(dict(d), indent=2, default=str), title=f"Decision {decision_id}"))
    store.close()


if __name__ == "__main__":
    cli()
