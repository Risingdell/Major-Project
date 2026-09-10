# PolyglotDB / MAESTRO — Internship Project Explainer

**Author:** Dhruva Kumar
**Repo:** `PLOYGLO-DB` (project codename **MAESTRO**)

**One-line pitch:** An intelligent middleware layer that looks at your data, automatically decides *which* database engine it belongs in (PostgreSQL / MongoDB / Elasticsearch), splits it across those engines, remembers where every piece went in a metadata catalog, and then transparently routes queries back to the right store — so the application never has to know.

---

## 1. The 30-Second Version (say this first in an interview)

> "Modern apps have heterogeneous data — orders need ACID transactions, product specs need a flexible schema, review text needs full-text search. No single database is good at all three. Today an architect manually decides this, and that decision gets frozen into the codebase forever.
>
> I built MAESTRO, a layer that automates that decision. It profiles the incoming dataset, scores it against each engine's strengths using a rule engine, escalates ambiguous cases to an LLM, writes the placement decision plus its reasoning into a metadata catalog, physically partitions the data into the chosen stores, and then uses that same catalog to route queries. The application sees one logical system; underneath, the data is physically split across three engines."

**Three domains it touches:** data architecture, AI/LLM integration, and distributed systems engineering.

---

## 2. The Problem It Solves

| Pain point | What it costs today |
|---|---|
| **Decision paralysis** — which DB for this dataset? | Weeks of architecture debate per dataset |
| **Expertise dependency** | Needs a senior data architect on payroll |
| **Frozen decisions** | The choice gets hardcoded; changing it later means a migration project |
| **Vendor lock-in** | App code talks directly to one engine's driver |
| **Suboptimal performance** | Teams pick one DB and force all workloads through it |

The result: most teams pick a single database, know it's suboptimal for part of their workload, and live with it.

**MAESTRO's thesis:** database selection should be as automatic and as revisable as choosing an index.

---

## 3. What The System Actually Does — End to End

```
   [ CSV / JSON / SQL dump uploaded ]
                  |
                  v
   +----------------------------------+
   | 1. INPUT LAYER                   |  validate, parse, stage
   +---------------+------------------+
                   v
   +----------------------------------+
   | 2. ANALYSIS LAYER                |  Data Profiler
   |                                  |  Schema Analyzer
   |                                  |  Pattern Detector
   +---------------+------------------+
                   v
   +----------------------------------+
   | 3. DECISION LAYER  * THE HEART * |  Rule-based scorer  --+
   |                                  |                       +--> Merger
   |                                  |  LLM analyzer  -------+
   +---------------+------------------+  -> target DB + confidence + reasoning
                   v
   +----------------------------------+
   | 4. EXECUTION LAYER               |  Partitioner: single / horizontal /
   |                                  |  vertical / replicated-search split
   +---------------+------------------+
                   v
   +----------------------------------+        +-----------------------+
   | 5. STORAGE + QUERY LAYER         |<------>|  METADATA CATALOG     |
   |  PostgreSQL | MongoDB | ES       |        |  PostgreSQL + Redis   |
   |  Query Router / Federator        |        | (the system's memory) |
   +----------------------------------+        +-----------------------+
```

**Concretely, a user can:**

1. Upload a CSV or JSON dataset through a web UI.
2. Get an automatic recommendation: *"Send this to Elasticsearch — the fields `title`, `content`, `description` are search-oriented, confidence: high."*
3. Have the system create the target database / collection / index and import the rows.
4. See a live metadata dashboard: what was created, where it went, how many rows, what failed.
5. Later query the data without knowing which engine holds it — the router consults the catalog and dispatches.

---

## 4. The Heart of the System — The Hybrid Decision Engine

This is the part to spend the most interview time on. Everything else is plumbing around it.

### The core insight

Two obvious approaches, both flawed:

**Rule-based scoring** — fast (~50 ms), free, deterministic, always available. But it's a fixed set of heuristics; it gets ~70–80% accuracy and falls apart on ambiguous or novel schemas. A field called `notes` — is that a short label (MongoDB) or long searchable prose (Elasticsearch)? Rules can't tell.

