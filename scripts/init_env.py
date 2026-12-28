"""Create .env from .env.example with generated secrets. Never overwrites .env.

In the main checkout:
    uv run --no-project scripts/init_env.py

In a worktree, reuse the main checkout's database container with a separate
database and separate ports:
    uv run --no-project scripts/init_env.py --from <main checkout>/.env --name s03 --offset 3
"""

import argparse
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def set_value(text: str, key: str, value: str) -> str:
    return re.sub(rf"(?m)^{key}=.*$", lambda _: f"{key}={value}", text)


def get_value(text: str, key: str) -> str:
    match = re.search(rf"(?m)^{key}=(.*)$", text)
    if not match:
        sys.exit(f"{key} is missing from the source file")
    return match.group(1).strip()


def fresh(text: str) -> str:
    password = secrets.token_urlsafe(24)
    text = set_value(text, "POSTGRES_PASSWORD", password)
    text = text.replace("tms:change-me@", f"tms:{password}@")
    text = set_value(text, "AUTH_SECRET", secrets.token_urlsafe(48))
    return set_value(text, "SUPERADMIN_PASSWORD", secrets.token_urlsafe(18))


def for_worktree(text: str, name: str, offset: int) -> str:
    backend = int(get_value(text, "BACKEND_PORT")) + offset
    frontend = int(get_value(text, "FRONTEND_PORT")) + offset
    url = re.sub(r"/[^/]*$", f"/bbm_tms_{name}", get_value(text, "DATABASE_URL"))
    for key, value in {
        "DATABASE_URL": url,
        "BACKEND_PORT": str(backend),
        "FRONTEND_PORT": str(frontend),
        "CORS_ORIGINS": f"http://localhost:{frontend}",
        "VITE_API_URL": f"http://localhost:{backend}",
        "AUTH_SECRET": secrets.token_urlsafe(48),
    }.items():
        text = set_value(text, key, value)
    # Left out, so the tests here use this worktree's own <database>_test. They
    # drop their database, so two worktrees must never share one.
    return re.sub(r"(?im)^\s*(export\s+)?TEST_DATABASE_URL\s*=.*\n?", "", text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="source", type=Path, help=".env of the main checkout")
    parser.add_argument("--name", help="worktree name, such as s03")
    parser.add_argument("--offset", type=int, help="number added to both ports")
    args = parser.parse_args()

    target = ROOT / ".env"
    if target.exists():
        sys.exit(f"{target} already exists, nothing changed")

    if args.source:
        if not args.name or not re.fullmatch(r"[a-z0-9_]{1,20}", args.name) or not args.offset:
            sys.exit("--from also needs --name (a-z, 0-9, _) and a non-zero --offset")
        if "test" in args.name:
            sys.exit('--name cannot contain "test": tests drop databases with such names')
        text = for_worktree(args.source.read_text(encoding="utf-8"), args.name, args.offset)
    else:
        text = fresh((ROOT / ".env.example").read_text(encoding="utf-8"))
    target.write_text(text, encoding="utf-8")
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
