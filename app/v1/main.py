from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from db import init_pool, close_pool, get_connection
from fastapi.middleware.cors import CORSMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_pool()
    yield
    close_pool()


app = FastAPI(title="AtlasPay API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class TransferRequest(BaseModel):
    sender_id: int
    receiver_id: int
    amount: float = Field(gt=0)


@app.get("/health")
def health():
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM dual")
                cur.fetchone()
        return {"status": "ok", "version": "v1"}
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
                "SELECT tx_id, sender_id, receiver_id, amount, status, created_at "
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
            "amount": float(r[3]),
            "status": r[4],
            "created_at": r[5].isoformat(),
        }
        for r in rows
    ]


@app.post("/transactions", status_code=201)
def create_transaction(req: TransferRequest):
    if req.sender_id == req.receiver_id:
        raise HTTPException(status_code=400, detail="Sender and receiver must differ")

    with get_connection() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE accounts SET balance = balance - :amount "
                    "WHERE account_id = :sender_id AND balance >= :amount",
                    {"amount": req.amount, "sender_id": req.sender_id},
                )
                if cur.rowcount == 0:
                    raise HTTPException(
                        status_code=400, detail="Insufficient balance or sender not found"
                    )

                cur.execute(
                    "UPDATE accounts SET balance = balance + :amount "
                    "WHERE account_id = :receiver_id",
                    {"amount": req.amount, "receiver_id": req.receiver_id},
                )
                if cur.rowcount == 0:
                    raise HTTPException(status_code=404, detail="Receiver not found")

                tx_id_var = cur.var(int)
                cur.execute(
                    "INSERT INTO transactions (sender_id, receiver_id, amount, status) "
                    "VALUES (:sender_id, :receiver_id, :amount, 'COMPLETED') "
                    "RETURNING tx_id INTO :tx_id",
                    {
                        "sender_id": req.sender_id,
                        "receiver_id": req.receiver_id,
                        "amount": req.amount,
                        "tx_id": tx_id_var,
                    },
                )
                tx_id = tx_id_var.getvalue()[0]

            conn.commit()
            return {"tx_id": tx_id, "status": "COMPLETED"}
        except HTTPException:
            conn.rollback()
            raise
        except Exception as exc:
            conn.rollback()
            raise HTTPException(status_code=500, detail=str(exc))
        