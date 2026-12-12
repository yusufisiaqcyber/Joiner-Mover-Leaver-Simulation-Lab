# JML Simulation Lab

A self-contained, containerized lab for practicing **Joiner–Mover–Leaver (JML)** identity lifecycle workflows, **approval-based provisioning**, and **SCIM 2.0** integration. An HR system (OrangeHRM) acts as the source of truth, a custom FastAPI-based IGA engine handles provisioning logic, entitlements, and approvals, and Keycloak plus a dummy downstream application act as provisioning targets.

The objective is to simulate how a real Identity Governance and Administration (IGA) platform reacts to HR events: creating identities, routing access requests to managers, provisioning accounts into target systems, and cleanly deprovisioning when someone leaves, with a full audit trail.

> **Lab scope:** Local development/lab environment using default credentials and unsecured HTTP. This is **not** a production-ready deployment. Review the [security notes](#11-security-considerations) before adapting any part of it for a real environment.

For the full hands-on walkthrough, see [implementation.md](implementation.md).

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Objectives](#2-objectives)
3. [Architecture](#3-architecture)
   - [3.1 Logical architecture](#31-logical-architecture)
   - [3.2 Joiner provisioning flow](#32-joiner-provisioning-flow)
   - [3.3 Component responsibilities](#33-component-responsibilities)
4. [Technology Stack](#4-technology-stack)
5. [Repository Structure](#5-repository-structure)
6. [Prerequisites](#6-prerequisites)
7. [Quick Start](#7-quick-start)
8. [Service Reference](#8-service-reference)
9. [API Reference](#9-api-reference)
10. [Validation](#10-validation)
11. [Security Considerations](#11-security-considerations)
12. [Troubleshooting Guide](#12-troubleshooting-guide)
13. [Limitations and Lab Notes](#13-limitations-and-lab-notes)

---

## 1. Project Overview

This lab simulates an end-to-end identity lifecycle for a fictional organization.

**OrangeHRM** holds employee records and is the authoritative source of HR events. The **IGA Engine** receives those events (joiner, mover, leaver), stores identities, entitlements, and approval requests in **PostgreSQL**, and provisions accounts into target systems. **Keycloak** serves as both the identity provider and a provisioning target, while a **Dummy Downstream App** stands in for a typical SaaS application. The IGA Engine also exposes a **SCIM 2.0** surface so provisioning connectors that speak SCIM can be practiced against it. **MailHog** captures every notification email so approval and welcome flows can be inspected without a real mail server.

Lifecycle summary:

| Event | What happens |
|---|---|
| **Joiner** | A `pending` identity is created, a welcome email is sent, and an approval request to provision the user into Keycloak and the dummy app is raised to the manager. On approval, accounts are created, entitlements recorded, and the new hire is notified. |
| **Mover** | The identity's department and job title are updated. Entitlement changes (revoke old, grant new) are raised manually so you practice designing the rules yourself. |
| **Leaver** | The identity is disabled, tracked entitlements are revoked, the Keycloak account is disabled, and a deactivation email is sent. |

---

## 2. Objectives

- Deploy a multi-service identity lab with a single `docker compose up` command.
- Configure OrangeHRM as the authoritative HR source and import test employees.
- Trigger joiner, mover, and leaver events against the IGA Engine API.
- Implement and observe a manager approval workflow delivered through email.
- Provision and deprovision accounts in Keycloak through its Admin API.
- Provision into a second, non-IdP target (the dummy downstream app).
- Practice SCIM 2.0 user operations against the IGA Engine.
- Inspect identities, entitlements, approval requests, and the audit trail directly in PostgreSQL.

---

## 3. Architecture

### 3.1 Logical architecture

```mermaid
flowchart LR
    HR["OrangeHRM<br/>HR source of truth<br/>:8081"]
    MGR["Manager<br/>(approver)"]

    subgraph IGA["IGA Engine (FastAPI) :8000"]
        EVENTS["/hr-events/*<br/>joiner / mover / leaver"]
        WF["Approval workflow<br/>& entitlements"]
        SCIM["/scim/v2/*<br/>SCIM 2.0 surface"]
    end

    PG[("PostgreSQL<br/>identity_db<br/>:5432")]
    KC["Keycloak<br/>jml-lab realm<br/>:8080"]
    APP["Dummy Downstream App<br/>:8001"]
    MAIL["MailHog<br/>:8025"]
    PGA["pgAdmin<br/>:5050"]

    HR -->|"HR events"| EVENTS
    EVENTS --> WF
    WF <--> PG
    SCIM <--> PG
    WF -->|"Admin API"| KC
    WF -->|"REST"| APP
    WF -->|"SMTP :1025"| MAIL
    MAIL -.->|"approval request"| MGR
    MGR -->|"approve"| WF
    PGA -.->|"inspect"| PG
```

### 3.2 Joiner provisioning flow

```mermaid
sequenceDiagram
    participant HR as OrangeHRM / API client
    participant IGA as IGA Engine
    participant DB as PostgreSQL
    participant Mail as MailHog
    actor Mgr as Manager
    participant KC as Keycloak
    participant App as Dummy App

    HR->>IGA: POST /hr-events/joiner
    IGA->>DB: Create identity (status: pending)
    IGA->>Mail: Welcome email to new hire
    IGA->>DB: Create approval request
    IGA->>Mail: Approval email to manager
    Mgr->>IGA: Approve request
    IGA->>KC: Create user (Admin API)
    IGA->>App: Create user
    IGA->>DB: Record entitlements + audit_log
    IGA->>Mail: "Access ready" email to new hire
```

### 3.3 Component responsibilities

| Component | Responsibility |
|---|---|
| **OrangeHRM** | Authoritative HR source; holds employees, jobs, and departments |
| **IGA Engine** | Receives HR events, manages identities, entitlements, and approvals, and drives provisioning |
| **SCIM Gateway** | The same IGA Engine exposed under `/scim/v2` for SCIM 2.0 clients |
| **Keycloak** | Identity provider and provisioning target; the `jml-lab` realm is created automatically on first provisioning |
| **Dummy Downstream App** | Stand-in SaaS target for non-IdP provisioning |
| **MailHog** | Captures welcome, approval, readiness, and deactivation emails |
| **PostgreSQL** | Identity repository and audit trail (`identity_db`) |
| **pgAdmin** | Web UI for querying the database |
| **Docker Compose** | Defines and runs all services together |

---

## 4. Technology Stack

| Technology | Role in the lab |
|---|---|
| OrangeHRM | Open-source HRIS acting as the source of truth |
| FastAPI (Python) | IGA Engine and dummy downstream application, with auto-generated OpenAPI docs |
| SCIM 2.0 | Standard user provisioning protocol exposed by the IGA Engine |
| Keycloak | Identity provider and provisioning target (Admin API) |
| PostgreSQL | Identity repository and audit log |
| pgAdmin | Database management UI |
| MailHog | SMTP capture server and web inbox |
| Docker & Docker Compose v2 | Containerized deployment of the entire stack |
| curl | Manual event simulation and API testing |

---

## 5. Repository Structure

```text
jml-lab/
├── docker-compose.yml     # Defines all services, ports, and networks
├── README.md              # Project overview and reference (this file)
├── implementation.md      # Step-by-step implementation guide
└── ...                    # Service build contexts referenced by docker-compose.yml
```

---

## 6. Prerequisites

- Docker and Docker Compose v2 installed.
- Approximately **4 GB of free RAM** for the containers.
- The following host ports free: `8080`, `8081`, `8000`, `8001`, `8025`, `1025`, `5050`, `5432`.
- A terminal with `curl` available.
- A browser for the OrangeHRM, Keycloak, MailHog, pgAdmin, and Swagger UIs.

---

## 7. Quick Start

```bash
cd jml-lab
docker compose up -d --build
```

Verify the stack is healthy:

```bash
docker compose ps
curl http://localhost:8000/health
curl http://localhost:8001/health
```

Trigger a joiner event:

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

Then open MailHog at <http://localhost:8025> to see the welcome and approval emails. The complete procedure, including OrangeHRM and Keycloak setup, approval, mover, leaver, and SCIM exercises, is in [implementation.md](implementation.md).

---

## 8. Service Reference

| Service | Role | URL / Address |
|---|---|---|
| OrangeHRM | Source of truth (HR events) | <http://localhost:8081> |
| IGA Engine | Provisioning logic, entitlements, approvals | <http://localhost:8000/docs> |
| SCIM Gateway | Same IGA Engine, `/scim/v2` routes | <http://localhost:8000/scim/v2/Users> |
| Keycloak | IdP and second provisioning target | <http://localhost:8080> |
| Dummy Downstream App | Stand-in SaaS target | <http://localhost:8001/docs> |
| MailHog (web UI) | Captured notification emails | <http://localhost:8025> |
| MailHog (SMTP) | Outbound mail relay for the lab | `localhost:1025` |
| pgAdmin | Database management | <http://localhost:5050> |
| PostgreSQL | Identity repository and audit trail | `localhost:5432` |

Lab default credentials for pgAdmin and PostgreSQL are listed in [implementation.md](implementation.md#step-12-inspect-the-database-and-audit-trail).

---

## 9. API Reference

### HR event endpoints

| Method | Endpoint | Purpose | Key fields |
|---|---|---|---|
| `POST` | `/hr-events/joiner` | Create a new identity and start the approval workflow | `employee_id`, `first_name`, `last_name`, `email`, `department`, `job_title`, `manager_email` |
| `POST` | `/hr-events/mover` | Record a department or job title change | `employee_id`, `department`, `job_title` |
| `POST` | `/hr-events/leaver` | Disable the identity and revoke access | `employee_id` |

### SCIM 2.0 endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/scim/v2/Users` | List users |
| `POST` | `/scim/v2/Users` | Create a user (`userName`, `name.givenName`, `name.familyName`) |

### Health endpoints

| Service | Endpoint |
|---|---|
| IGA Engine | `GET http://localhost:8000/health` |
| Dummy Downstream App | `GET http://localhost:8001/health` |

Interactive API documentation for the IGA Engine is available at <http://localhost:8000/docs> and for the dummy app at <http://localhost:8001/docs>. Approval endpoints are listed there.

---

## 10. Validation

| Test | Procedure | Expected result |
|---|---|---|
| Stack health | Run `docker compose ps` and both `/health` calls | All containers running; both health endpoints respond |
| Joiner event | `POST /hr-events/joiner` | A `pending` identity exists in `identities`; welcome email appears in MailHog |
| Approval request | Check MailHog and `approval_requests` | Manager receives an approval email; request is stored |
| Keycloak provisioning | Approve the request, then refresh **Users** in the `jml-lab` realm | The new user exists in Keycloak |
| Downstream provisioning | Approve the dummy-app target | The user is created in the dummy downstream app |
| Entitlements and audit | Query `entitlements` and `audit_log` in pgAdmin | Grants and actions are recorded |
| SCIM | `GET` and `POST` on `/scim/v2/Users` | Users are listed and created |
| Mover event | `POST /hr-events/mover` | Department and job title are updated |
| Leaver event | `POST /hr-events/leaver` | Identity disabled, entitlements revoked, Keycloak account disabled, deactivation email sent |

---

## 11. Security Considerations

- **Default credentials:** The lab uses default and trivial credentials (for example for pgAdmin and PostgreSQL). Never reuse them outside the lab.
- **Unencrypted transport:** All services are exposed over plain HTTP on localhost. Do not expose these ports to untrusted networks.
- **Keycloak dev mode:** Keycloak runs in development mode, which relaxes hostname and TLS requirements and is not suitable for production.
- **Bootstrap admin:** Create a dedicated Keycloak admin and map the needed roles, rather than continuing to use the bootstrap admin account.
- **Secrets in configuration:** Keep real secrets out of `docker-compose.yml` and out of version control if you adapt the lab.
- **Unauthenticated APIs:** The HR event and SCIM endpoints are open in this lab. A real deployment must authenticate and authorize every caller.

---

## 12. Troubleshooting Guide

| Symptom | Cause / Check | Solution |
|---|---|---|
| Containers slow or stuck on first boot | OrangeHRM is initializing its database and Keycloak is starting | Wait a few minutes; watch `docker compose logs -f orangehrm keycloak iga-engine` |
| `docker compose up` fails on a port | Another process is using a required port | Free the port (`8080`, `8081`, `8000`, `8001`, `8025`, `1025`, `5050`, `5432`) or stop the conflicting service |
| Health check does not respond | The service has not finished starting or crashed | Run `docker compose ps` and inspect the logs of the failing service |
| OrangeHRM CSV import rejected | The import format is strict | Follow the OrangeHRM sample import template exactly, including column order and headers |
| `jml-lab` realm missing in Keycloak | The realm is created on first provisioning | Complete the approval step first, then refresh the realm list |
| No emails in MailHog | The event was not triggered, or the IGA Engine cannot reach SMTP on `1025` | Re-run the joiner event and check the IGA Engine logs |
| pgAdmin cannot connect | Wrong host | Use host `postgres` (the container service name), not `localhost` |
| Need a clean slate | Stale data from earlier runs | Run `docker compose down -v` and start again |

---

## 13. Limitations and Lab Notes

- **Manual mover logic:** Entitlement changes for movers are deliberately left manual so rules designing can be practiced.
- **Hardcoded roles and groups:** Each request specifies `role_or_group` explicitly; there is no rule engine mapping departments to groups.
- **Direct event calls:** In production, a synchronization job would poll the HR system. In this lab you call the event endpoints directly.
- **Single environment:** All services run on a single Docker host with a shared network.

---

## Author

**Yusuf Isiaq**

- GitHub: [github.com/yusufisiaqcyber](https://github.com/yusufisiaqcyber)
- LinkedIn: [linkedin.com/in/cybernuggetz](https://linkedin.com/in/cybernuggetz)

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
# Joiner-Mover-Leaver-Simulation-Lab