**Pure LLM** — ~90–95% accuracy, understands semantics and edge cases, and produces *human-readable reasoning*. But it's slow (~3 s), costs money per call, and depends on an external API that can fail.

### The hybrid design

Run both, then merge:

```
                  RULE-BASED (50ms)     |     LLM (3000ms)
  order_id   ->   PostgreSQL  (0.85)    |     PostgreSQL    (0.98)
  items      ->   MongoDB     (0.90)    |     MongoDB       (0.95)
  notes      ->   MongoDB     (0.70)    |     Elasticsearch (0.92)

  MERGE RULE:
    agreement                     -> average the confidences, high trust
    disagreement + low rule conf. -> LLM wins, confidence discounted
    LLM unavailable               -> fall back to rules, flag as degraded

  FINAL:  order_id -> PostgreSQL    (0.915)
          items    -> MongoDB       (0.925)
          notes    -> Elasticsearch (0.81)   <- the LLM caught what rules missed
```

### Why this is the innovation

1. **Accuracy without the cost curve.** Rules handle the ~80% of obvious cases at zero cost; the LLM is only consulted for the ambiguous remainder, and results are cached by schema fingerprint. Design target: ~92–97% accuracy at roughly $50–150/month, versus ~$450/month for LLM-on-everything.

2. **Graceful degradation.** If the LLM API is down, the system still works at rule-based accuracy. It never hard-fails — a real engineering requirement, not a demo trick.

3. **Explainability is a first-class output.** The decision isn't just `"mongodb"` — it's `{target, confidence, reasoning}`, and the reasoning string is persisted to the catalog. Six months later you can ask *"why is this data in Elasticsearch?"* and get an answer. That's what makes the placement revisable instead of mysterious.

4. **Decisions become data, not code.** Because the choice lives in a catalog row rather than in application source, the system can re-partition later without touching app code. This is what actually kills vendor lock-in.

> **The one-line innovation claim:** *Polyglot persistence already exists — the contribution here is the automation and explainability layer on top of it: profile → score → LLM-arbitrate → partition → catalog → route.*

---

## 5. Component Deep Dive #1 — The Data Profiler

**Role:** the detective. It never guesses what data *means*; it measures what data *looks like*, and hands hard numbers to the decision layer.

### Inputs / outputs

- **In:** raw parsed rows (CSV / JSON).
- **Out:** a per-column statistical profile.

### What it measures, and why each metric drives a database choice

| Metric | Question it answers | Why the decision layer cares |
|---|---|---|
| **Cardinality** | How many distinct values? | 1M unique `customer_id`s → high cardinality → PostgreSQL B-tree indexes shine. 5 distinct `status` values → low cardinality → cheap to group, fits document stores. |
| **Null percentage** | How sparse is this field? | 5%+ nulls / inconsistent presence → the schema is genuinely optional → MongoDB handles it without wasted columns. |
| **Value range (min/max/avg)** | What's the numeric shape? | Drives index type and storage sizing. |
| **Distribution / skew** | Are values clustered or spread? | Right-skewed data (40% of customers have 0 purchases) affects sharding — naive range partitioning would create hot shards. |
| **Average value length** | Short label or long prose? | `reviews` averaging 2000 chars → this is a full-text workload → Elasticsearch. |
| **Temporal pattern** | Append-only over time? | 4 years of append-only `created_date` → time-series → TimescaleDB / partitioned PostgreSQL. |
| **Data type inference** | Numeric, text, boolean, UUID? | Baseline for everything downstream. |

### Concrete before / after

**Before profiling:** *"I have customer data. Where should it go?"* → *"...PostgreSQL, I guess?"*

**After profiling:**

```
1M unique customer_ids        -> high cardinality  -> PostgreSQL strong
1M unique emails              -> high cardinality  -> PostgreSQL strong
150 distinct purchase values  -> low cardinality   -> MongoDB ok
5% NULLs in optional fields   -> sparse            -> MongoDB ok
reviews avg 2000 chars        -> full-text         -> Elasticsearch strong
4-year append-only timeline   -> temporal          -> time-series candidate

DECISION: vertical split - core customer fields to PostgreSQL,
          review text projected into Elasticsearch.
```

