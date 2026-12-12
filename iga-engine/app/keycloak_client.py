import os
import httpx

KEYCLOAK_BASE_URL = os.environ.get("KEYCLOAK_BASE_URL", "http://keycloak:8080")
ADMIN_USER = os.environ.get("KEYCLOAK_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("KEYCLOAK_ADMIN_PASSWORD", "admin")
REALM = os.environ.get("KEYCLOAK_REALM", "jml-lab")


def _get_admin_token() -> str:
    resp = httpx.post(
        f"{KEYCLOAK_BASE_URL}/realms/master/protocol/openid-connect/token",
        data={
            "client_id": "admin-cli",
            "username": ADMIN_USER,
            "password": ADMIN_PASSWORD,
            "grant_type": "password",
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def _headers():
    return {"Authorization": f"Bearer {_get_admin_token()}"}


def ensure_realm_exists():
    """Create the practice realm if it doesn't already exist (idempotent)."""
    r = httpx.get(f"{KEYCLOAK_BASE_URL}/admin/realms/{REALM}", headers=_headers(), timeout=10)
    if r.status_code == 404:
        httpx.post(
            f"{KEYCLOAK_BASE_URL}/admin/realms",
            headers=_headers(),
            json={"realm": REALM, "enabled": True},
            timeout=10,
        )


def create_user(email: str, first_name: str, last_name: str, enabled: bool = True) -> str:
    ensure_realm_exists()
    payload = {
        "username": email,
        "email": email,
        "firstName": first_name,
        "lastName": last_name,
        "enabled": enabled,
        "emailVerified": True,
    }
    r = httpx.post(
        f"{KEYCLOAK_BASE_URL}/admin/realms/{REALM}/users",
        headers=_headers(),
        json=payload,
        timeout=10,
    )
    if r.status_code == 409:
        # already exists — look it up
        existing = httpx.get(
            f"{KEYCLOAK_BASE_URL}/admin/realms/{REALM}/users",
            headers=_headers(),
            params={"username": email},
            timeout=10,
        ).json()
        return existing[0]["id"] if existing else ""
    r.raise_for_status()
    location = r.headers.get("Location", "")
    return location.rsplit("/", 1)[-1]


def set_user_enabled(keycloak_user_id: str, enabled: bool):
    httpx.put(
        f"{KEYCLOAK_BASE_URL}/admin/realms/{REALM}/users/{keycloak_user_id}",
        headers=_headers(),
        json={"enabled": enabled},
        timeout=10,
    )
