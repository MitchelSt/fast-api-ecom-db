from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.database import create_db_and_tables
from app.domains.customers.endpoints import router as customers_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(title="Webshop API", version="1.0.0", lifespan=lifespan)

router = customers_router
app.include_router(router, prefix="/api")


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    # The request-scoped session closes and rolls back an unfinished transaction.
    return JSONResponse(status_code=409, content={"detail": "Database integrity conflict"})


@app.get("/", tags=["health"])
def health_check():
    return {"status": "ok"}
