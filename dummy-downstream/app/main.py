"""
Stand-in for a real SaaS target (Slack, Salesforce, etc). Keeps users
in memory so you can watch provisioning/deprovisioning calls land here
during JML practice, without needing a real third-party account.
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Dummy Downstream App")

# email -> record
_users: dict[str, dict] = {}


class UserIn(BaseModel):
    email: str
    first_name: str
    last_name: str
    role: str = "member"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/users")
def list_users():
    return list(_users.values())


@app.post("/users", status_code=201)
def create_user(user: UserIn):
    _users[user.email] = {**user.model_dump(), "active": True}
    return _users[user.email]


@app.patch("/users/{email}")
def update_user(email: str, role: str | None = None, active: bool | None = None):
    if email not in _users:
        raise HTTPException(status_code=404, detail="User not found")
    if role is not None:
        _users[email]["role"] = role
    if active is not None:
        _users[email]["active"] = active
    return _users[email]


@app.delete("/users/{email}", status_code=204)
def delete_user(email: str):
    _users.pop(email, None)
    return
