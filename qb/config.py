import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(".env.local", override=False)  # di kontainer file ini tidak ada
OLTP_APP_DSN = os.environ["QB_OLTP_APP_DSN"]
OLTP_RO_DSN = os.environ["QB_OLTP_RO_DSN"]
DW_DSN = os.environ["QB_DW_DSN"]
PII_SALT = os.environ["QB_PII_SALT"]
PROJECT_DIR = Path(os.environ.get("QB_PROJECT_DIR", ".")).resolve()
DATA_DIR = PROJECT_DIR / "data"
EXPORT_DIR = PROJECT_DIR / "exports" / "tableau"