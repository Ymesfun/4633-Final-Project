# Campus Challenge Leaderboard - COMP 4633 Final Project

### **Group Members**

Yacob Mesfun, Ranvir Gill, Manjot Kambo, Sahib Singh, Lyronn Pamplona

## **Project Overview**

The Campus Challenge Leaderboard lets organizers create a competition and display participants’ scores as they change. Organizers can set up a challenge, define how scores are submitted, and monitor entries. Participants can submit scores and see the current rankings, including ties and recent changes. The system should keep a record of score updates so organizers can review and correct mistakes.

## Users 
  - Organizers: Organizers can create challenges, manage the scoring system and supervise entries.  
  - Participants: Participants are able to send in scores and view the current status of rankings which include ties and recent score changes.

## Prioritized Feature List
  - Create and manage challenges
  - Participant registration and challenge membership
  - Score submission with validation
  - Real time updates to rankings without page reloading
  - Rankings showing how ties, invalid scores, corrections
  - Auditable history of score submissions and corrections
  - Handling of simultaneous updates and temporary connection failures

### System Design Overview

```mermaid
flowchart LR
    subgraph Client["Browser (HTML / CSS / JS)"]
        UI["index.html & leaderboard.html"]
        Poller["leaderboard.js (5s Auto-Poll)"]
    end

    subgraph Docker["Docker Compose Network"]
        subgraph Web["Flask Container (Port 5000)"]
            Auth["/api/v1/auth"]
            Challenges["/api/v1/challenges"]
            Scores["/api/v1/scores"]
        end

        subgraph DB["MySQL 8.0 Container (Internal Port 3306)"]
            Tables[("users, challenges,\nchallenge_members,\nscores, score_audit_log")]
            Vol[("mysql_data Volume")]
        end
    end

    UI -- "REST JSON + Session Cookie" --> Auth
    UI -- "REST JSON + Session Cookie" --> Challenges
    UI -- "REST JSON + Session Cookie" --> Scores
    Poller -- "GET /leaderboard/<id>" --> Scores
    Auth & Challenges & Scores -- "Parameterized SQL" --> Tables
    Tables --- Vol
```
## Setup and Initialization Guide

### Prerequisites
- Docker & Docker Compose
---
### Precursor Setup:
run the following to grab docker.
```
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

```
you can clone the repository with

```
git clone <YOUR_GITHUB_REPO_URL>
cd 4633-Final-Project
```

### 1. Environment Configuration
Modify `.env.example` into your `.env` file in the project root (do not commit this file to Git), e.g.:

```env
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=campus_leaderboard
SECRET_KEY=replace-with-a-long-random-secret-key
FLASK_DEBUG=false
```
Building with docker:
`docker compose up --build -d`
`docker compose ps`

Test it's running by going to:
`http://localhost:5000/`
`http://localhost:5000/leaderboard`

Debugging data can be found by using:
```
# Follow Flask logs
docker compose logs -f web

# Wipe database volume and re-seed from scratch
docker compose down -v && docker compose up --build -d
```

### Testing and Configuration Details

Tests can be ran with:
```
python -m unittest discover -s tests -p "test_*.py" -v
node --test tests/test_ranking.cjs
```


Data Storage:

DB.py and schema.sql

Choice: Mysql, We are a read heavy, write light application. A relational database like mysql is best at handling that.

Alternatives Considered: Document or wide-column NoSQL stores such as MongoDB, Apache Cassandra, or ScyllaDB.   

Trade-offs: NoSQL databases optimize for massive horizontal write throughput (hundreds of thousands of concurrent writes), whereas our workload is read-heavy and relies on strict relational integrity across users, memberships, scores, and audit logs. MySQL enforces foreign keys, uniqueness constraints, and atomic transactions out of the box. 

### System Design Decisions

**Architecture:**
* **Choice:** Monolithic Flask application (serving both HTML templates and `/api/v1` REST endpoints) containerized with Docker Compose (`web` and `db` services).
* **Alternatives Considered:** Microservices architecture splitting authentication, challenges, and scoring into separate services.
* **Trade-offs:** Microservices add inter-service network latency, distributed transaction complexity, and deployment overhead that are unnecessary at campus scale. A monolithic Flask app keeps ACID transactions simple and cohesive, while Docker Compose provides single-command initialization, private network isolation for MySQL, and automatic crash recovery (`restart: unless-stopped`).

**Data Consistency:**
* **Choice:** Dynamic on-the-fly ranking in the API, atomic transactions for score writes and audit logs, pessimistic row locking (`SELECT ... FOR UPDATE`) on score corrections, and client-side request versioning.
* **Alternatives Considered:** Storing a `rank` column directly in the `scores` table and updating rows on every new score.
* **Trade-offs:** Persisting ranks in SQL causes heavy write amplification because every new entry forces updates across all lower-ranked rows. Computing ranks dynamically in Python after an indexed `ORDER BY` query eliminates cascading writes and prevents stale rankings. Ties are deterministically broken by millisecond-precision `submitted_at` timestamps (`DATETIME(3)`) and then alphabetically by `name`. Simultaneous duplicate submissions are blocked by a `UNIQUE (challenge_id, user_id)` constraint, score corrections lock the target row with `FOR UPDATE` so concurrent organizer edits cannot overwrite each other, and `leaderboard.js` uses a `requestVersion` counter to discard out-of-order responses during network delays.

**Scalability:**

* **Choice:** Lightweight single-row inserts on score submission, composite indexing on leaderboard reads, and visibility-aware client polling (pausing background fetches when document.hidden is true).   

* **Bottlenecks & Future Response:** As concurrent users grow, 5-second polling on GET /api/v1/scores/leaderboard/<id> becomes the primary read bottleneck on MySQL, while deadline bursts create write contention. To scale further without changing the core data model, we could place a short-TTL Redis cache in front of the leaderboard endpoint (trading 1–2 seconds of eventual consistency for lower DB load), replace HTTP polling with Server-Sent Events (SSE) or WebSockets to eliminate redundant empty polls, and add MySQL read replicas.

**Security and Privacy:**

* **Choice:** Server-signed HttpOnly session cookies (SameSite=Lax, 4-hour lifetime), salted password hashing via werkzeug.security, role-based access control (RBAC), parameterized SQL queries, and Docker network isolation.   

* **Alternatives Considered:** Stateless JWTs stored in browser localStorage or third-party OAuth/SSO providers.   

* **Trade-offs:** HttpOnly session cookies prevent client-side scripts (and potential XSS payloads) from reading session identifiers while avoiding third-party auth dependencies. Passwords are never stored or returned in plaintext, organizer mutations verify both role == 'organizer' and challenge.organizer_id == user.user_id, all SQL queries use %s parameter binding to prevent SQL injection, sensitive keys reside in an untracked .env file, and MySQL is unreachable outside Docker's internal network.   
