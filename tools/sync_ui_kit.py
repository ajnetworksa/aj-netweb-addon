#!/usr/bin/env python3
"""Copy the shared UI kit (ajnetweb-ui/src/look/ajn-ui.css + ajn-ui.js) into every add-on's www/.
Rules: ajnetweb-ui/docs/07-ui-rules.md. tests/test_ui_kit.py checks that the copies are identical."""
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILES = ["ajn-ui.css", "ajn-ui.js"]


def targets():
    return sorted(p.parent for p in ROOT.glob("ajnetweb_*/www/index.html"))


def main():
    for www in targets():
        for name in FILES:
            src = ROOT / "ajnetweb-ui/src/look" / name
            dst = www / name
            if not dst.exists() or dst.read_bytes() != src.read_bytes():
                shutil.copyfile(src, dst)
                print(f"updated {dst.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
