import logging
import os
import sys
import time
from contextlib import nullcontext
from typing import Optional

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from greek_parcel import __version__
from greek_parcel.cli.interactions import handle_history_save
from greek_parcel.core.constants import ERROR_TRACKING_PACKAGE
from greek_parcel.core.exceptions import (
    CourierNotFoundError,
    InvalidTrackingNumberError,
)
from greek_parcel.core.logging_config import setup_logging
from greek_parcel.core.models import Package
from greek_parcel.core.validation import normalize_tracking_number
from greek_parcel.services.history import (
    load_history,
    remove_from_history,
    update_alias,
)
from greek_parcel.services.tracking import Outcome, lookup, refresh_history
from greek_parcel.services.watcher import change_message, snapshot_from_package
from greek_parcel.trackers import (
    canonical_courier_name,
    get_tracker,
    list_couriers,
)
from greek_parcel.trackers.registry import identify_courier
from greek_parcel.utils.display import display_package, display_package_json
from greek_parcel.utils.notify import send_notification

def _configure_utf8(stream) -> None:
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError, ValueError):
        pass


if os.name == "nt":
    try:
        import ctypes

        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    except Exception:
        pass
for _stream in (sys.stdout, sys.stderr):
    _configure_utf8(_stream)

app = typer.Typer(help="Greek Parcel Tracking CLI")
console = Console()
err_console = Console(stderr=True)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"greek-parcel-cli {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show the version and exit.",
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose logging."
    ),
) -> None:
    setup_logging(logging.DEBUG if verbose else logging.WARNING)


def _spinner(message: str, enabled: bool):
    if not enabled:
        return nullcontext()
    return console.status(message, spinner="dots")


def _normalize_or_exit(tracking_number: str) -> str:
    try:
        return normalize_tracking_number(tracking_number)
    except InvalidTrackingNumberError as e:
        err_console.print(f"[bold red]{escape(str(e))}[/bold red]")
        raise typer.Exit(code=2) from e


def _resolve_courier_or_exit(courier: Optional[str]) -> Optional[str]:
    if not courier:
        return None
    canonical = canonical_courier_name(courier)
    if not canonical:
        err_console.print(f"[bold red]Unknown courier: {escape(courier)}[/bold red]")
        raise typer.Exit(code=1)
    return canonical


def _report_failure(result, json_output: bool) -> None:
    if json_output:
        display_package_json(Package())
    if result.outcome is Outcome.ERROR:
        if len(result.couriers) == 1:
            courier = result.couriers[0]
            message = ERROR_TRACKING_PACKAGE.format(
                error=str(result.errors.get(courier, "unknown error"))
            )
        else:
            details = "; ".join(
                f"{name}: {result.errors[name]}"
                for name in result.couriers
                if name in result.errors
            )
            message = f"Could not query any courier ({details})."
    else:
        message = (
            f"Could not find tracking number {result.tracking_number} "
            "in any supported courier."
        )
    err_console.print(f"[bold red]{escape(message)}[/bold red]")
    raise typer.Exit(code=1)


@app.command()
def list():
    """List all supported couriers."""
    table = Table(title="Supported Couriers")
    table.add_column("Name", style="cyan")
    for courier in list_couriers():
        table.add_row(escape(courier))
    console.print(table)


@app.command()
def track(
    tracking_number: str,
    courier: str = typer.Option(
        None,
        "--courier",
        "-c",
        help="Courier name. If omitted, searches all.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        "-j",
        help="Output results as JSON instead of a formatted table.",
    ),
    save: bool = typer.Option(
        False,
        "--save",
        "-s",
        help="Automatically save to history without prompting.",
    ),
    no_save: bool = typer.Option(
        False,
        "--no-save",
        help="Do not save to history and do not prompt.",
    ),
):
    """
    Track a parcel.

    If found, you will be asked to save it to your history (unless --save or --no-save is used).
    """
    tracking_number = _normalize_or_exit(tracking_number)
    if save and no_save:
        err_console.print(
            "[bold red]--save and --no-save cannot be used together.[/bold red]"
        )
        raise typer.Exit(code=2)

    selected = _resolve_courier_or_exit(courier)
    if not selected and not json_output:
        detected = identify_courier(tracking_number)
        if detected:
            console.print(
                f"[dim]Detected potential couriers: {escape(', '.join(detected))}[/dim]"
            )
        else:
            console.print(
                "[dim]Could not identify courier format. Checking all...[/dim]"
            )

    spinner_enabled = not json_output and console.is_terminal
    status_message = (
        f"Tracking with {escape(courier)}..."
        if selected
        else "Searching for package..."
    )
    with _spinner(status_message, spinner_enabled):
        try:
            result = lookup(tracking_number, courier=selected)
        except CourierNotFoundError as e:
            err_console.print(f"[bold red]{escape(str(e))}[/bold red]")
            raise typer.Exit(code=1) from e

    if result.outcome is not Outcome.FOUND:
        _report_failure(result, json_output)

    package = result.package
    if json_output:
        display_package_json(package)
    else:
        display_package(package)
    handle_history_save(
        tracking_number, result.found_courier, save, no_save, json_output
    )


