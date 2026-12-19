# AtlasPay — Zero-Downtime Oracle Database Migration

[Oracle Database Free](https://www.google.com/search?q=https%3A%2F%2Fhub.docker.com%2Fr%2Fgvenzl%2Foracle-free)
[](https://docs.liquibase.com/)
[](https://fastapi.tiangolo.com/)
[](https://docs.locust.io/)

> **Master S2IA — Oracle Database Administration (2026–2027)**  
> **Authors:** IKID Younes & Abderrahmane Sadraoui  
> **Supervising Professor:** Prof. Youness Khourdifi

## Overview

**AtlasPay** demonstrates an end-to-end, **zero-downtime relational schema migration** on **Oracle Database Free** using the **Expand–Backfill–Contract (EBC)** pattern orchestrated by **Liquibase**.

The platform transitions a live digital-wallet ledger from legacy decimal `MAD` storage (**V1**, port `8001`) to exact integer minor units (`amount_minor`), multi-currency support (`MAD`, `EUR`, `USD`), explicit transfer fees (`fee_minor`), and idempotency-key duplicate protection (**V2**, port `8002`) — **without stopping incoming traffic**.

## Repository Structure

```text
atlaspay-low-downtime/
├── app/
│   ├── ui/
│   │   ├── atlaspay.html          # Live operations console (V1 :8001 / V2 :8002 toggle)
│   │   └── *.png / *.jpeg         # Brand logos and icons
│   ├── v1/
│   │   ├── db.py                  # python-oracledb connection pool (min=5, max=20)
│   │   ├── main.py                # Legacy FastAPI V1 service (port 8001)
│   │   └── requirements.txt       # Python dependencies
│   └── v2/
│       ├── db.py                  # Shared Oracle connection pool config
│       └── main.py                # Upgraded FastAPI V2 service (port 8002)
├── db/
│   ├── liquibase/
│   │   ├── changelog-master.xml   # Master Liquibase execution sequence
│   │   ├── 01_expand.sql          # Phase 1: nullable columns, UNIQUE key, sync trigger
│   │   ├── 02_backfill.sql        # Phase 2: 5,000-row batched historical backfill
│   │   ├── 03_contract.sql        # Phase 3: NOT NULL, CHECKs, drop trigger & amount
│   │   └── lib/                   # Place ojdbc11.jar here (gitignored)
│   └── sql/
│       ├── 01_v1_schema.sql       # Baseline V1 schema + 1,000 accounts / 10,000 TX seed
│       └── verify_consistency.sql # Pre-Contract reconciliation & changelog audit
├── docs/                          # Locust HTML/CSV reports & verification captures
├── tests/
│   ├── locustfile_v1.py           # 500-VU load test for V1 (:8001)
│   └── locustfile_v2.py           # 500-VU load test for V2 (:8002)
├── reset_demo.sql                 # Utility script to reset Post-Contract DB for live demos
└── .gitignore                     # Excludes .env, venv, __pycache__, and *.jar
```

## Migration Pattern: Expand → Backfill → Contract

All 7 changesets are tracked in Oracle's `DATABASECHANGELOG` table with rollback definitions:

| Phase | File | Changesets | Description |
| :--- | :--- | :--- | :--- |
| **1. Expand** | `01_expand.sql` | `01-expand-columns`, `02-expand-constraints`, `03-sync-trigger` | Adds nullable `amount_minor`, `currency_code`, `fee_minor`, and `UNIQUE (idempotency_key)`. Deploys bidirectional trigger `trg_tx_sync_amount` (EUR `10.80`, USD `10.00`, MAD `1.00`) so V1 and V2 coexist live. |
| **2. Backfill** | `02_backfill.sql` | `04-backfill-transactions` | Updates historical `NULL` rows in batches of `ROWNUM <= 5000` with intermediate `COMMIT`s and `NVL` idempotency to avoid long locks and UNDO pressure. |
| **3. Contract** | `03_contract.sql` | `05-contract-constraints`, `06-drop-legacy-trigger`, `07-drop-legacy-amount` | Enforces `NOT NULL` and `CHECK` constraints (`amount_minor > 0`, `fee_minor >= 0`, `currency_code IN ('MAD','EUR','USD')`), drops `trg_tx_sync_amount`, and removes legacy column `amount`. |

> **Note:** Re-running `db/sql/verify_consistency.sql` *after* Phase 3 intentionally raises `ORA-00904: "AMOUNT": invalid identifier` on its legacy parity query — confirming that `07-drop-legacy-amount` dropped the old column.

## Quick Start

### 1. Environment Configuration
Create a `.env` file at the project root (**never commit it**):

```env
ORACLE_USER=atlaspay
ORACLE_PASSWORD=<your_password>
ORACLE_DSN=localhost:1521/FREEPDB1
```

Make sure Oracle Free (`oracle-db`) is running on port `1521`:

```bash
docker start oracle-db
docker ps
```

### 2. Run Liquibase Migrations
Place `ojdbc11.jar` inside `db/liquibase/lib/`, then run from `db/liquibase/`:

```bash
set -a && source ../../.env && set +a
docker run --rm --network host -v "$(pwd):/liquibase/changelog" liquibase/liquibase:latest \
  --url="jdbc:oracle:thin:@//localhost:1521/FREEPDB1" \
  --username="$ORACLE_USER" \
  --password="$ORACLE_PASSWORD" \
  --changeLogFile=changelog-master.xml \
  --classpath=/liquibase/changelog/lib/ojdbc11.jar \
  update
```

### 3. Install Dependencies & Start APIs
```bash
pip install -r app/v1/requirements.txt
```

Start each service in its own terminal (from inside `app/v1` and `app/v2`):

```bash
# Terminal 1 — Legacy API V1
cd app/v1
uvicorn main:app --host 127.0.0.1 --port 8001

# Terminal 2 — Current API V2
cd app/v2
uvicorn main:app --host 127.0.0.1 --port 8002
```

- **Swagger Docs:** `http://127.0.0.1:8001/docs` (V1) and `http://127.0.0.1:8002/docs` (V2)
- **Live Operations Console:** Open `app/ui/atlaspay.html` in a browser and toggle between **Legacy API (:8001)** and **Current API (:8002)**.

### 4. Run Load Tests (Locust)
```bash
# V1 benchmark
locust -f tests/locustfile_v1.py --host http://127.0.0.1:8001

# V2 benchmark
locust -f tests/locustfile_v2.py --host http://127.0.0.1:8002
```

## Verified Results

### Data Integrity & Auditability
- **1,000** active accounts · **28,427** verified transactions post-Contract
- **0** `NULL` values across `amount_minor`, `currency_code`, and `fee_minor` · **0** invalid amounts
- **7 / 7** Liquibase changesets applied chronologically in `DATABASECHANGELOG`
- Live UI verified exact minor-unit persistence (`TX #28535`: `25.50 EUR` → `2550` minor units) and duplicate-payment blocking (`pay-kvbqn7vl` blocked)

### Performance Benchmark (500 Concurrent Users)

| Metric | AtlasPay V1 (`:8001`) | AtlasPay V2 (`:8002`) | Delta |
| :--- | ---: | ---: | ---: |
| **Total Requests** | 34,367 (3m 29s) | 10,393 (1m 35s) | — |
| **Average / Peak RPS** | 163.69 / 213.8 | 108.55 / 131.4 | -33.7% |
| **Mean Latency** | 2,480.69 ms | 3,776.19 ms | +52.2% |
| **p50 / p95 / p99 Latency** | 2,100 / 4,600 / 5,700 ms | 3,600 / 6,000 / 7,400 ms | +30.4–71.4% |
| **`GET /transactions?limit=50` Payload** | 6,429.39 B | 11,397.49 B | +77.3% |
| **HTTP Failure Rate** | **0.00%** | **0.00%** | **0 fails / 44,760 req** |

*Higher V2 latency reflects single-host connection-pool queueing and +77.3% richer JSON payloads (`amount_minor`, `currency_code`, `fee_minor`, UUID `idempotency_key`).*

## References
- [Oracle Database Free & ORA-00904 Reference](https://docs.oracle.com/error-help/db/ora-00904/)
- [Liquibase Documentation](https://docs.liquibase.com/)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Locust Documentation](https://docs.locust.io/)
- [Evolutionary Database Design — Expand and Contract (Sadalage & Fowler)](https://martinfowler.com/articles/evodb.html)
