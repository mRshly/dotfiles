import sys
from pathlib import Path

from . import material, review, sandbox


def main():
    command, flake, number, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), Path(sys.argv[4]).resolve()
    if command == "material":
        material.collect(flake, number, out)
        return 0
    try:
        return review.run(flake, number, out)
    except sandbox.SandboxError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
