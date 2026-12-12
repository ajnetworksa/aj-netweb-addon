#!/usr/bin/env python3
"""
Licence build check (CI).

  python3 tools/check_license_build.py            every add-on copy of ajn_license.py, ajn_headers.py and ajn_tls.py equals the one in
                                                  licensing/
  python3 tools/check_license_build.py --release  also: the public key (and Remote Access root CA) are set, so the
                                                  build enforces licences - an empty key = "developer build" where
                                                  nothing is checked, which must never reach a customer
  python3 tools/check_license_build.py --fix      rewrite the add-on copies from licensing/ (same as `ajn-license.py
                                                  sync` without touching the key fields)

Only public material is ever checked here: the Ed25519 public key and the CA *certificate*. A private key in any
copy fails the check.
"""
import argparse
import base64
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CANON = os.path.join(ROOT, "licensing", "ajn_license.py")
ADDONS = ["ajnetweb_dashboard", "ajnetweb_adhan", "ajnetweb_cctv", "ajnetweb_intercom", "ajnetweb_sharing"]
SHARED = {"ajn_license.py": ADDONS, "ajn_headers.py": ADDONS,
          "ajn_tls.py": ["ajnetweb_cctv", "ajnetweb_intercom"]}


def fields(src: str):
    pub = re.search(r'^PUBLIC_KEY = "(.*)"$', src, re.M)
    ca = re.search(r'^ROOT_CA_PEM = """(.*?)"""$', src, re.M | re.S)
    return (pub.group(1) if pub else None), (ca.group(1).strip() if ca else None)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", action="store_true")
    ap.add_argument("--fix", action="store_true")
    a = ap.parse_args(argv)
    with open(CANON, encoding="utf-8") as f:
        canon = f.read()
    errors = []
    if "PRIVATE KEY" in canon:
        errors.append("licensing/ajn_license.py contains a PRIVATE KEY - remove it at once")
    for name, addons in SHARED.items():
        with open(os.path.join(ROOT, "licensing", name), encoding="utf-8") as f:
            master = f.read()
        for d in addons:
            path = os.path.join(ROOT, d, name)
            try:
                with open(path, encoding="utf-8") as f:
                    copy = f.read()
            except OSError:
                copy = None
            if copy != master:
                if a.fix:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(master)
                    print(f"rewrote {d}/{name}")
                else:
                    errors.append(f"{d}/{name} differs from licensing/{name} "
                                  "(run: python3 tools/check_license_build.py --fix, or ajn-license.py sync)")
    pub, ca = fields(canon)
    if pub is None or ca is None:
        errors.append("licensing/ajn_license.py: PUBLIC_KEY / ROOT_CA_PEM lines not found")
    elif pub:
        try:
            if len(base64.b64decode(pub, validate=True)) != 32:
                raise ValueError
        except ValueError:
            errors.append("PUBLIC_KEY is not a raw Ed25519 public key (base64 of 32 bytes)")
    if a.release and not pub:
        errors.append("PUBLIC_KEY is empty: this would be a developer build that enforces no licence. "
                      "Run tools/license/ajn-license.py keygen --install (once, on the owner's computer) and sync.")
    if a.release and not ca:
        print("warning: ROOT_CA_PEM is empty - Remote Access sites need an offline licence key", file=sys.stderr)
    for e in errors:
        print(f"error: {e}", file=sys.stderr)
    if not errors:
        print("licence build check: OK" + (" (release)" if a.release else ""))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
