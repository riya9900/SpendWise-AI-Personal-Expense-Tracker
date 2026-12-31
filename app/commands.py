"""Terminal commands, run as:  flask --app app <name>"""
import secrets
import sqlite3
from contextlib import closing

import click
from flask import current_app
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash

from . import auth_store, backups


@click.command("backup-db")
@with_appcontext
def backup_db_command():
    """Copy the database safely, even while the app is running."""
    try:
        click.echo(f"Backup saved: {backups.make_backup(current_app.config['DATABASE'])}")
    except backups.BackupError as error:
        raise click.ClickException(str(error)) from None


def count_records(path):
    try:
        with closing(sqlite3.connect(path)) as connection:
            return connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    except sqlite3.DatabaseError:
        return "an unknown number of"


@click.command("restore-db")
@click.argument("backup_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--yes", is_flag=True, help="Do not ask before replacing.")
@with_appcontext
def restore_db_command(backup_file, yes):
    """Replace your records with a backup. The current ones are saved first."""
    database = current_app.config["DATABASE"]
    if not yes:
        click.confirm(f"Replace {count_records(database)} current transactions with "
                      f"{count_records(backup_file)} from the backup?", abort=True)
    try:
        saved = backups.restore(database, backup_file)
    except backups.BackupError as error:
        raise click.ClickException(str(error)) from None
    click.echo("Restored." + (f" The records from before are in: {saved}" if saved else ""))


@click.command("clear-login-limits")
@with_appcontext
def clear_login_limits_command():
    """Forget wrong-password counts, so login works again at once."""
    auth_store.clear_attempts(current_app.config["AUTH_DATABASE"])
    click.echo("Login limits cleared.")


@click.command("end-sessions")
@with_appcontext
def end_sessions_command():
    """Log every browser out."""
    auth_store.end_all_sessions(current_app.config["AUTH_DATABASE"])
    click.echo("Everyone is logged out.")


@click.command("make-login")
def make_login_command():
    """Print the two settings that switch on the login. Nothing is saved."""
    password = click.prompt("New password (12 or more characters)", hide_input=True,
                            confirmation_prompt=True)
    if not 12 <= len(password) <= 200:
        raise click.ClickException("Use 12 to 200 characters.")
    click.echo("\nAdd these two lines to your settings (never to the project):\n")
    click.echo(f"SPENDWISE_PASSWORD_HASH={generate_password_hash(password)}")
    click.echo(f"SPENDWISE_SECRET_KEY={secrets.token_hex(32)}")


def init_app(app):
    for command in (backup_db_command, restore_db_command, clear_login_limits_command,
                    end_sessions_command, make_login_command):
        app.cli.add_command(command)
