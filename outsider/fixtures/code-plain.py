"""Word frequency counter.

Reads a UTF-8 text file and prints the ten most common words with their
counts, most common first. It is for anyone who wants a quick look at the
vocabulary of a text. Words are lower-cased runs of letters; digits and
punctuation are ignored. Intended as a command-line tool:

    python code-plain.py book.txt

Tested by hand on small files only; very large files are read into memory
at once, which is a known limitation.
"""

import re
import sys
from collections import Counter

WORD = re.compile(r"[^\W\d_]+")


def top_words(text: str, n: int = 10) -> list[tuple[str, int]]:
    """Return the n most common words in text as (word, count) pairs."""
    return Counter(w.lower() for w in WORD.findall(text)).most_common(n)


def main(path: str) -> None:
    with open(path, encoding="utf-8") as fh:
        for word, count in top_words(fh.read()):
            print(f"{count:6d}  {word}")


if __name__ == "__main__":
    main(sys.argv[1])