@app.command()
def history():
    """Show tracking history."""
    history_data = load_history()
    if not history_data:
        console.print("[yellow]No tracking history found.[/yellow]")
        return

    table = Table(title="Tracking History")
    table.add_column("Alias", style="magenta")
    table.add_column("Courier", style="cyan")
    table.add_column("Tracking Number", style="green")

    for item in history_data:
        table.add_row(
            escape(str(item.get("alias", ""))),
            escape(str(item.get("courier", ""))),
            escape(str(item.get("tracking_number", ""))),
        )
    console.print(table)


@app.command()
def forget(tracking_number: str):
    """Remove a tracking number from history."""
    normalized = _normalize_or_exit(tracking_number)
    if remove_from_history(normalized):
        console.print(f"[green]Removed {escape(normalized)} from history.[/green]")
    else:
        console.print(
            f"[yellow]Tracking number {escape(normalized)} was not found in history.[/yellow]"
        )


@app.command()
def rename(tracking_number: str, alias: str):
    """Assign an alias to a tracking number."""
    normalized = _normalize_or_exit(tracking_number)
    clean_alias = alias.strip()[:100]
    if update_alias(normalized, clean_alias):
        console.print(
            f"[green]Assigned alias '{escape(clean_alias)}' to {escape(normalized)}.[/green]"
        )
    else:
        console.print(
            f"[red]Tracking number {escape(normalized)} not found in history.[/red]"
        )
        raise typer.Exit(code=1)


@app.command()
def refresh():
    """Track all items in history and show their current status."""
    history_data = load_history()
    if not history_data:
        console.print("[yellow]No tracking history found.[/yellow]")
        return

    results = refresh_history(history_data)
    for item, package, error in results:
        number = item["tracking_number"]
        alias = item.get("alias", "")
        display_name = f"{alias} ({number})" if alias else number
        console.print(f"\n[bold blue]Checking {escape(display_name)}...[/bold blue]")
        if error is not None:
            err_console.print(
                f"[red]Error tracking {escape(str(number))}: {escape(str(error))}[/red]"
            )
        elif package is not None:
            display_package(package)


def _resolve_watch_courier(
    tracking_number: str, courier: Optional[str]
) -> str:
    selected = _resolve_courier_or_exit(courier)
    if selected:
        return selected

    candidates = identify_courier(tracking_number)
    if len(candidates) == 1:
        console.print(
            f"[green]Auto-detected courier: {escape(candidates[0])}[/green]"
        )
        return candidates[0]
    if len(candidates) > 1:
        console.print(
            f"[yellow]Multiple potential couriers found: "
            f"{escape(', '.join(candidates))}[/yellow]"
        )
        console.print("Please specify one with --courier")
        raise typer.Exit(code=1)
    console.print(
        "[red]Could not auto-detect courier. Please specify with --courier[/red]"
    )
    raise typer.Exit(code=1)


@app.command()
def watch(
    tracking_number: str,
    courier: str = typer.Option(
        None,
        "--courier",
        "-c",
        help="Courier name. If omitted, attempts auto-detection.",
    ),
    interval: int = typer.Option(
        600,
        "--interval",
        "-i",
        help="Polling interval in seconds (minimum 30, default: 600s / 10m).",
    ),
):
    """
    Watch a package for updates. Sends a desktop notification when status changes.
    """
    if interval < 30:
        err_console.print(
            "[bold red]--interval must be at least 30 seconds.[/bold red]"
        )
        raise typer.Exit(code=2)
    tracking_number = _normalize_or_exit(tracking_number)

    selected_courier = _resolve_watch_courier(tracking_number, courier)
    tracker = get_tracker(selected_courier)
    if not tracker:
        err_console.print(f"[red]Unknown courier: {escape(selected_courier)}[/red]")
        raise typer.Exit(code=1)

    console.print(
        f"[bold blue]Watching {escape(tracking_number)} "
        f"({escape(selected_courier)})[/bold blue]"
    )
    console.print(
        f"[dim]Polling every {interval} seconds. Press Ctrl+C to stop.[/dim]\n"
    )

    last_snapshot = None
    try:
        while True:
            try:
                package = tracker.track(tracking_number)
                snapshot = snapshot_from_package(package)
                timestamp = time.strftime("%H:%M:%S")
                if snapshot is None:
                    console.print(
                        f"[yellow]{timestamp} - Package not found yet...[/yellow]"
                    )
                elif last_snapshot is None:
                    console.print(
                        f"[green]{timestamp} - Initial Status: "
                        f"{escape(snapshot.status)} ({escape(snapshot.location)})[/green]"
                    )
                    last_snapshot = snapshot
                else:
                    msg = change_message(last_snapshot, snapshot)
                    if msg is not None:
                        console.print(
                            f"[bold magenta]{timestamp} - UPDATE: "
                            f"{escape(msg)}[/bold magenta]"
                        )
                        send_notification(
                            title=f"Package Update ({selected_courier})",
                            message=msg,
                        )
                        last_snapshot = snapshot
                    else:
                        console.print(
                            f"[dim]{timestamp} - No change...[/dim]"
                        )
            except Exception as e:
                console.print(f"[red]Error checking status: {escape(str(e))}[/red]")
            time.sleep(interval)
    except KeyboardInterrupt:
        console.print("\n[bold red]Stopped watching.[/bold red]")


if __name__ == "__main__":
    app()
