# OR-Tools Resource Optimization — Readiness Audit

## 1. Current Implementation Status
- **OR-Tools optimizer:** **NOT IMPLEMENTED** — `ortools` is not referenced in `ML/requirements.txt`, `ML/app.py`, or `backend/pom.xml`.
- **Existing endpoint:** `ML/app.py` lines 904–1112 (`POST /predict/resource-optimization`) implements a **rule-based heuristic** that sums project `criticalInfrastructure`, `resourceRequirement`, and `trafficDensity` against synthetic pool capacities (`max(25, len(projects)*4)`, etc.) and returns hardcoded-formula savings cards (`status: "OPTIMIZED"`, `dataDriven: False` when no projects passed).

## 2. Input Data & Constraint Readiness Matrix

| Required OR-Tools Input | Present in Repository? | Exact Location / Gap |
| --- | --- | --- |
| **Complaint urgency inputs** | **NO (schema gap)** | `Complaint.java` (`complaints` table) has `category`, `status`, `progress`, `zone`, `description` — **no `urgency`/`priority` column**. Only `Project` has a linked `Prediction.priorityPrediction`. |
| **Worker / crew / resource table** | **NO (schema gap)** | No `workers`, `teams`, `crews`, or `equipment` JPA entity exists; `User.java` only stores `role` (`ADMIN`, `DEPARTMENT_OFFICER`, `CITIZEN`) and `department`. |
| **Capacity constraints** | **NO** | Only synthetic formulas inside `ML/app.py` (`eng_total = max(25, len(projects)*4)`). |
| **Geographic coordinates (`lat`, `lng`)** | **PARTIAL** | Nullable `latitude` and `longitude` columns exist in both `Complaint.java` and `Project.java`, and `/gis/hotspots` (`ML/app.py`) uses DBSCAN with Haversine distance when coordinates are populated. |
| **Travel-cost / distance matrix** | **NO** | No road-network travel time, routing API, or depot-to-incident distance matrix exists. Straight-line Haversine distance can be computed only when coordinates are non-null. |
| **Allocation objectives** | **NO** | No formal MILP/CP-SAT objective function (e.g., minimize weighted urgency response time + travel cost subject to crew capacity and skill matching) is implemented. |

## 3. Readiness Verdict & Minimum Prerequisite Work
- **Status:** **NOT READY** for real-world OR-Tools complaint-dispatch optimization without explicit schema/data definitions.
- **Prerequisites before implementing OR-Tools (do NOT fabricate as real city telemetry):**
  1. Define a **clearly labeled synthetic-depot/crew benchmark config** (documented as simulated operational constraints) OR add a real `crew_resources` table (`crew_id`, `department`, `zone`, `base_lat`, `base_lng`, `daily_capacity`).
  2. Supply real urgency scores (either from `Prediction.priorityPrediction` for projects or a CivicDex-trained urgency field / officer-assigned urgency for complaints).
  3. Compute explicit Haversine travel-cost matrices between crew bases and geolocated incidents.
  4. Compare OR-Tools CP-SAT / routing solver against the existing FIFO/heuristic baseline on the same reproducible benchmark instances.
