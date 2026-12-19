from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from db import init_pool, close_pool, get_connection
from fastapi.middleware.cors import CORSMiddleware

# Demo FX rates; production should fetch live rates
FX_TO_MAD = {"MAD": 1.0, "EUR": 10.80, "USD": 10.00}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_pool()
    yield
    close_pool()


app = FastAPI(title="AtlasPay API", version="2.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class TransferRequestV2(BaseModel):
    sender_id: int
    receiver_id: int
    amount_minor: int = Field(gt=0)
    currency_code: str = Field(default="MAD", min_length=3, max_length=3)
    fee_minor: int = Field(default=0, ge=0)
    idempotency_key: str = Field(min_length=4, max_length=64)


@app.get("/health")
def health():
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM dual")
                cur.fetchone()
        return {"status": "ok", "version": "v2"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/accounts")
def list_accounts(limit: int = Query(default=50, ge=1, le=500)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT account_id, full_name, email, balance "
                "FROM accounts ORDER BY account_id "
                "FETCH FIRST :limit ROWS ONLY",
                {"limit": limit},
            )
            rows = cur.fetchall()
    return [
        {
            "account_id": r[0],
            "full_name": r[1],
            "email": r[2],
            "balance": float(r[3]),
        }
        for r in rows
    ]


@app.get("/transactions")
def list_transactions(limit: int = Query(default=50, ge=1, le=500)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT tx_id, sender_id, receiver_id, "
                "amount_minor, currency_code, fee_minor, "
                "idempotency_key, status, created_at "
                "FROM transactions ORDER BY tx_id DESC "
                "FETCH FIRST :limit ROWS ONLY",
                {"limit": limit},
            )
            rows = cur.fetchall()
    return [
        {
            "tx_id": r[0],
            "sender_id": r[1],
            "receiver_id": r[2],
            "amount_minor": int(r[3]),
            "currency_code": r[4].strip(),
            "fee_minor": int(r[5]),
            "idempotency_key": r[6],
            "status": r[7],
            "created_at": r[8].isoformat(),
        }
        for r in rows
    ]


@app.post("/transactions", status_code=201)
def create_transaction(req: TransferRequestV2):
    if req.sender_id == req.receiver_id:
        raise HTTPException(status_code=400, detail="Sender and receiver must differ")

    currency = req.currency_code.upper()
    if currency not in FX_TO_MAD:
        raise HTTPException(status_code=400, detail="Unsupported currency")

    rate = FX_TO_MAD[currency]
    total_debit = round(((req.amount_minor + req.fee_minor) / 100.0) * rate, 2)
    credit_amount = round((req.amount_minor / 100.0) * rate, 2)

    with get_connection() as conn:
        try:
            with conn.cursor() as cur:
                # Return existing transaction if client retries with same key
                cur.execute(
                    "SELECT tx_id, status FROM transactions WHERE idempotency_key = :key",
                    {"key": req.idempotency_key},
                )
                existing = cur.fetchone()
                if existing:
                    return {
                        "tx_id": existing[0],
                        "status": existing[1],
                        "duplicate": True,
                    }

                cur.execute(
                    "UPDATE accounts SET balance = balance - :debit "
                    "WHERE account_id = :sender_id AND balance >= :debit",
                    {"debit": total_debit, "sender_id": req.sender_id},
                )
                if cur.rowcount == 0:
                    raise HTTPException(
                        status_code=400, detail="Insufficient balance or sender not found"
                    )

                cur.execute(
                    "UPDATE accounts SET balance = balance + :credit "
                    "WHERE account_id = :receiver_id",
                    {"credit": credit_amount, "receiver_id": req.receiver_id},
                )
                if cur.rowcount == 0:
                    raise HTTPException(status_code=404, detail="Receiver not found")

                tx_id_var = cur.var(int)
                cur.execute(
                    "INSERT INTO transactions "
                    "(sender_id, receiver_id, amount_minor, currency_code, fee_minor, idempotency_key, status) "
                    "VALUES (:sender_id, :receiver_id, :amount_minor, :currency_code, :fee_minor, :key, 'COMPLETED') "
                    "RETURNING tx_id INTO :tx_id",
                    {
                        "sender_id": req.sender_id,
                        "receiver_id": req.receiver_id,
                        "amount_minor": req.amount_minor,
                        "currency_code": currency,
                        "fee_minor": req.fee_minor,
                        "key": req.idempotency_key,
                        "tx_id": tx_id_var,
                    },
                )
                tx_id = tx_id_var.getvalue()[0]

            conn.commit()
            return {"tx_id": tx_id, "status": "COMPLETED", "duplicate": False}
        except HTTPException:
            conn.rollback()
            raise
        except Exception as exc:
            conn.rollback()
            raise HTTPException(status_code=500, detail=str(exc))