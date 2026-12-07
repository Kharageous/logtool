# logtool.py — analyzing JSON-per-line logs

import sys
import json
import argparse
from collections import defaultdict

def save_to_db(result, db_url):
    """Save the analysis result to PostgreSQL."""
    import psycopg2

    conn = psycopg2.connect(db_url)

    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS analyses (
                    id SERIAL PRIMARY KEY,
                    analyzed_at TIMESTAMP DEFAULT NOW(),
                    levels JSONB,
                    services JSONB,
                    skipped INTEGER
                )
            """)
            cur.execute(
                "INSERT INTO analyses (levels, services, skipped) VALUES (%s, %s, %s)",
                (
                    json.dumps(result["levels"]),
                    json.dumps(result["services"]),
                    result["skipped"],
                ),
            )

        conn.commit()

    except Exception:
        try:
            conn.rollback()
        except Exception:
            # Preserve the original database error.
            pass
        raise

    finally:
        conn.close()

def analyze(path: str) -> dict | None:
    level_counter = defaultdict(int)
    service_counter = defaultdict(int)
    skipped = 0
    skipped_reasons = defaultdict(int)

    try:
        f = open(path, encoding="utf-8")
    except FileNotFoundError:
        print(f"Error: file not found: {path}", file=sys.stderr)
        return None
    except IsADirectoryError:
        print(f"Error: path is a directory: {path}", file=sys.stderr)
        return None
    except PermissionError:
        print(f"Error: permission denied: {path}", file=sys.stderr)
        return None

    try:
        with f:
            for line in f:
                try:
                    record = json.loads(line)

                    if not isinstance(record, dict):
                        skipped += 1
                        skipped_reasons["invalid record type"] += 1
                        continue

                    for key in ("level", "service"):
                        if key not in record:
                            skipped += 1
                            skipped_reasons[f"missing key '{key}'"] += 1
                            break
                    else:
                        if not isinstance(record["level"], str):
                            skipped += 1
                            skipped_reasons["invalid type for key 'level'"] += 1
                            continue

                        if not isinstance(record["service"], str):
                            skipped += 1
                            skipped_reasons["invalid type for key 'service'"] += 1
                            continue

                        level_counter[record["level"]] += 1
                        service_counter[record["service"]] += 1

                except json.JSONDecodeError:
                    skipped += 1
                    skipped_reasons["bad json"] += 1

    except UnicodeDecodeError:
        print(f"Error: invalid UTF-8 encoding in file: {path}", file=sys.stderr)
        return None


    
    return {
        "levels": dict(level_counter),
        "services": dict(service_counter),
        "skipped": skipped,
        "reasons": dict(skipped_reasons),
    }

def print_report(result, show_reasons, top_n=None):
    levels = result["levels"]
    services = result["services"]

    if top_n is not None:
        levels = dict(sorted(levels.items(), key=lambda x: -x[1])[:top_n])
        services = dict(sorted(services.items(), key=lambda x: -x[1])[:top_n])

    print(f"Levels:   {levels}")
    print(f"Services: {services}")
    print(f"Skipped:  {result['skipped']}")
    if show_reasons:
        print("Reasons:")
        for reason, count in result["reasons"].items():
            print(f"  {reason}: {count}")


def main():
    parser = argparse.ArgumentParser(description="Analyze JSON-per-line logs")
    parser.add_argument("path", help="Path to the log file to analyze")
    parser.add_argument("--show-reasons", action="store_true",
                        help="Show why lines were skipped")
    parser.add_argument("--json", action="store_true",
                        help="Output raw JSON instead of formatted text")
    parser.add_argument(
            "--top",
            type=int,
            default=None,
            help="Show only the top N entries (levels and services)",
        )
    parser.add_argument(
            "--db",
            type=str,
            default=None,
            help="PostgreSQL connection URL (e.g., postgresql://user:pass@host:5432/db)",
        )
    args = parser.parse_args()
    

    result = analyze(args.path)

    if result is None:
        sys.exit(1)

    if args.db:
        import psycopg2

        try:
            save_to_db(result, args.db)
        except psycopg2.Error as exc:
            print(f"Database error: {exc}", file=sys.stderr)
            sys.exit(1)

        print("Saved analysis to database")

    elif args.json:
        print(json.dumps(result, indent=2))
    else:
        print_report(result, args.show_reasons, args.top)

if __name__ == "__main__":
    main()
    

# End of logtool.py