"""
Minimal SCIM 2.0 surface (RFC 7644) — enough to practice provisioning
against a standards-shaped endpoint. Backed by the same `identities`
table as the rest of the IGA engine.
"""
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text
from .db import get_conn

router = APIRouter(prefix="/scim/v2", tags=["scim"])


def _to_scim_user(row) -> dict:
    return {
        "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
        "id": str(row.id),
        "userName": row.email,
        "name": {"givenName": row.first_name, "familyName": row.last_name},
        "emails": [{"value": row.email, "primary": True}],
        "active": row.status == "active",
        "meta": {"resourceType": "User"},
    }


@router.get("/Users")
def list_users():
    with get_conn() as conn:
        rows = conn.execute(text("SELECT * FROM identities")).fetchall()
    return {
        "schemas": ["urn:ietf:params:scim:api:messages:2.0:ListResponse"],
        "totalResults": len(rows),
        "Resources": [_to_scim_user(r) for r in rows],
    }


@router.get("/Users/{user_id}")
def get_user(user_id: int):
    with get_conn() as conn:
        row = conn.execute(
            text("SELECT * FROM identities WHERE id = :id"), {"id": user_id}
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    return _to_scim_user(row)


@router.post("/Users", status_code=201)
async def create_user(request: Request):
    body = await request.json()
    email = body.get("userName") or body.get("emails", [{}])[0].get("value")
    given = body.get("name", {}).get("givenName", "")
    family = body.get("name", {}).get("familyName", "")
    if not email:
        raise HTTPException(status_code=400, detail="userName/email is required")

    with get_conn() as conn:
        row = conn.execute(
            text(
                "INSERT INTO identities (employee_id, first_name, last_name, email, status, hr_event) "
                "VALUES (:emp, :first, :last, :email, 'active', 'joiner') RETURNING id"
            ),
            {"emp": email, "first": given, "last": family, "email": email},
        ).fetchone()
    with get_conn() as conn:
        new_row = conn.execute(
            text("SELECT * FROM identities WHERE id = :id"), {"id": row.id}
        ).fetchone()
    return _to_scim_user(new_row)


@router.patch("/Users/{user_id}")
async def patch_user(user_id: int, request: Request):
    body = await request.json()
    ops = body.get("Operations", [])
    with get_conn() as conn:
        for op in ops:
            if op.get("op", "").lower() == "replace" and "active" in op.get("value", {}):
                active = op["value"]["active"]
                status = "active" if active else "disabled"
                conn.execute(
                    text("UPDATE identities SET status = :status, updated_at = now() WHERE id = :id"),
                    {"status": status, "id": user_id},
                )
        row = conn.execute(text("SELECT * FROM identities WHERE id = :id"), {"id": user_id}).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    return _to_scim_user(row)


@router.delete("/Users/{user_id}", status_code=204)
def delete_user(user_id: int):
    with get_conn() as conn:
        conn.execute(
            text("UPDATE identities SET status = 'disabled', updated_at = now() WHERE id = :id"),
            {"id": user_id},
        )
    return
