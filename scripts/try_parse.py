"""See what the agents will receive from a CV. Run: python -m scripts.try_parse path/to/cv.pdf

Use made-up CVs only. The output prints CV text to your screen, never to a log file.
"""

import sys
from pathlib import Path

from app.errors import AppError
from app.parsing import parse_cv


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.try_parse <file.pdf or file.docx>")
    path = Path(sys.argv[1])
    try:
        result = parse_cv(path.name, path.read_bytes())
    except AppError as error:
        sys.exit(f"{error.status_code} {error.code}: {error.message}")
    print(result.text)
    print(f"\n--- {len(result.text)} characters, {len(result.removed_lines)} suspicious lines removed")


if __name__ == "__main__":
    main()
