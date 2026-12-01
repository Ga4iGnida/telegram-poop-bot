"""Export the legacy PostgreSQL database to a D1-compatible SQL file.

Usage (PowerShell):
  $env:DATABASE_URL="postgresql://..."
  python scripts/export_to_d1.py --out data.sql
  .\\node_modules\\.bin\\wrangler d1 execute DB --remote --file=data.sql

The script emits INSERT OR REPLACE statements, so it is safe to re-run on a
partially imported database. Rows are batched 25 at a time to stay comfortably
below D1's SQL statement limits.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from decimal import Decimal

TABLES = [
    "settings",
    "target_profiles",
    "messages",
    "chat_members",
    "game_scores",
    "game_saves",
    "raid_events",
    "raid_participants",
    "raid_daily",
    "admin_log",
    "player_meta",
    "player_cards",
    "player_talents",
    "player_allies",
    "player_gacha_pity",
    "player_daily_shop",
    "player_achievements",
    "player_decks",
    "raid_solo_runs",
]

BATCH = 25


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def literal(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float, Decimal)):
        return str(value)
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return "'" + value.isoformat(sep=" " if isinstance(value, dt.datetime) else "T") + "'"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, (bytes, bytearray, memoryview)):
        return "X'" + bytes(value).hex() + "'"
    return "'" + str(value).replace("'", "''") + "'"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=os.getenv("DATABASE_URL", ""), help="PostgreSQL URL")
    parser.add_argument("--out", default="data.sql", help="output SQL file")
    parser.add_argument("--tables", default="", help="comma-separated subset (default: all)")
    args = parser.parse_args()

    url = (args.url or "").strip()
    if not url:
        print("DATABASE_URL or --url is required", file=sys.stderr)
        return 2
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]

    try:
        import psycopg2
    except ImportError:
        print("psycopg2 is required: pip install psycopg2-binary", file=sys.stderr)
        return 2

    tables = [t.strip() for t in args.tables.split(",") if t.strip()] or TABLES
    conn = psycopg2.connect(url)
    conn.autocommit = False
    total_rows = 0

    with open(args.out, "w", encoding="utf-8", newline="\n") as out:
        out.write("-- Exported from PostgreSQL for Cloudflare D1\n")
        out.write("-- Apply with: wrangler d1 execute DB --remote --file=data.sql\n\n")
        with conn.cursor() as cur:
            for table in tables:
                cur.execute(
                    """
                    SELECT column_name FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = %s
                    ORDER BY ordinal_position;
                    """,
                    (table,),
                )
                columns = [r[0] for r in cur.fetchall()]
                if not columns:
                    print(f"skip {table}: not found")
                    continue
                cur.execute(f"SELECT {', '.join(quote_ident(c) for c in columns)} FROM {quote_ident(table)}")
                rows = cur.fetchall()
                if not rows:
                    print(f"{table}: 0 rows")
                    continue
                out.write(f"-- {table}: {len(rows)} rows\n")
                for start in range(0, len(rows), BATCH):
                    chunk = rows[start:start + BATCH]
                    values = ",\n".join(
                        "(" + ", ".join(literal(v) for v in row) + ")" for row in chunk
                    )
                    cols = ", ".join(quote_ident(c) for c in columns)
                    out.write(f"INSERT OR REPLACE INTO {quote_ident(table)} ({cols}) VALUES\n{values};\n")
                out.write("\n")
                total_rows += len(rows)
                print(f"{table}: {len(rows)} rows")
    conn.close()
    print(f"\nWrote {total_rows} rows to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