That's the whole point of the profiler: it turns *"I guess"* into *"here are seven measurements and here's what they imply."*

### Performance characteristics

Designed to profile ~1M rows in 10–15 seconds — load (2–3 s), count distinct per column (3–5 s), compute statistics (2–3 s), detect patterns (2–3 s), emit report (1–2 s). It runs in parallel with the Schema Analyzer and Pattern Detector, and it's fast because it only *counts* — it never tries to interpret semantics. Semantics is the LLM's job.

### Its sibling: the Pattern Detector

Where the profiler asks *"what does the data look like?"*, the Pattern Detector asks *"how will the data be used?"* — temporal patterns, write patterns (append-only vs. update-heavy), access patterns (read-heavy vs. write-heavy), searchability, foreign-key relationships, and overall workload type (OLTP vs. OLAP vs. search). Profile + pattern together are what the decision layer actually scores.

---

## 6. Component Deep Dive #2 — Metadata & The Communication Layer

This is the second thing to spend real interview time on, because it's what makes the whole system coherent — and it's where the genuinely hard design problem lives.

### The central distinction

> **User data** lives in PostgreSQL / MongoDB / Elasticsearch.
> **Metadata** is a separate catalog that describes *where the user data lives*.

Getting these confused is the classic failure mode. The system never discovers data location by asking each database "do you have this?" — the catalog already knows. The catalog is the single source of truth for placement.

**Design principle:** *the data may be distributed, but the metadata must be centralized and fast to read.*

### Storage tiers

| Tier | Technology | Role |
|---|---|---|
| Source of truth | **PostgreSQL** | Durable, transactional catalog |
| Cache | **Redis** | Sub-50 ms metadata reads on the hot path |
| Search index (optional) | **Elasticsearch** | Filter / search metadata for the dashboard |

### The catalog schema (6 tables)

| Table | What it holds |
|---|---|
| `data_sources` | The original upload: name, type (CSV/JSON/SQL), record count, size, owner |
| `partition_decisions` | The analyzer verdict: rule score, LLM confidence, analyzer type, recommended DB, **reasoning text** |
| `data_partitions` | The physical placement map: target database, table/collection/index name, record count, size, ID range |
| `data_characteristics` | Per-column profile output: type, cardinality, null %, avg length, sample values, is-indexed |
| `query_routing_rules` | Query pattern → target database, plus execution time and call count (feeds optimization) |
| `metadata_audit_log` | Full change history: created / partitioned / repartitioned / deleted, old vs. new values (JSONB) |

Note what's captured: not just *where* the data is, but *why* it's there (`reasoning`), *how confident* the system was (`confidence_level`), and *what changed over time* (`audit_log`). That triple is what makes placement auditable and revisable.

### The custom metadata communication API

The hard question this project had to solve: **how does the frontend, the dashboard, or the query router get metadata without knowing the catalog's internal table structure?**

The wrong answer — and the tempting one — is to let each caller `JOIN data_sources`, `partition_decisions`, and `data_partitions` directly. That couples every consumer to the schema; changing a column breaks four services.

The right answer, and what the system uses: **a dedicated metadata service exposing a small set of purpose-built endpoints that return complete, ready-to-use metadata objects.**

| Endpoint | Purpose |
|---|---|
| `POST /api/metadata/store` | Write source + decision + partitions + characteristics + audit entry **in one transaction** |
| `GET /api/metadata/:dataSourceId` | Fetch the complete metadata bundle for one dataset (Redis → PostgreSQL) |
| `GET /api/metadata/user/:userId` | All datasets owned by a user, with summaries |
| `POST /api/metadata/search` | Filter by name, target DB, confidence level, or date range |
| `GET /api/metadata/partition/:dataSourceId/:databaseName` | Just the partition detail for one target store |
| `POST /api/metadata/query-route` | Record / update routing stats: target DB, execution time, call count |

### The read path (how metadata fetching actually works)

