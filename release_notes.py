"""Extract the tagged release's entry from CHANGELOG.md for GitHub Releases."""
import re
import sys
from pathlib import Path


def notes(tag, text):
    version = tag.removeprefix('v')
    match = re.search(r'^## ' + re.escape(version) + r'\s*\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    if not match or not match.group(1).strip():
        raise ValueError(f'Нет записи в CHANGELOG.md для {version}')
    return match.group(1).strip()


if __name__ == '__main__':
    print(notes(sys.argv[1], Path('CHANGELOG.md').read_text(encoding='utf-8')))
