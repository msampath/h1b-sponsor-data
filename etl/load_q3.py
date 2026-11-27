"""Q3 FY2026 raw table loader. Keep — has verified FY2026 column maps."""

import io, os, sys, csv as _csv
import openpyxl, psycopg2
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
TEMP = Path("C:/Users/Admin/Downloads")
CHUNK = 100_000
SMOKE = "--smoke" in sys.argv   # python etl/load_q3.py --smoke -> 1000 rows, no DELETE

LCA_INT_COLS = {
    "total_worker_positions", "new_employment", "continued_employment",
    "change_previous_employment", "new_concurrent_employment",
    "change_employer", "amended_petition",
}

LCA_MAP = {
    # Verified against actual Q3 xlsx headers (98 cols)
    "case_number": "CASE_NUMBER",
    "case_status": "CASE_STATUS",
    "received_date": "RECEIVED_DATE",
    "decision_date": "DECISION_DATE",
    "original_cert_date": "ORIGINAL_CERT_DATE",
    "visa_class": "VISA_CLASS",
    "job_title": "JOB_TITLE",                         # was JOB_INFO_JOB_TITLE
    "soc_code": "SOC_CODE",
    "soc_title": "SOC_TITLE",
    "full_time_position": "FULL_TIME_POSITION",
    "begin_date": "BEGIN_DATE",                        # was EMPLOYMENT_START_DATE
    "end_date": "END_DATE",                            # was EMPLOYMENT_END_DATE
    "total_worker_positions": "TOTAL_WORKER_POSITIONS", # was TOTAL_WORKERS
    "new_employment": "NEW_EMPLOYMENT",
    "continued_employment": "CONTINUED_EMPLOYMENT",
    "change_previous_employment": "CHANGE_PREVIOUS_EMPLOYMENT",
    "new_concurrent_employment": "NEW_CONCURRENT_EMPLOYMENT",
    "change_employer": "CHANGE_EMPLOYER",
    "amended_petition": "AMENDED_PETITION",
    "employer_name": "EMPLOYER_NAME",
    "trade_name_dba": "TRADE_NAME_DBA",
    "employer_city": "EMPLOYER_CITY",
    "employer_state": "EMPLOYER_STATE",
    "employer_postal_code": "EMPLOYER_POSTAL_CODE",
    "employer_fein": "EMPLOYER_FEIN",
    "naics_code": "NAICS_CODE",
    "secondary_entity": "SECONDARY_ENTITY",
    "worksite_city": "WORKSITE_CITY",
    "worksite_county": "WORKSITE_COUNTY",
    "worksite_state": "WORKSITE_STATE",
    "worksite_postal_code": "WORKSITE_POSTAL_CODE",
    "wage_rate_of_pay_from": "WAGE_RATE_OF_PAY_FROM",
    "wage_rate_of_pay_to": "WAGE_RATE_OF_PAY_TO",
    "wage_unit_of_pay": "WAGE_UNIT_OF_PAY",
    "prevailing_wage": "PREVAILING_WAGE",
    "pw_unit_of_pay": "PW_UNIT_OF_PAY",
    "pw_wage_level": "PW_WAGE_LEVEL",
    "h_1b_dependent": "H_1B_DEPENDENT",               # was H-1B_DEPENDENT
    "willful_violator": "WILLFUL_VIOLATOR",
    "support_h1b": "SUPPORT_H1B",
    "agree_to_lc_statement": "AGREE_TO_LC_STATEMENT",
    "public_disclosure": "PUBLIC_DISCLOSURE",
}

PERM_INT_COLS = set()

