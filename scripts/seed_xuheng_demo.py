"""Create the bundled local review example without overwriting existing content."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from application.audit.services.demo_novel import install_demo_novel
from infrastructure.persistence.database.connection import get_database


def main():
    db = get_database()
    try:
        result = install_demo_novel(db)
        print(f"Example ready: {len(result['issues'])} conflicts; {len(result['uncertain'])} uncertain.")
        print("Open http://127.0.0.1:8005/book/xuheng-demo/review/2")
    finally:
        db.close_all()


if __name__ == "__main__":
    main()
