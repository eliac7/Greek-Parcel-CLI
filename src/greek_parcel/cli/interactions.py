import typer
from rich.console import Console
from rich.markup import escape

from greek_parcel.services.history import add_to_history, is_in_history

console = Console()


def _save(tracking_number: str, courier: str, alias=None) -> None:
    if add_to_history(tracking_number, courier, alias):
        console.print(f"[green]Saved {escape(tracking_number)} to history.[/green]")
    else:
        typer.echo("Warning: could not save tracking number to history.", err=True)


def handle_history_save(
    tracking_number: str, courier: str, save: bool, no_save: bool, is_json: bool
):
    """
    Handle the interactive logic for saving a tracking number to history.

    Args:
        tracking_number: The tracking number found.
        courier: The courier name.
        save: Flag to force saving (skips all prompts).
        no_save: Flag to force NOT saving.
        is_json: Flag indicating if output is JSON (suppress prompts).
    """
    if no_save:
        return

    if is_json:
        if save:
            _save(tracking_number, courier)
        return

    if is_in_history(tracking_number):
        add_to_history(tracking_number, courier)
        return

    if save:
        _save(tracking_number, courier)
        return

    if typer.confirm("Save this tracking number to history?", default=False):
        alias = typer.prompt(
            "Optional alias (press Enter to skip)", default="", show_default=False
        ).strip()[:100]
        _save(tracking_number, courier, alias)