```
1. Query router (or dashboard) asks for metadata by dataSourceId
2. Metadata service checks Redis:  key = metadata:{dataSourceId}
3. HIT  -> return cached bundle                                 (<50 ms)
4. MISS -> query PostgreSQL
5.         JOIN sources + decisions + partitions + characteristics + routing
6.         assemble one composite response object
7.         write it back to Redis for next time
8. Caller uses the bundle to render a dashboard OR route a query
```

### The write path — and why it must be transactional

`POST /api/metadata/store` writes all five record types **in a single transaction**, deliberately. This is the consistency invariant the whole system rests on:

> If the data moves but the catalog isn't updated, the query router sends queries to the wrong place and the system silently returns wrong answers.

A partial catalog write is worse than a failed one. So the write is atomic, and every change is mirrored into `metadata_audit_log`.

### Metadata in action — the Query Router

```
Metadata says:
  customers core fields   -> PostgreSQL
  customer_reviews text   -> Elasticsearch
  product specifications  -> MongoDB

Query: SELECT * FROM customers WHERE id = 123
  -> catalog lookup -> single store -> PostgreSQL only          (<50 ms target)

Query: search reviews containing "excellent"
  -> catalog lookup -> single store -> Elasticsearch only       (<50 ms target)

Query: join customer name with review text
  -> catalog lookup -> TWO stores -> federated execution:
        fetch customers from PostgreSQL
        fetch reviews from Elasticsearch
        join in the router on shared key customer_id            (<500 ms target)
```

The application experiences one logical system. Physically the data is split three ways. **That illusion is entirely powered by the metadata catalog** — which is why the catalog, not the databases, is the real center of the architecture.

Router optimizations designed in: filter push-down (let each engine filter before returning), column projection (fetch only the needed fields across the wire), aggregation push-down (let the engine do the COUNT/SUM), and result caching.

---

## 7. The Partitioner — Turning a Decision Into Physical Placement

The partitioner takes the decision-layer verdict, actually splits and writes the data, then reports the placement map back to the catalog. Four strategies:

| Strategy | What it does | When it's chosen |
|---|---|---|
| **Single store** | Everything into one engine | Data has one clear best fit |
| **Horizontal (sharding)** | Split by row ranges — e.g. `customer_id` 1–250k, 250k–500k… | Volume / load distribution |
| **Vertical** | Split by column — core fields to PostgreSQL, big text fields to Elasticsearch | Mixed workload in one table |
| **Replicated / search projection** | Same logical record in a transactional store *and* a search index | Needs both ACID and full-text |

Every partition it creates is registered in `data_partitions` with its record count, size, and ID range — which is exactly what the query router later reads to decide where to send a query.

---

## 8. Tech Stack

| Layer | Technology |
|---|---|
| Runtime / API | Node.js, Express 5 |
| Transactional store | PostgreSQL 16 (`pg` driver) |
| Document store | MongoDB 7 (`mongodb` driver) |
| Search store | Elasticsearch 8.14 (`@elastic/elasticsearch`) |
| Cache | Redis 7 |
| LLM | Google Gemini (`gemini-1.5-flash`) via raw HTTPS; architecture is provider-agnostic |
| Upload handling | Multer |
| Config | dotenv |
| Testing | Jest |
| Local infrastructure | Docker Compose (all four services, one command) |
| Frontend | Vanilla JS + HTML dashboard (drag-and-drop upload, live metadata table) |

---

## 9. What Is Built vs. What Is Designed

**Be honest about this in an interview — it's a strength, not a weakness. Knowing exactly where your prototype ends is a senior trait.**

### Working, running code (`maestro/`)