PERM_MAP = {
    # Verified against actual Q3 xlsx headers (137 cols)
    "case_number": "CASE_NUMBER",
    "case_status": "CASE_STATUS",
    "received_date": "RECEIVED_DATE",
    "decision_date": "DECISION_DATE",
    "employer_name": "EMP_BUSINESS_NAME",
    "employer_trade_name": "EMP_TRADE_NAME",
    "employer_city": "EMP_CITY",
    "employer_state": "EMP_STATE",
    "employer_postal_code": "EMP_POSTCODE",
    "employer_fein": "EMP_FEIN",
    "naics_code": "EMP_NAICS",
    "job_title": "JOB_TITLE",                     # col 60; was JOB_INFO_JOB_TITLE
    "pw_soc_code": "PWD_SOC_CODE",                 # col 58; was PW_SOC_CODE
    "pw_soc_title": "PWD_SOC_TITLE",               # col 59; was PW_SOC_TITLE
    "pw_skill_level": None,                        # not in Q3 file
    "pw_wage": None,                               # not in Q3 file
    "pw_unit_of_pay": None,                        # not in Q3 file
    "pw_wage_source": None,                        # not in Q3 file
    "wage_offer_from": "JOB_OPP_WAGE_FROM",        # col 62
    "wage_offer_to": "JOB_OPP_WAGE_TO",            # col 63
    "wage_offer_unit_of_pay": "JOB_OPP_WAGE_PER",  # col 64
    "worksite_city": "PRIMARY_WORKSITE_CITY",       # col 69
    "worksite_state": "PRIMARY_WORKSITE_STATE",     # col 71
    "worksite_postal_code": "PRIMARY_WORKSITE_POSTAL_CODE", # col 72
    "bls_area": "PRIMARY_WORKSITE_BLS_AREA",        # col 73
    "source_form": None,
}

PWD_INT_COLS = set()

PWD_MAP = {
    "case_number": "CASE_NUMBER",
    "case_status": "CASE_STATUS",
    "received_date": "RECEIVED_DATE",
    "determination_date": "DETERMINATION_DATE",
    "visa_class": "VISA_CLASS",
    "employer_legal_business_name": "EMPLOYER_LEGAL_BUSINESS_NAME",
    "trade_name_dba": "TRADE_NAME_DBA",
    "employer_city": "EMPLOYER_CITY",
    "employer_state": "EMPLOYER_STATE",
    "employer_postal_code": "EMPLOYER_POSTAL_CODE",
    "employer_fein": "EMPLOYER_FEIN",
    "naics_code": "NAICS_CODE",
    "job_title": "JOB_TITLE",
    "suggested_soc_code": "SUGGESTED_SOC_CODE",
    "suggested_soc_title": "SUGGESTED_SOC_TITLE",
    "primary_worksite_city": "PRIMARY_WORKSITE_CITY",
    "primary_worksite_county": "PRIMARY_WORKSITE_COUNTY",
    "primary_worksite_state": "PRIMARY_WORKSITE_STATE",
    "primary_worksite_postal_code": "PRIMARY_WORKSITE_POSTAL_CODE",
    "pwd_soc_code": "PWD_SOC_CODE",
    "pwd_soc_title": "PWD_SOC_TITLE",
    "pwd_wage_rate": "PWD_WAGE_RATE",
    "pwd_unit_of_pay": "PWD_UNIT_OF_PAY",
    "pwd_oes_wage_level": "PWD_OES_WAGE_LEVEL",
    "pwd_wage_source": "PWD_WAGE_SOURCE",
    "pwd_survey_name": "PWD_SURVEY_NAME",
    "alt_pwd_wage_rate": "ALT_PWD_WAGE_RATE",
    "alt_pwd_unit_of_pay": "ALT_PWD_UNIT_OF_PAY",
    "alt_pwd_oes_wage_level": "ALT_PWD_OES_WAGE_LEVEL",
    "bls_area": "BLS_AREA",    # col 123; was BLS_AREA_CODE
    "source_form": None,
}

