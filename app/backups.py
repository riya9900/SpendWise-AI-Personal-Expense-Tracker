"""Make, prune and restore copies of the database with SQLite's backup feature."""
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path


class BackupError(Exception):
    pass


def check(connection):
    """Raise unless this is a healthy SpendWise database."""
    try:
        healthy = connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    except sqlite3.DatabaseError:
        healthy, names = False, set()
    if not healthy or not {"categories", "transactions"} <= names:
        raise BackupError("That file is not a healthy SpendWise database.")


def make_backup(database, label=""):
    """Copy the database into backups/ next to it. Safe while the app runs."""
    database = Path(database)
    if not database.is_file():
        raise BackupError("There is no database to back up yet.")
    folder = database.parent / "backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    name = f"{database.stem}-{label + '-' if label else ''}{datetime.now():%Y%m%d-%H%M%S}.db"
    target = folder / name
    if target.exists():
        raise BackupError("A backup was just made. Try again in a second.")
    with closing(sqlite3.connect(database)) as source, \
            closing(sqlite3.connect(target)) as copy:
        source.backup(copy)
        check(copy)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass  # some disks do not support file permissions
    return target


def automatic_backups(database):
    database = Path(database)
    return sorted((database.parent / "backups").glob(f"{database.stem}-auto-*.db"))


def backup_if_due(database, every_hours, keep):
    """Make an automatic backup when the newest is old. Manual ones are never removed."""
    existing = automatic_backups(database)
    if existing:
        age = datetime.now().timestamp() - existing[-1].stat().st_mtime
        if age < every_hours * 3600:
            return None
    target = make_backup(database, "auto")
    for old in automatic_backups(database)[:-keep]:
        old.unlink()
    return target


def restore(database, backup_file):
    """Replace the records with a backup, after saving what is there now."""
    backup_file, database = Path(backup_file), Path(database)
    if not backup_file.is_file():
        raise BackupError("That backup file does not exist.")
    if database.is_file() and backup_file.samefile(database):
        raise BackupError("Choose a backup, not the database itself.")
    with closing(sqlite3.connect(f"{backup_file.resolve().as_uri()}?mode=ro", uri=True)) as source:
        check(source)
        saved = make_backup(database, "before-restore") if database.is_file() else None
        with closing(sqlite3.connect(database)) as target:
            source.backup(target)
    return saved