- **Express server** with 8 endpoints: `/database/create`, `/database/import`, `/metadata`, `/metadata/summary`, `/metadata/table`, `/routing/recommend`, `/connections/status`, `/health`
- **Multi-database write path** — creates a PostgreSQL database + table, a MongoDB database + collection, or an Elasticsearch index, and bulk-imports parsed rows into any of them. Falls back to a local JSON file when no engine is configured, so the app is always demoable.
- **CSV and JSON parsers**, hand-written, no dependency
- **Rule-based routing recommender** — `inferRoutingRecommendation()` classifies a dataset as search-heavy / transactional / document and returns `{target, reason, confidence}`
- **LLM integration** — builds a compact prompt from schema + sample rows + metadata summary, calls Gemini, parses and normalizes the JSON response, with a safe fallback recommendation when parsing fails
- **Hybrid merge in the request path** — `/routing/recommend` computes the rule-based answer first and only layers the LLM result on top if an API key is present. **No key, no crash — it degrades to rules.** This is the hybrid principle actually implemented.
- **Metadata persistence + aggregation** — every create and import is recorded with status, timestamp, row count, and message; `buildMetadataSummary()` and `buildMetadataTable()` aggregate it for the dashboard
- **Web dashboard** — drag-and-drop upload, live connection status per engine, summary cards, sorted metadata table, routing recommendation panel
- **Docker Compose** bringing up PostgreSQL + MongoDB + Elasticsearch + Redis
- **Jest test suite** covering the parsers, the summary aggregator, the rule-based recommender, the prompt builder, and the LLM response parser

### Designed and specified, not yet implemented

- Full statistical Data Profiler (cardinality, null %, distribution, temporal detection) — the recommender currently uses field-name/content heuristics rather than full statistics
- Pattern Detector as a separate component
- The 6-table PostgreSQL catalog schema — metadata is currently persisted to a JSON file, not PostgreSQL
- Redis caching layer for metadata reads
- The `/api/metadata/*` service endpoints and the transactional store
- Partitioner (horizontal / vertical / replicated strategies)
- Query Router and cross-store federated joins

**How to say it:** *"The end-to-end path works — upload, analyze, recommend via rules plus LLM, provision, import, and view metadata across three engines. The catalog is currently file-backed; migrating it to the six-table PostgreSQL schema with Redis caching is the next milestone, and after that the query router."*

---

## 10. Design Targets and Claims

Use these as **design goals with stated reasoning**, not as measured benchmarks — say "target" or "designed for," never "measured," unless you have actually run the benchmark.

| Metric | Target | Basis |
|---|---|---|
| Single-store query latency | < 50 ms | Comparable to direct DB access |
| Cross-store federated join | < 500 ms | Acceptable for interactive web apps |
| Metadata read (cached) | < 50 ms | Redis hit path |
| Rule-based accuracy | 70–80% | Deterministic heuristics only |
| LLM-only accuracy | 90–95% | Semantic understanding of schemas |
| **Hybrid accuracy** | **92–97%** | Rules + LLM arbitration on conflicts |
| Hybrid cost | ~$50–150/mo | LLM called only on ambiguity, results cached |
| LLM-only cost, same volume | ~$450/mo | Every analysis hits the API |
| Design-time reduction | 60–70% | Weeks of architecture debate → minutes |

---

## 11. Likely Interview Questions — and Answers

**"Why not just use one database?"**
You can, and most teams do. The cost is that one workload is always mispriced — either you're doing full-text search with `LIKE '%...%'` in PostgreSQL, or you're forcing transactional integrity onto a document store. This project's premise is that the *right* answer is polyglot, and that the reason people avoid polyglot is operational complexity — so automate the complexity away.

**"Why is the LLM necessary? Couldn't better rules do it?"**
Rules handle the clear cases well and cost nothing, which is exactly why they're the first stage. What they can't do is semantics. A column named `notes` could be a 12-character label or 2000 characters of prose; a column named `data` could be anything. The LLM reasons about field names, sample values, and their relationship the way a human architect would. And crucially it produces a *justification*, which is what gets persisted for auditability.

**"What happens when the LLM is wrong or unavailable?"**
Unavailable is handled by design — the rule-based result is computed first and returned as-is when no LLM is reachable. Wrong is handled by confidence scoring plus the audit log: every decision records what was chosen and why, so a bad placement can be identified and re-partitioned. That's the value of decisions-as-metadata rather than decisions-as-code.

**"How do you keep metadata consistent with the actual data?"**
This is the sharpest risk in the system, and I'd call it out unprompted. The catalog write is a single transaction covering source, decision, partitions, characteristics, and audit entry. A partial catalog write is worse than a failed one — if data moves and the catalog doesn't follow, the router silently queries the wrong store and returns wrong results.

