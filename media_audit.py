"""Read-only report of Word-native files and database references.

Run from the project directory: python media_audit.py
This script never changes the database or deletes files.
"""

import argparse
import sqlite3
from pathlib import Path


FILE_FIELDS = (
    ("originals", "exams_wordnativetest", "original_file"),
    ("variants", "exams_wordnativevariant", "docx_file"),
    ("scans", "exams_wordnativescansession", "upload_file"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "project_root",
        nargs="?",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Folder containing db.sqlite3 and media (default: script folder)",
    )
    args = parser.parse_args()
    media_root = args.project_root / "media"
    db_path = args.project_root / "db.sqlite3"

    if not db_path.is_file():
        raise SystemExit(f"Database not found: {db_path}")

    database = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        total_orphans = 0
        total_bytes = 0
        total_missing = 0

        for folder, table, column in FILE_FIELDS:
            references = {
                name
                for (name,) in database.execute(
                    f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL AND {column} != ''"
                )
            }

            files = [path for path in (media_root / "word_native" / folder).rglob("*") if path.is_file()]
            orphans = [
                path
                for path in files
                if path.relative_to(media_root).as_posix() not in references
            ]
            missing = [name for name in references if not (media_root / name).is_file()]
            orphan_bytes = sum(path.stat().st_size for path in orphans)

            total_orphans += len(orphans)
            total_bytes += orphan_bytes
            total_missing += len(missing)

            print(
                f"{folder}: {len(files)} files, {len(orphans)} unreferenced "
                f"({orphan_bytes / 1024**2:.1f} MiB), {len(missing)} missing references"
            )

        print(
            f"TOTAL: {total_orphans} unreferenced files "
            f"({total_bytes / 1024**2:.1f} MiB), {total_missing} missing references"
        )
    finally:
        database.close()


if __name__ == "__main__":
    main()
