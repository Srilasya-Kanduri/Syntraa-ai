"""Start SYNTRA from the project root (works the same on Windows, macOS and Linux).

python run.py            start the app at http://localhost:8000
python run.py --seed     create the database and load demo data, then exit
python run.py --reset    erase everything and reload demo data, then exit
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "backend"))

if __name__ == "__main__":
    if "--seed" in sys.argv or "--reset" in sys.argv:
        from syntra.db.seed import seed
        from syntra.db.database import Database
        from syntra.config import load_settings
        database = Database(load_settings().db_path)
        loaded = seed(database, reset="--reset" in sys.argv)
        print(f"{database.path}: " + ("demo data loaded" if loaded else "data already present"))
    else:
        from syntra.main import main
        main()
