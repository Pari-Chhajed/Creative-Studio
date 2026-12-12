"""Command line tools:  python -m app.cli export [file] | import <file>"""
import json
import sys
from datetime import datetime
from pathlib import Path

from .config import get_settings
from .database import SessionLocal
from .schemas import BackupFile
from .services import backup


def main(argv: list[str]) -> int:
    if len(argv) < 1 or argv[0] not in {"export", "import"}:
        print(__doc__)
        return 2
    with SessionLocal() as db:
        if argv[0] == "export":
            target = Path(argv[1]) if len(argv) > 1 else (
                get_settings().backup_dir / f"bgs-backup-{datetime.now():%Y%m%d-%H%M%S}.json")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(backup.export_data(db), indent=2), encoding="utf-8")
            print(f"Exported to {target}")
        else:
            if len(argv) < 2:
                print("import needs a file path")
                return 2
            result = backup.import_data(db, BackupFile.model_validate_json(Path(argv[1]).read_text(encoding="utf-8")))
            print(f"Imported {result.imported}, skipped {result.skipped_existing} already present")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
