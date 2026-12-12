# JML Simulation Lab: Implementation Guide

A step-by-step walkthrough for building and exercising the JML Simulation Lab: starting the stack, configuring OrangeHRM and Keycloak, simulating joiner, mover, and leaver events, running the approval workflow, practicing SCIM, and inspecting the audit trail.

For the project overview, architecture, and reference tables, see [README.md](README.md).

> **Lab scope:** Local lab environment with default credentials over plain HTTP. Not for production use.

---

## Table of Contents

- [Before You Begin](#before-you-begin)
- [Step 1: Verify prerequisites](#step-1-verify-prerequisites)
- [Step 2: Start the stack](#step-2-start-the-stack)
- [Step 3: Verify service health](#step-3-verify-service-health)
- [Step 4: Configure OrangeHRM (source of truth)](#step-4-configure-orangehrm-source-of-truth)
- [Step 5: Configure Keycloak](#step-5-configure-keycloak)
- [Step 6: Simulate a joiner event](#step-6-simulate-a-joiner-event)
- [Step 7: Request and approve access](#step-7-request-and-approve-access)
- [Step 8: Verify provisioning](#step-8-verify-provisioning)
- [Step 9: Practice SCIM directly](#step-9-practice-scim-directly)
- [Step 10: Simulate a mover event](#step-10-simulate-a-mover-event)
- [Step 11: Simulate a leaver event](#step-11-simulate-a-leaver-event)
- [Step 12: Inspect the database and audit trail](#step-12-inspect-the-database-and-audit-trail)
- [Step 13: Reset the lab](#step-13-reset-the-lab)
- [Completion Checklist](#completion-checklist)
- [Extension Exercises](#extension-exercises)

---

## Before You Begin

Services and ports used throughout this guide:

| Service | URL / Address |
|---|---|
| OrangeHRM | <http://localhost:8081> |
| IGA Engine (Swagger UI) | <http://localhost:8000/docs> |
| SCIM endpoint | <http://localhost:8000/scim/v2/Users> |
| Keycloak | <http://localhost:8080> |
| Dummy Downstream App (Swagger UI) | <http://localhost:8001/docs> |
| MailHog | <http://localhost:8025> |
| pgAdmin | <http://localhost:5050> |
| PostgreSQL | `localhost:5432` |

---

## Step 1: Verify prerequisites

Confirm you have:

- Docker and Docker Compose v2
- About 4 GB of free RAM for the containers
- These host ports free: `8080`, `8081`, `8000`, `8001`, `8025`, `1025`, `5050`, `5432`

Check your tooling:

```bash
docker --version
docker compose version
```

Check that nothing is already listening on the required ports:

```bash
sudo ss -tulpn | grep -E ':(8080|8081|8000|8001|8025|1025|5050|5432)\b'
```

No output means the ports are free.

---

## Step 2: Start the stack

From the lab directory, build and start every service:

```bash
cd jml-lab
docker compose up -d --build
```

The first boot takes a few minutes. OrangeHRM initializes its database and Keycloak starts in development mode. If anything looks stuck, follow the logs:

```bash
docker compose logs -f orangehrm keycloak iga-engine
```

Press `Ctrl+C` to stop following the logs. The containers keep running.

---

## Step 3: Verify service health

Check that all containers are running:

```bash
docker compose ps
```

Check the two application health endpoints:

```bash
curl http://localhost:8000/health
curl http://localhost:8001/health
```

Both should return a successful response. Do not continue until they do.

---

## Step 4: Configure OrangeHRM (source of truth)

1. Open <http://localhost:8081> and follow the setup prompt to create your **admin account**.
2. Sign in, then create the job titles you will use: **Admin → Job → Job Titles → Add**.
3. Create a few test employees with **PIM → Add Employee**.
4. *(Optional, for bulk loading)* Import employees from a CSV:
   1. Go to the **Configuration** section and open the **Data Import** option.
   2. Upload the CSV file containing the test users you prepared.

> **Note:** OrangeHRM is very strict about the import format. Use the sample template it provides, and keep column order and headers exactly as shown.

---

## Step 5: Configure Keycloak

1. Open <http://localhost:8080> and choose the **Administration Console**.
2. Sign in with the bootstrap admin credentials defined in your configuration file (`docker-compose.yml`).
3. Create your own admin user and map it to the roles it needs, so you are not relying on the bootstrap account.
4. Do **not** create the `jml-lab` realm by hand. The IGA Engine creates it automatically the first time it provisions a user.

You will come back to Keycloak in [Step 8](#step-8-verify-provisioning) to confirm the provisioned account.

---

## Step 6: Simulate a joiner event

In a real environment, a synchronization job polls the HR system and calls the IGA Engine. For practice, call the joiner endpoint directly:

```bash
curl -X POST http://localhost:8000/hr-events/joiner \
  -H "Content-Type: application/json" \
  -d '{
    "employee_id": "E1001",
    "first_name": "Amara",
    "last_name": "Bello",
    "email": "amara.bello@jmllab.local",
    "department": "Engineering",
    "job_title": "Backend Developer",
    "manager_email": "manager@jmllab.local"
  }'
```

Alternatively, use the Swagger UI:

1. Open <http://localhost:8000/docs>.
2. Expand **`POST /hr-events/joiner`** and click **Try it out**.
3. Paste the JSON body above and click **Execute**.

**Expected result:**

- A `pending` identity is created in PostgreSQL.
- A welcome email is sent. Open MailHog at <http://localhost:8025> to see it.
- An approval request to provision the new joiner into Keycloak and the dummy app is raised automatically.

---

## Step 7: Request and approve access

The joiner event raises an access request automatically. The workflow then proceeds as follows:

1. **The manager receives an email** in MailHog (<http://localhost:8025>) containing the approval request.
2. **Play the manager's part and approve the request.** Find the approval endpoints in the IGA Engine Swagger UI at <http://localhost:8000/docs>, then execute the approval for the pending request. Use the request ID shown in the approval email or returned by the API.
3. **Provisioning runs automatically on approval.** The IGA Engine calls the Keycloak Admin API to create the user, records the entitlement, writes to `audit_log`, and emails the new hire that access is ready.
4. **Repeat the approval for the second target.** Run the approval with `"target_system": "dummy-downstream"` to provision the non-IdP target.

> **Tip:** Because the approval payload is defined by the IGA Engine, the Swagger UI is the most reliable reference for the exact request body and endpoint path.

---

## Step 8: Verify provisioning

Confirm the account exists in each target.

**Keycloak**

1. Open <http://localhost:8080> and sign in to the Administration Console.
2. Switch to the **`jml-lab`** realm (created automatically on first provisioning).
3. Open **Users** and refresh. The account created by the IGA Engine should be listed.

**Dummy downstream app**

1. Open <http://localhost:8001/docs>.
2. Use the available read or list endpoint to confirm the user was created.

**Notification emails**

- Open <http://localhost:8025> and confirm the "access ready" email was sent to the new hire.

---

## Step 9: Practice SCIM directly

The IGA Engine also exposes a SCIM 2.0 surface, useful for practicing provisioning connectors that speak SCIM instead of a custom API.

List users:

```bash
curl http://localhost:8000/scim/v2/Users
```

Create a user:

```bash
curl -X POST http://localhost:8000/scim/v2/Users \
  -H "Content-Type: application/json" \
  -d '{"userName": "test.scim@jmllab.local", "name": {"givenName": "Test", "familyName": "Scim"}}'
```

List users again to confirm the new account appears.

---

## Step 10: Simulate a mover event

Send a department and job title change for an existing employee:

```bash
curl -X POST http://localhost:8000/hr-events/mover \
  -H "Content-Type: application/json" \
  -d '{"employee_id": "E1001", "department": "Platform", "job_title": "Senior Backend Developer"}'
```

Then decide what entitlements should change and raise new approval requests accordingly, for example revoking the old role and granting the new one. This part is deliberately manual so you practice designing the entitlement rules yourself.

---

## Step 11: Simulate a leaver event

Send a termination for the employee:

```bash
curl -X POST http://localhost:8000/hr-events/leaver \
  -H "Content-Type: application/json" \
  -d '{"employee_id": "E1001"}'
```

**Expected result:**

- The identity is disabled.
- Tracked entitlements are revoked.
- The Keycloak account is disabled.
- A deactivation email is sent (check MailHog).

Verify by refreshing **Users** in the `jml-lab` realm in Keycloak and confirming the account is disabled.

---

## Step 12: Inspect the database and audit trail

### Connect pgAdmin to PostgreSQL

1. Open <http://localhost:5050> and sign in with the lab defaults:
   - Email: `admin@jmllab.local`
   - Password: `admin`
2. Right-click **Servers → Register → Server**.
3. On the **Connection** tab, enter:

   | Field | Value |
   |---|---|
   | Host name/address | `postgres` |
   | Port | `5432` |
   | Maintenance database | `identity_db` |
   | Username | `postgres` |
   | Password | `postgres` |

> Use `postgres` as the host, not `localhost`. pgAdmin runs inside the Docker network and reaches the database by its service name.

### Query the tables

Open the **Query Tool** on `identity_db` and run:

```sql
SELECT * FROM identities;
SELECT * FROM entitlements;
SELECT * FROM approval_requests;
SELECT * FROM audit_log;
```

Review how each joiner, approval, mover, and leaver action is reflected across these tables.

### Other inspection points

| What | Where |
|---|---|
| IGA Engine API docs | <http://localhost:8000/docs> |
| Dummy app API docs | <http://localhost:8001/docs> |
| Captured emails | <http://localhost:8025> |

---

## Step 13: Reset the lab

To wipe all data and start fresh:

```bash
docker compose down -v
```

Then return to [Step 2](#step-2-start-the-stack) to rebuild the lab.

---

## Completion Checklist

- [ ] `docker compose ps` shows all services running
- [ ] Both `/health` endpoints respond
- [ ] OrangeHRM admin account created and test employees added
- [ ] Keycloak admin user created with the needed roles
- [ ] Joiner event created a `pending` identity and a welcome email
- [ ] Manager approval email visible in MailHog
- [ ] Approval provisioned the user into Keycloak (`jml-lab` realm)
- [ ] Approval provisioned the user into the dummy downstream app
- [ ] SCIM `GET` and `POST` on `/scim/v2/Users` work
- [ ] Mover event updated the identity
- [ ] Leaver event disabled the identity and Keycloak account
- [ ] `identities`, `entitlements`, `approval_requests`, and `audit_log` reviewed in pgAdmin

---

