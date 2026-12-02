"""Replay one 053 study from a private 052 archive, using that installation's dependency Python."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study', choices=('bridge','kernel','contact','transfer'))
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='A new JSON file outside the installation.')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output file to preserve the previous run.')
    archive = Archive(args.archive)
    identity = archive.load_install()
    if args.study == 'bridge':
        from bridge import run
    elif args.study == 'kernel':
        from kernel import run
    elif args.study == 'contact':
        from contact import run
    else:
        from transfer import run
    result = run(archive)
    result.update(source=identity['source_sha256'], evidence_index=archive.index_sha, inputs=archive.used)
    with args.output.open('x', encoding='utf8', newline='\n') as out:
        json.dump(result, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write('\n')


if __name__ == '__main__':
    main()
