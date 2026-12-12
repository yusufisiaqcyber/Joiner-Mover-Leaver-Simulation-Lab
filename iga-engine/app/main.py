from fastapi import FastAPI
from . import hr_events_router, approvals_router, scim_router

app = FastAPI(
    title="IGA Engine",
    description="Provisioning logic, entitlement rules, approval workflows + SCIM 2.0 gateway",
    version="0.1.0",
)

app.include_router(hr_events_router.router)
app.include_router(approvals_router.router)
app.include_router(scim_router.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/identities")
def list_identities():
    from sqlalchemy import text
    from .db import get_conn
    with get_conn() as conn:
        rows = conn.execute(text("SELECT * FROM identities ORDER BY id")).fetchall()
    return [dict(r._mapping) for r in rows]