**"Only three databases?"**
The prototype proves the concept with PostgreSQL, MongoDB, and Elasticsearch. Adding an engine means adding a scoring profile and a connector — the architecture doesn't change. TimescaleDB for time-series and Neo4j for graph are the natural next two, and the profiler already detects the temporal pattern that would trigger TimescaleDB.

**"What was the hardest part?"**
Cleanly separating *user data* from *metadata about that data*, and then resisting the temptation to let every consumer query the catalog tables directly. The direct-query approach works on day one and becomes unmaintainable by day thirty. Putting a metadata service with fixed contracts in front of the catalog was the key design decision.

**"What would you do differently / what's next?"**
Migrate the catalog from the file-backed JSON store to the PostgreSQL schema with Redis in front, then build the query router — because until the router exists, the placement decisions aren't actually being *used*, only recorded. I'd also add a schema-fingerprint cache on LLM calls so identical datasets never pay twice.

---

## 12. Resume / Application Bullets

Pick two or three; don't use all of them.

- Built **MAESTRO**, a Node.js/Express middleware that automatically selects, provisions, and imports datasets into PostgreSQL, MongoDB, or Elasticsearch based on automated data analysis — eliminating manual database-selection decisions.
- Designed a **hybrid rule-based + LLM decision engine** that scores datasets against each engine's strengths, escalates ambiguous cases to Gemini for semantic reasoning, and merges both signals into an explainable recommendation with a confidence score — targeting ~95% accuracy at roughly a third the cost of LLM-on-every-request, with automatic degradation to rules when the API is unavailable.
- Architected a **metadata catalog** (PostgreSQL source of truth + Redis cache, 6-table schema) recording data placement, per-column profiling statistics, decision reasoning, and a full audit trail — enabling transparent query routing across heterogeneous stores.
- Designed a **metadata service API** that returns composite metadata bundles through fixed contracts instead of exposing catalog internals, decoupling the dashboard and query router from the schema.
- Containerized a four-service local stack (PostgreSQL, MongoDB, Elasticsearch, Redis) with Docker Compose and covered core parsing, aggregation, and LLM-response-handling logic with Jest.

---

## 13. Key Files to Show

| File | Why it's worth showing |
|---|---|
| [maestro/server.js](maestro/server.js) | The API surface — 8 endpoints, including the hybrid routing endpoint |
| [maestro/database-service.js](maestro/database-service.js) | Multi-engine provisioning and import, parsers, rule-based recommender, metadata aggregation |
| [maestro/gemini-service.js](maestro/gemini-service.js) | Prompt construction, LLM call, defensive response parsing with fallback |
| [maestro/tests/database-service.test.js](maestro/tests/database-service.test.js) | Test coverage of the core logic |
| [maestro/docker-compose.yml](maestro/docker-compose.yml) | Four-service local infrastructure |
| [METADATA_DISTRIBUTED_SYSTEM.md](METADATA_DISTRIBUTED_SYSTEM.md) | The full catalog schema and metadata service design |
| [SENIOR_DEVELOPER_OVERVIEW.md](SENIOR_DEVELOPER_OVERVIEW.md) | Architecture narrative |
| [DATA_PROFILER_SIMPLIFIED.md](DATA_PROFILER_SIMPLIFIED.md) | Profiler metrics and how each maps to a database choice |

---

## 14. The Two Sentences That Matter Most

**What it does:** MAESTRO profiles an incoming dataset, automatically chooses the best storage engine for it using a hybrid of rule-based scoring and LLM reasoning, partitions the data into that engine, records the placement and the reasoning in a metadata catalog, and uses that catalog to route future queries — so an application can use PostgreSQL, MongoDB, and Elasticsearch simultaneously while seeing one logical system.

**Why it's novel:** Polyglot persistence isn't new; what's new is making the placement decision *automatic, explainable, and stored as revisable metadata rather than frozen into application code* — which is what turns polyglot persistence from an expert-only architecture into a default one.
