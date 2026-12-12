import os
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from .db import get_conn, log_audit
from . import keycloak_client
from .notifications import send_email

router = APIRouter(prefix="/approvals", tags=["approvals"])

DUMMY_APP_URL = os.environ.get("DUMMY_APP_URL", "http://dummy-downstream:8001")


class ApprovalRequestIn(BaseModel):
    identity_id: int
    requested_action: str   # provision | deprovision | role_change
    target_system: str      # keycloak | dummy-downstream
    role_or_group: str | None = None


class ApprovalDecisionIn(BaseModel):
    approver_email: str
    decision: str  # approved | rejected


def raise_request(conn, identity, requested_action: str, target_system: str, role_or_group: str | None):
    """
    Shared insert-and-notify logic. Used both by the manual /approvals
    endpoint and by automatic raises (e.g. right after a joiner event).
    Takes an already-open connection so callers can batch multiple
    raises (e.g. keycloak + dummy-downstream) under one commit.
    """
    result = conn.execute(
        text(
            "INSERT INTO approval_requests (identity_id, requested_action, target_system, role_or_group) "
            "VALUES (:iid, :action, :target, :role) RETURNING id"
        ),
        {
            "iid": identity.id,
            "action": requested_action,
            "target": target_system,
            "role": role_or_group,
        },
    )
    request_id = result.fetchone().id
    log_audit(conn, identity.id, "approval_requested", f"{requested_action} on {target_system}")

    if identity.manager_email:
        send_email(
            identity.manager_email,
            "Access request pending your approval",
            f"{identity.first_name} {identity.last_name} requests {requested_action} "
            f"on {target_system} ({role_or_group}). Approve via the IGA engine API, "
            f"request id {request_id}.",
        )
    return request_id


@router.post("", status_code=201)
def create_request(req: ApprovalRequestIn):
    with get_conn() as conn:
        identity = conn.execute(
            text("SELECT * FROM identities WHERE id = :id"), {"id": req.identity_id}
        ).fetchone()
        if not identity:
            raise HTTPException(status_code=404, detail="Identity not found")

        request_id = raise_request(conn, identity, req.requested_action, req.target_system, req.role_or_group)
    return {"request_id": request_id, "status": "pending"}


@router.get("")
def list_requests(status: str | None = None):
    query = "SELECT * FROM approval_requests"
    params = {}
    if status:
        query += " WHERE status = :status"
        params["status"] = status
    with get_conn() as conn:
        rows = conn.execute(text(query), params).fetchall()
    return [dict(r._mapping) for r in rows]


@router.post("/{request_id}/decision")
def decide(request_id: int, decision: ApprovalDecisionIn):
    if decision.decision not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="decision must be 'approved' or 'rejected'")

    with get_conn() as conn:
        req_row = conn.execute(
            text("SELECT * FROM approval_requests WHERE id = :id"), {"id": request_id}
        ).fetchone()
        if not req_row:
            raise HTTPException(status_code=404, detail="Request not found")

        conn.execute(
            text(
                "UPDATE approval_requests SET status = :status, approver_email = :approver, "
                "decided_at = now() WHERE id = :id"
            ),
            {"status": decision.decision, "approver": decision.approver_email, "id": request_id},
        )
        identity = conn.execute(
            text("SELECT * FROM identities WHERE id = :id"), {"id": req_row.identity_id}
        ).fetchone()
        log_audit(conn, req_row.identity_id, f"approval_{decision.decision}",
                   f"by {decision.approver_email}", actor=decision.approver_email)

    if decision.decision == "approved":
        _provision(req_row, identity)

    return {"request_id": request_id, "status": decision.decision}


def _provision(req_row, identity):
    """Fan out the approved request to the target system(s)."""
    if req_row.target_system == "onboarding-bundle":
        # Baseline day-one access: everyone gets an IdP account and the
        # sample downstream app, regardless of role — one approval covers both.
        _provision_keycloak(identity, role="employee")
        _provision_dummy_downstream(identity, role="member")
    elif req_row.target_system == "keycloak":
        _provision_keycloak(identity, role=req_row.role_or_group or "default")
    elif req_row.target_system == "dummy-downstream":
        _provision_dummy_downstream(identity, role=req_row.role_or_group or "member")

    send_email(
        identity.email,
        "Access granted",
        f"Your access ({req_row.target_system}) has been provisioned.",
    )


def _provision_keycloak(identity, role: str):
    kc_id = keycloak_client.create_user(identity.email, identity.first_name, identity.last_name)
    with get_conn() as conn:
        conn.execute(
            text("UPDATE identities SET keycloak_user_id = :kcid, status = 'active' WHERE id = :id"),
            {"kcid": kc_id, "id": identity.id},
        )
        conn.execute(
            text(
                "INSERT INTO entitlements (identity_id, target_system, role_or_group, granted_at) "
                "VALUES (:iid, 'keycloak', :role, now())"
            ),
            {"iid": identity.id, "role": role},
        )
        log_audit(conn, identity.id, "provisioned", f"keycloak user {kc_id}")


def _provision_dummy_downstream(identity, role: str):
    httpx.post(
        f"{DUMMY_APP_URL}/users",
        json={
            "email": identity.email,
            "first_name": identity.first_name,
            "last_name": identity.last_name,
            "role": role,
        },
        timeout=10,
    )
    with get_conn() as conn:
        conn.execute(
            text(
                "INSERT INTO entitlements (identity_id, target_system, role_or_group, granted_at) "
                "VALUES (:iid, 'dummy-downstream', :role, now())"
            ),
            {"iid": identity.id, "role": role},
        )
        log_audit(conn, identity.id, "provisioned", f"dummy-downstream role {role}")
