import os
import oracledb
from dotenv import load_dotenv

load_dotenv()

pool = None


def init_pool():
    global pool
    if pool is None:
        pool = oracledb.create_pool(
            user=os.environ["ORACLE_USER"],
            password=os.environ["ORACLE_PASSWORD"],
            dsn=os.environ["ORACLE_DSN"],
            min=5,
            max=20,
            increment=2,
            getmode=oracledb.POOL_GETMODE_WAIT,
        )


def close_pool():
    global pool
    if pool is not None:
        pool.close()
        pool = None


def get_connection():
    # Caller handles commit/rollback before exiting the context
    return pool.acquire()