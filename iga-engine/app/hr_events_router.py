"""
In a full build this would poll OrangeHRM's API or receive a webhook.
For the lab, POST here manually (or from a small script) to simulate
HR firing a joiner / mover / leaver event, and watch it flow through
the IGA engine.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from .db import get_conn, log_audit
from . import keycloak_client
from .notifications import send_email
from .approvals_router import raise_request

router = APIRouter(prefix="/hr-events", tags=["hr-events"])


class JoinerIn(BaseModel):
    employee_id: str
    first_name: str
    last_name: str
    email: str
    department: str | None = None
    job_title: str | None = None
    manager_email: str | None = None


class MoverIn(BaseModel):
    employee_id: str
    department: str | None = None
    job_title: str | None = None
    manager_email: str | None = None


class LeaverIn(BaseModel):
    employee_id: str


@router.post("/joiner", status_code=201)
def joiner(evt: JoinerIn):
    with get_conn() as conn:
        existing = conn.execute(
            text("SELECT id FROM identities WHERE employee_id = :emp"),
            {"emp": evt.employee_id},
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Identity already exists")

        row = conn.execute(
            text(
                "INSERT INTO identities "
                "(employee_id, first_name, last_name, email, department, job_title, manager_email, hr_event, status) "
                "VALUES (:emp, :first, :last, :email, :dept, :title, :mgr, 'joiner', 'pending') RETURNING id"
            ),
            {
                "emp": evt.employee_id, "first": evt.first_name, "last": evt.last_name,
                "email": evt.email, "dept": evt.department, "title": evt.job_title,
                "mgr": evt.manager_email,
            },
        ).fetchone()
        log_audit(conn, row.id, "joiner_event", f"new hire {evt.email}")

        # Re-fetch as a full row (raise_request expects identity.first_name/manager_email etc.)
        identity = conn.execute(text("SELECT * FROM identities WHERE id = :id"), {"id": row.id}).fetchone()

        # Default day-one access: base account in the IdP plus the sample
        # downstream app, which every employee gets regardless of role.
        # One approval covers both — see _provision() in approvals_router.py.
        request_id = raise_request(conn, identity, "provision", "onboarding-bundle", "employee/member")

    send_email(evt.email, "Welcome!", f"Welcome {evt.first_name}, your accounts are being set up.")
    return {
        "identity_id": row.id,
        "status": "pending",
        "approval_request_id": request_id,
        "next_step": "manager approval required via POST /approvals/{request_id}/decision",
    }


@router.post("/mover")
def mover(evt: MoverIn):
    with get_conn() as conn:
        row = conn.execute(
            text("SELECT * FROM identities WHERE employee_id = :emp"), {"emp": evt.employee_id}
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Identity not found")

        conn.execute(
            text(
                "UPDATE identities SET department = COALESCE(:dept, department), "
                "job_title = COALESCE(:title, job_title), manager_email = COALESCE(:mgr, manager_email), "
                "hr_event = 'mover', updated_at = now() WHERE id = :id"
            ),
            {"dept": evt.department, "title": evt.job_title, "mgr": evt.manager_email, "id": row.id},
        )
        log_audit(conn, row.id, "mover_event",
                   f"dept={evt.department}, title={evt.job_title}, mgr={evt.manager_email}")

    return {"identity_id": row.id, "status": "updated",
            "next_step": "review entitlements — raise role_change approval requests as needed"}


@router.post("/leaver")
def leaver(evt: LeaverIn):
    with get_conn() as conn:
        row = conn.execute(
            text("SELECT * FROM identities WHERE employee_id = :emp"), {"emp": evt.employee_id}
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Identity not found")

        conn.execute(
            text(
                "UPDATE identities SET status = 'disabled', hr_event = 'leaver', updated_at = now() "
                "WHERE id = :id"
            ),
            {"id": row.id},
        )
        conn.execute(
            text("UPDATE entitlements SET revoked_at = now() WHERE identity_id = :id AND revoked_at IS NULL"),
            {"id": row.id},
        )
        log_audit(conn, row.id, "leaver_event", "deactivation triggered")

    if row.keycloak_user_id:
        keycloak_client.set_user_enabled(row.keycloak_user_id, enabled=False)

    send_email(row.email, "Account deactivated", "Your access has been revoked as part of offboarding.")
    return {"identity_id": row.id, "status": "disabled"}
