"""Operational commands.

    python -m app.cli bootstrap
    PLAYOPS_ADMIN_PASSWORD=... python -m app.cli create-admin --email a@b.c --name "Nama"
"""

import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.bootstrap import bootstrap, create_admin
from app.core.db import SessionLocal
from app.models.org import User


def main() -> None:
    parser = argparse.ArgumentParser(prog="playops")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("bootstrap", help="Create/refresh permissions, default roles, statuses, priorities")
    ca = sub.add_parser("create-admin", help="Create the first Manager account")
    ca.add_argument("--email", required=True)
    ca.add_argument("--name", required=True)
    ca.add_argument("--code", default="ADM-001")
    sub.add_parser("run-jobs", help="Run scheduled jobs once (reminders, preventive maintenance)")
    args = parser.parse_args()

    with SessionLocal() as db:
        if args.cmd == "bootstrap":
            bootstrap(db)
            print("Bootstrap complete.")
        elif args.cmd == "run-jobs":
            from app.services.scheduler import run_jobs
            print(run_jobs(db))
        elif args.cmd == "create-admin":
            bootstrap(db)
            if db.execute(select(User).where(User.email == args.email.lower())).first():
                print("User already exists.", file=sys.stderr)
                sys.exit(1)
            password = os.environ.get("PLAYOPS_ADMIN_PASSWORD") or getpass.getpass("Password: ")
            if len(password) < 10:
                print("Password must be at least 10 characters.", file=sys.stderr)
                sys.exit(1)
            create_admin(db, args.email, password, args.name, args.code)
            print(f"Manager account created for {args.email} (must change password at first login).")


if __name__ == "__main__":
    main()