TABLES = [
    ("lca_disclosure",  TEMP / "LCA Data/LCA_Disclosure_Data_FY2026_Q3.xlsx",  LCA_MAP,  LCA_INT_COLS),
    ("perm_disclosure", TEMP / "PERM Data/PERM_Disclosure_Data_FY2026_Q3.xlsx", PERM_MAP, PERM_INT_COLS),
    ("pwd_disclosure",  TEMP / "PWD Data/PW_Disclosure_Data_FY2026_Q3.xlsx",    PWD_MAP,  PWD_INT_COLS),
]


def validate_headers(tables):
    errors = []
    for table, path, col_map, _ in tables:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        hdrs = [str(h).strip() if h else '' for h in next(ws.iter_rows(values_only=True))]
        wb.close()
        missing = [v for v in col_map.values() if v and v not in hdrs]
        if missing:
            errors.append(f"{table}: xlsx columns not found: {missing}\n"
                          f"  First 50 headers: {hdrs[:50]}")
    if errors:
        raise SystemExit("\n".join(errors))
    print("header validation passed for all three files")


def load_table(cur, table, xlsx_path, col_map, int_cols, quarter=3):
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb.active
    all_rows = ws.iter_rows(values_only=True)
    hdrs = [str(h).strip() if h else '' for h in next(all_rows)]
    idx = {h: i for i, h in enumerate(hdrs)}

    out_cols = list(col_map.keys()) + ["source_fiscal_year", "source_quarter"]
    col_list = ", ".join(out_cols)
    copy_sql = (f"COPY public.{table} ({col_list}) "
                f"FROM STDIN WITH (FORMAT CSV, HEADER, NULL '')")

    total = 0
    done = False
    while not done:
        buf = io.StringIO()
        w = _csv.writer(buf, lineterminator='\n')
        w.writerow(out_cols)
        chunk_n = 0
        for row in all_rows:
            # Skip phantom trailing rows that openpyxl yields past real data (max_row artifact)
            if row[idx["CASE_NUMBER"]] is None:
                continue
            vals = []
            for col, xlsx_col in col_map.items():
                if xlsx_col is None:
                    vals.append('')
                else:
                    v = row[idx[xlsx_col]]
                    if v is None:
                        vals.append('')
                    elif col in int_cols and isinstance(v, float):
                        vals.append(int(v))
                    else:
                        vals.append(v)
            vals += [2026, quarter]
            w.writerow(vals)
            chunk_n += 1
            total += 1
            if SMOKE and total >= 1000:
                done = True
                break
            if chunk_n >= CHUNK:
                break
        else:
            done = True

        if chunk_n == 0:
            break
        buf.seek(0)
        cur.copy_expert(copy_sql, buf)
        print(f"  {total:,} rows loaded...", flush=True)

    wb.close()
    return total


def main():
    load_dotenv(ROOT / ".env")

    validate_headers(TABLES)

    conn = psycopg2.connect(
        host=os.environ["POSTGRES_HOST"],
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ.get("SOURCE_DB", "lca"),
    )
    conn.autocommit = False  # explicit transaction per table

    for table, path, col_map, int_cols in TABLES:
        print(f"\n{'[SMOKE] ' if SMOKE else ''}loading {table} from {path.name}...")
        try:
            with conn.cursor() as cur:
                if not SMOKE:
                    cur.execute(f"DELETE FROM public.{table} WHERE source_fiscal_year = 2026")
                n = load_table(cur, table, path, col_map, int_cols)
                if not SMOKE:
                    # Sanity: no phantom rows should have slipped through
                    cur.execute(
                        f"SELECT COUNT(*) FROM public.{table} "
                        f"WHERE source_fiscal_year = 2026 AND case_number IS NULL"
                    )
                    nulls = cur.fetchone()[0]
                    if nulls > 0:
                        raise RuntimeError(f"{table}: {nulls:,} rows with NULL case_number after load")
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        print(f"  {n:,} rows {'sampled' if SMOKE else 'loaded'}")

    conn.close()
    print("\ndone.")


if __name__ == "__main__":
    main()
