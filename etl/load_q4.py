"""Q4 FY2026 raw table loader. Reuses load_q3's verified FY2026 column maps.

The three Q4 files do not behave the same way, so they do not load the same way:

  PERM, PW  cumulative for the fiscal year. Replace every FY2026 row.
  LCA       Q4 only (Jul-Sep decisions; 119,207 rows = DOL's Q4 "Total
            Processed"). Append it. A case decided again in Q4 supersedes its
            earlier FY2026 row, the same "most recent determination" rule DOL
            applies inside a cumulative file.

Usage:
    python etl/load_q4.py            # load all three
    python etl/load_q4.py --check    # validate headers only, touch nothing
"""

import os, sys
import psycopg2
from dotenv import load_dotenv

from load_q3 import (ROOT, TEMP, LCA_MAP, LCA_INT_COLS, PERM_MAP, PERM_INT_COLS,
                     PWD_MAP, PWD_INT_COLS, validate_headers, load_table)

QUARTER = 4

# (table, path, column map, int columns, cumulative?)
TABLES = [
    ("lca_disclosure",  TEMP / "LCA Data/LCA_Disclosure_Data_FY2026_Q4.xlsx",  LCA_MAP,  LCA_INT_COLS,  False),
    ("perm_disclosure", TEMP / "PERM Data/PERM_Disclosure_Data_FY2026_Q4.xlsx", PERM_MAP, PERM_INT_COLS, True),
    ("pwd_disclosure",  TEMP / "PWD Data/PW_Disclosure_Data_FY2026_Q4.xlsx",    PWD_MAP,  PWD_INT_COLS,  True),
]


def main():
    load_dotenv(ROOT / ".env")
    validate_headers([t[:4] for t in TABLES])
    if "--check" in sys.argv:
        return

    conn = psycopg2.connect(
        host=os.environ["POSTGRES_HOST"],
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ.get("SOURCE_DB", "lca"),
    )
    conn.autocommit = False  # one transaction per table

    for table, path, col_map, int_cols, cumulative in TABLES:
        print(f"\nloading {table} from {path.name} "
              f"({'replace FY2026' if cumulative else 'append Q4'})...")
        try:
            with conn.cursor() as cur:
                if cumulative:
                    cur.execute(f"DELETE FROM public.{table} WHERE source_fiscal_year = 2026")
                else:
                    # Re-runnable: drop a previous Q4 append, keep Q1-Q3.
                    cur.execute(f"DELETE FROM public.{table} "
                                f"WHERE source_fiscal_year = 2026 AND source_quarter = {QUARTER}")
                print(f"  deleted {cur.rowcount:,} rows")
                n = load_table(cur, table, path, col_map, int_cols, quarter=QUARTER)
                if not cumulative:
                    cur.execute(f"""
                        DELETE FROM public.{table} o
                        WHERE o.source_fiscal_year = 2026 AND o.source_quarter < {QUARTER}
                          AND EXISTS (SELECT 1 FROM public.{table} n
                                      WHERE n.source_fiscal_year = 2026
                                        AND n.source_quarter = {QUARTER}
                                        AND n.case_number = o.case_number)
                    """)
                    print(f"  superseded {cur.rowcount:,} earlier FY2026 rows re-decided in Q4")
                cur.execute(
                    f"SELECT COUNT(*), COUNT(DISTINCT case_number), "
                    f"COUNT(*) FILTER (WHERE case_number IS NULL) "
                    f"FROM public.{table} WHERE source_fiscal_year = 2026"
                )
                total, distinct, nulls = cur.fetchone()
                if nulls:
                    raise RuntimeError(f"{table}: {nulls:,} rows with NULL case_number after load")
                print(f"  {n:,} rows loaded; FY2026 now {total:,} rows, {distinct:,} distinct cases")
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    conn.close()
    print("\ndone.")


if __name__ == "__main__":
    main()
