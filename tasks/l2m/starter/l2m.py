"""LaTeX-to-Markdown converter.

Usage:  python l2m.py INPUT_FILE [options]
The options and the expected behavior are defined in the requirements.
"""

import sys


def main(argv: list[str]) -> int:
    """Convert one LaTeX file from command-line arguments and return the exit code.

    - argv: the command-line arguments without the program name,
      e.g. ["notes.tex", "-o", "out/notes.md"].
    - Return 0 on success and a non-zero value on any error.
    - Write the result to the output file and errors to stderr.
    - Do not call sys.exit() inside this function; return the exit code instead.
    - This function may be called many times in one process. Keep no state between calls.
    """
    raise NotImplementedError("not implemented yet")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
