# PLOYGLO-DB: Implementation Architecture

---

## 📐 System Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                     CLIENT APPLICATIONS                          │
│              (REST API calls, SDK integrations)                  │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                    API GATEWAY & AUTH                            │
│    (TLS, API key validation, rate limiting, request logging)    │
└────────────────────────────┬────────────────────────────────────┘
                             │
        ┌────────────────────┼────────────────────┐
        │                    │                    │
┌───────▼──────────┐ ┌───────▼──────────┐ ┌──────▼────────┐
│   INGEST PATH    │ │   QUERY PATH     │ │  ANALYSIS     │
│                  │ │                  │ │                │
│ • File upload    │ │ • Route SQL      │ │ • Schema prof │
│ • Stream data    │ │ • Plan federated │ │ • Suggest     │
│ • Validate       │ │ • Execute        │ │   partitions  │
│ • Partition      │ │ • Merge results  │ │                │
└────────┬─────────┘ └────────┬─────────┘ └──────┬─────────┘
         │                    │                   │
         └────────────────────┼───────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
┌───────▼────────┐   ┌────────▼─────────┐  ┌──────▼──────────┐
│   METADATA     │   │  STORAGE LAYER   │  │  CACHE & INDEX  │
│   CATALOG      │   │                  │  │                 │
│                │   │ ┌──────────────┐ │  │ ┌─────────────┐ │
│ • Schema maps  │   │ │  PostgreSQL  │ │  │ │   Redis     │ │
│ • Partitioning │   │ │  (relational)│ │  │ │  (hot data) │ │
│ • Stats        │   │ └──────────────┘ │  │ └─────────────┘ │
│ • Query log    │   │                  │  │                 │
│ • Permissions  │   │ ┌──────────────┐ │  │ ┌─────────────┐ │
└────────────────┘   │ │  MongoDB     │ │  │ │   Job Queue │ │
                     │ │  (documents) │ │  │ │  (Celery)   │ │
                     │ └──────────────┘ │  │ └─────────────┘ │
                     │                  │  │                 │
                     │ ┌──────────────┐ │  │ ┌─────────────┐ │
                     │ │ Elasticsearch│ │  │ │  Kafka      │ │
                     │ │  (search)    │ │  │ │  (CDC)      │ │
                     │ └──────────────┘ │  │ └─────────────┘ │
                     └────────┬─────────┘  └─────────────────┘
                              │
                    ┌─────────▼──────────┐
                    │  OBSERVABILITY &   │
                    │    COMPLIANCE      │
                    │                    │
                    │ • Logs/Metrics     │
                    │ • Audit trail      │
                    │ • Alerts           │
                    └────────────────────┘
```

---

## 🔧 Core Components

### **1. API Gateway**

**Responsibility:** Handle all ingress traffic; authenticate; enforce rate limits; TLS termination.

**Key features:**
- API key validation (per-tenant)
- Rate limiting (10 req/sec for free tier, configurable for paid)
- Request/response logging (for audit and debugging)
- Graceful error handling with meaningful messages
- CORS handling for browser-based clients

**Technology:** Node.js (Express) or Python (FastAPI) + middleware

**Endpoints:**
```
POST   /v1/analyze                    # Suggest partitioning
POST   /v1/ingest                      # Load data + partition
POST   /v1/query                       # Execute query across stores
GET    /v1/schema                      # Get inferred schema
GET    /v1/stats                       # Stats on stored data
POST   /v1/overrides                   # Manual partitioning override
GET    /health                         # Health check
```

**Example request:**
```json
POST /v1/ingest
{
  "dataset_name": "users_and_orders",
  "data": [
    {
      "user_id": 1,
      "name": "Alice",
      "email": "alice@example.com",
      "orders": [
        { "order_id": 101, "total": 49.99, "timestamp": "2024-01-01T10:00:00Z" }
      ],
      "tags": ["premium", "early_adopter"]
    }
  ],
  "auto_partition": true
}
```

---

### **2. Schema Analyzer**

**Responsibility:** Profile incoming data and recommend partitioning strategy.

**Input:** JSON payloads, CSV headers, SQL schema

**Output:** Partitioning recommendations with reasoning

**Algorithm (Scoring Function):**

For each logical entity/field, compute:

```
score_relational =
    2 * (foreign_key_count) +
    1 * (schema_stability_score) +
    1 * (uniqueness_ratio) +
    1 * (avg_join_frequency) +
    0.5 * (transaction_update_ratio)

score_nosql =
    2 * (nesting_depth) +
    1 * (schema_variance) +
    1 * (read_heavy_document_ratio) +
    1 * (text_search_need_score) +
    0.5 * (write_throughput_score)
```

**Decision logic:**
```
if score_relational - score_nosql > THRESHOLD:
    destination = "PostgreSQL"
elif text_search_heavy:
    destination = "Elasticsearch"
elif high_cardinality_or_timeseries:
    destination = "Cassandra" or "TimescaleDB"
else:
    destination = "MongoDB"
```

**Explainability Output:**
```json
{
  "recommendations": {
    "users": {
      "destination": "PostgreSQL",
      "score_relational": 8.5,
      "score_nosql": 2.1,
      "reasoning": [
        "High FK linkage to orders (score +2.0)",
        "Stable schema with fixed fields (score +1.0)",
        "High uniqueness on user_id (score +1.0)",
        "Frequent joins in query patterns (score +1.0)"
      ]
    },
    "orders": {
      "destination": "PostgreSQL",
      "score_relational": 7.2,
      "reasoning": [
        "Transactional updates and ACID needed (score +1.0)",
        "Joins with users and products (score +2.0)"
      ]
    },
    "activity_logs": {
      "destination": "Elasticsearch",
      "score_relational": 1.5,
      "score_nosql": 8.3,
      "reasoning": [
        "Append-only, variable schema (score +1.5)",
        "Full-text search on event descriptions (score +2.0)",
        "High write throughput (score +1.0)"
      ]
    }
  }
}
```

**Implementation:**
- Language: Python (with scikit-learn for profiling)
- Inputs: JSON Schema detection, statistical analysis
- Outputs: JSON recommendations stored in metadata catalog

---

### **3. Partitioning & Storage Layer**

**Responsibility:** Store data in appropriate databases; maintain schema metadata; ensure multi-tenancy isolation.

**Storage Backends:**

| Database | Use Case | Configuration |
|----------|----------|----------------|
| **PostgreSQL** | Relational, ACID transactions | AWS RDS with read replicas |
| **MongoDB** | Documents, flexible schema | MongoDB Atlas, sharded clusters |
| **Elasticsearch** | Full-text search, analytics | Elasticsearch Cloud, separate indices per tenant |
| **Cassandra/TimescaleDB** | Time-series, massive write scale | For append-only event logs |

**Multi-tenancy Strategy:**
- **Shared schema approach** (initial MVP): Single DB instance, tenant_id column on all tables
- **Dedicated DB per tenant** (Pro tier+): Separate schema or separate RDS instance per customer
- **Hybrid** (Enterprise): Configurable per customer

**Data Model Example (PostgreSQL):**
```sql
-- Tenant isolation
CREATE TABLE tenants (
    tenant_id UUID PRIMARY KEY,
    api_key_hash VARCHAR(255) UNIQUE,
    plan VARCHAR(50), -- free, pro, business, enterprise
    created_at TIMESTAMP,
    metadata JSONB
);

-- Schema catalog
CREATE TABLE schema_catalog (
    tenant_id UUID REFERENCES tenants(tenant_id),
    dataset_name VARCHAR(255),
    entity_name VARCHAR(255),
    destination_db VARCHAR(50), -- 'postgresql', 'mongodb', 'elasticsearch'
    schema_definition JSONB,
    created_at TIMESTAMP,
    PRIMARY KEY (tenant_id, dataset_name, entity_name)
);

-- Actual user data (example for 'users')
CREATE TABLE users (
    tenant_id UUID,
    user_id INT,
    name VARCHAR(255),
    email VARCHAR(255),
    created_at TIMESTAMP,
    PRIMARY KEY (tenant_id, user_id),
    FOREIGN KEY (tenant_id) REFERENCES tenants(tenant_id)
);
```

**MongoDB Schema (for documents):**
```javascript
// Collection: activity_logs
db.activity_logs.insertMany([
  {
    tenant_id: "uuid-123",
    log_id: ObjectId(),
    user_id: 1,
    event_type: "page_view",
    properties: {
      page_path: "/products",
      referrer: "/home"
    },
    timestamp: ISODate("2024-01-01T10:00:00Z"),
    metadata: { ... }
  }
]);

// Index for tenant isolation + timestamp queries
db.activity_logs.createIndex({ tenant_id: 1, timestamp: -1 });
```

---

### **4. Query Router & Federation Engine**

**Responsibility:** Accept user queries (SQL); analyze them; route to appropriate stores; merge results.

**Three Execution Paths:**

#### **Path A: Single-Store Query (Fast)**
```
User Query: SELECT * FROM users WHERE email = 'alice@example.com'
            ↓
         Router analyzes schema
            ↓
         Query touches ONLY PostgreSQL table
            ↓
         Direct passthrough to PostgreSQL
            ↓
         Return results
```

#### **Path B: Cross-Store Query via In-Memory Join (Medium Speed)**
```
User Query: SELECT u.name, l.event_type
            FROM users u
            JOIN activity_logs l ON u.user_id = l.user_id
            WHERE u.email = 'alice@example.com'
            ↓
         Router identifies:
         - users → PostgreSQL
         - activity_logs → Elasticsearch
         - Join key: user_id
            ↓
         Execute in parallel:
         - Fetch from PostgreSQL: SELECT * FROM users WHERE email = ?
         - Fetch from Elasticsearch: GET activity_logs WHERE user_id = ?
            ↓
         In-app join (only works if smaller side < 100K rows)
         - Fetch user → memory
         - Fetch logs for that user
         - Join in application layer
            ↓
         Return merged results
```

#### **Path C: Materialized View / Federated Query (Trino)**
```
User Query: SELECT * FROM large_user_base u
            JOIN large_log_table l ON u.id = l.user_id
            ↓
         Router detects expensive cross-store join
            ↓
         Check: Is there a materialized view for this pattern?
            ↓
         If yes: Query the materialized view (fast)
         If no:
           - Dispatch to Trino (if enabled)
           - OR return error + suggestion to materialize
            ↓
         Return results
```

**Query Parser (example):**
```python
def analyze_query(sql_query: str, schema_catalog: dict) -> QueryPlan:
    """
    Parse SQL and generate execution plan.
    """
    parsed = sqlparse.parse(sql_query)[0]

    tables_touched = extract_tables(parsed)
    joins = extract_joins(parsed)

    destinations = {}
    for table in tables_touched:
        destinations[table] = schema_catalog[table]['destination_db']

    unique_destinations = set(destinations.values())

    if len(unique_destinations) == 1:
        # Single store: direct passthrough
        return QueryPlan(
            type="single_store",
            store=list(unique_destinations)[0],
            query=sql_query
        )
    else:
        # Cross-store: decide strategy
        if is_small_join(joins, schema_catalog):
            return QueryPlan(
                type="in_memory_join",
                subqueries=[...],
                join_key=extract_join_key(joins)
            )
        else:
            return QueryPlan(
                type="materialized_or_error",
                suggestion="Create materialized view for this pattern"
            )
```

**Router Configuration:**
```yaml
# .ploy/router-config.yaml
routing:
  default_strategy: "in_memory_join"
  max_in_memory_rows: 100000
  max_cross_store_latency_ms: 500
  enable_trino: false  # Optional: enable for complex joins

  materialized_views:
    - pattern: "users JOIN orders"
      cache_in: "redis"
      refresh_interval: "5m"
```

---

### **5. Metadata Catalog**

**Responsibility:** Store all system metadata, schema mappings, statistics, audit logs.

**What it tracks:**
- Schema inferences (original vs. inferred, manual overrides)
- Data partitioning decisions (which data lives where)
- Query execution history (latency, errors, resource usage)
- Tenant permissions (what each user can access)
- Cost allocation (storage, API calls, compute)

**Schema:**
```sql
-- Core metadata
CREATE TABLE schema_mappings (
    id UUID PRIMARY KEY,
    tenant_id UUID,
    dataset_id VARCHAR(255),
    entity_name VARCHAR(255),
    field_name VARCHAR(255),
    data_type VARCHAR(100),
    destination_db VARCHAR(50),
    partitioning_reason TEXT,
    manual_override BOOLEAN,
    override_reason TEXT,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

-- Query execution log (for analytics)
CREATE TABLE query_log (
    id UUID PRIMARY KEY,
    tenant_id UUID,
    query_hash VARCHAR(255),
    execution_time_ms INT,
    rows_returned INT,
    stores_touched TEXT[], -- ['postgresql', 'mongodb']
    success BOOLEAN,
    error_message TEXT,
    created_at TIMESTAMP
);

-- Data statistics (for optimizer hints)
CREATE TABLE data_statistics (
    id UUID PRIMARY KEY,
    tenant_id UUID,
    dataset_id VARCHAR(255),
    entity_name VARCHAR(255),
    row_count BIGINT,
    estimated_size_bytes BIGINT,
    field_cardinality JSONB,
    last_updated TIMESTAMP
);
```

---

### **6. Caching & Materialization Layer**

**Responsibility:** Pre-compute expensive joins; cache hot data; reduce latency for federated queries.

**Technologies:**
- **Redis:** In-memory cache for hot data, materialized join results
- **Materialized Views:** Pre-joined tables in PostgreSQL or MongoDB
- **Elasticsearch:** Pre-computed aggregations

**Materialization Strategy:**
```python
# Auto-materialize frequent join patterns
frequent_joins = analyze_query_log()

for join_pattern in frequent_joins:
    if join_pattern['frequency'] > THRESHOLD and join_pattern['avg_latency_ms'] > 500:
        # Create materialized view
        create_materialized_view(join_pattern)
        schedule_refresh_job(join_pattern, interval='5m')
```

**Cache Invalidation:**
- Write-through on data ingestion (immediate consistency)
- TTL-based expiration (5 min default, configurable)
- Event-driven refresh via Kafka/CDC

---

### **7. Change Data Capture (CDC) & Sync**

**Responsibility:** Keep data consistent across stores when needed; track changes for audit.

**Implementation:**
- Use Debezium for PostgreSQL → CDC → Kafka
- Kafka consumers subscribe to relevant topics
- Duplicate data to other stores if needed (eventual consistency)
- Kafka also powers audit logs and real-time metrics

**Example flow:**
```
PostgreSQL (users table changes)
    ↓
Debezium PostgreSQL Connector
    ↓
Kafka topic: tenant.users.updates
    ↓
Consumer 1: MongoDB sync
Consumer 2: Elasticsearch index
Consumer 3: Audit log
```

---

### **8. Observability & Monitoring**

**Key Metrics:**
```python
# Prometheus-style metrics

# Latency
ploy_query_duration_seconds{destination="postgresql", status="success"}
ploy_query_duration_seconds{destination="mongodb", status="success"}
ploy_cross_store_join_duration_seconds{}

# Throughput
ploy_queries_total{method="analyze", status="success"}
ploy_ingest_records_total{destination="postgresql"}
ploy_ingest_records_total{destination="mongodb"}

# Storage
ploy_storage_bytes{tenant_id="...", destination="postgresql"}
ploy_storage_bytes{tenant_id="...", destination="mongodb"}

# Errors
ploy_errors_total{error_type="schema_mismatch"}
ploy_errors_total{error_type="cross_store_join_timeout"}
```

**Logging:**
- Structured logs (JSON) to ELK stack
- Trace all requests through correlation ID
- Log to: API requests, schema decisions, query execution, data ingestion

**Dashboards:**
- Query latency distribution (by store, by customer)
- Data partitioning heatmap (which data goes where)
- Tenant usage (API calls, storage, cost)
- Error rates and types

---

## 🏗️ MVP Implementation Phases

### **Phase 1: Foundation (Weeks 1–4)**

**Deliverables:**
- [ ] Analyzer service (JSON profile → partitioning recommendation)
- [ ] Single PostgreSQL + MongoDB instance (shared tenant)
- [ ] Ingest API (`POST /ingest`, partitions and stores data)
- [ ] Health checks and basic error handling

**Tech Stack:**
```
Language: Node.js + TypeScript (or Python + FastAPI)
Databases: PostgreSQL, MongoDB (managed: AWS RDS, MongoDB Atlas)
Deployment: Docker Compose (local), AWS Lambda/ECS (cloud)
```

**Code Structure:**
```
PLOYGLO-DB/
├── src/
│   ├── api/
│   │   ├── gateway.ts           # Express API gateway
│   │   ├── auth.ts              # API key validation
│   │   └── handlers/
│   │       ├── ingest.ts
│   │       ├── analyze.ts
│   │       ├── query.ts
│   ├── analyzer/
│   │   ├── profiler.ts          # Data profiling
│   │   ├── scorer.ts            # Scoring function
│   │   └── recommender.ts       # Partitioning logic
│   ├── storage/
│   │   ├── postgres.ts          # PG client + helpers
│   │   ├── mongodb.ts           # Mongo client + helpers
│   │   └── connector.ts         # DB abstraction
│   ├── catalog/
│   │   └── metadata.ts          # Metadata operations
│   ├── config/
│   │   └── config.ts            # Env + defaults
│   └── utils/
│       └── logger.ts
├── tests/
│   ├── analyzer.test.ts
│   ├── ingest.test.ts
│   └── integration.test.ts
├── docker-compose.yml
├── package.json
└── README.md
```

**Example: Analyzer Endpoint**
```typescript
// src/api/handlers/analyze.ts
app.post('/v1/analyze', async (req, res) => {
  const { data, dataset_name } = req.body;

  // Profile the data
  const profile = await profiler.profile(data);

  // Score and recommend
  const recommendations = await scorer.score(profile);

  res.json({
    dataset_name,
    recommendations,
    reasoning: scorer.explain(recommendations)
  });
});
```

---

### **Phase 2: Query Engine (Weeks 5–8)**

**Deliverables:**
- [ ] Query router (SQL parsing, route to single store)
- [ ] Support cross-store in-memory joins
- [ ] Query execution logging
- [ ] Performance metrics collection

**New code modules:**
```
├── src/query/
│   ├── parser.ts                # SQL parsing
│   ├── router.ts                # Route to appropriate DB
│   ├── executor.ts              # Execute and merge results
│   ├── join-engine.ts           # In-memory join logic
│   └── planner.ts               # Query planning
```

**Example: Query Router**
```typescript
// src/query/router.ts
async function route(sql: string, tenantId: string) {
  const parsed = parser.parse(sql);
  const tables = parsed.tables;

  // Get destinations from catalog
  const destinations = await catalog.getDestinations(tenantId, tables);
  const uniqueDests = new Set(Object.values(destinations));

  if (uniqueDests.size === 1) {
    // Single store: direct execution
    const store = Array.from(uniqueDests)[0];
    return execute(store, sql, tenantId);
  } else {
    // Cross-store: in-memory join
    const joinKey = parsed.joinKey;
    return executeCrossStore(sql, destinations, joinKey, tenantId);
  }
}
```

---

### **Phase 3: Production & Multi-tenancy (Weeks 9–12)**

**Deliverables:**
- [ ] Multi-tenancy (separate API keys, schema isolation)
- [ ] Materialized views for common join patterns
- [ ] Redis caching layer
- [ ] Security (TLS, encryption, audit logs)
- [ ] Documentation & example project

**New code:**
```
├── src/tenancy/
│   ├── isolation.ts             # Tenant isolation logic
│   └── provisioning.ts          # Tenant onboarding
├── src/cache/
│   ├── redis.ts                 # Redis client
│   └── invalidation.ts          # Cache invalidation
├── src/materialization/
│   ├── view-builder.ts          # Auto-materialize joins
│   └── refresh-jobs.ts          # Schedule refreshes
├── src/security/
│   ├── encryption.ts            # At-rest encryption
│   └── audit-log.ts             # Audit trail
```

---

## 🔌 API Specification

### **POST /v1/analyze**
Analyze data and get partitioning recommendations.

**Request:**
```json
{
  "data": [...],           // Array of objects or CSV string
  "dataset_name": "users",
  "hints": {
    "primary_key": ["id"],
    "join_patterns": [["users.id", "orders.user_id"]]
  }
}
```

**Response:**
```json
{
  "dataset_name": "users",
  "recommendations": {
    "users": {
      "destination": "postgresql",
      "score_relational": 8.5,
      "score_nosql": 2.1,
      "confidence": 0.95,
      "reasoning": [...]
    },
    "orders": { ... },
    "logs": { ... }
  },
  "execution_time_ms": 125
}
```

---

### **POST /v1/ingest**
Load data and partition it across stores.

**Request:**
```json
{
  "dataset_id": "users-prod-001",
  "data": [...],
  "auto_partition": true,
  "overrides": {
    "logs": { "destination": "elasticsearch" }
  }
}
```

**Response:**
```json
{
  "dataset_id": "users-prod-001",
  "status": "success",
  "summary": {
    "records_ingested": 1000,
    "records_to_postgresql": 850,
    "records_to_mongodb": 150,
    "execution_time_ms": 2340
  },
  "schema_id": "schema-abc123"
}
```

---

### **POST /v1/query**
Execute a query across one or more stores.

**Request:**
```json
{
  "query": "SELECT u.name, COUNT(o.id) as order_count FROM users u LEFT JOIN orders o ON u.id = o.user_id GROUP BY u.id",
  "max_latency_ms": 500,
  "explain": true
}
```

**Response:**
```json
{
  "status": "success",
  "results": [
    { "name": "Alice", "order_count": 5 },
    { "name": "Bob", "order_count": 3 }
  ],
  "execution_plan": {
    "type": "cross_store_join",
    "stores_queried": ["postgresql", "mongodb"],
    "join_strategy": "in_memory"
  },
  "execution_time_ms": 320
}
```

---

## 💾 Data Models & Schemas

### **PostgreSQL Core Tables**

```sql
-- Tenants
CREATE TABLE tenants (
    tenant_id UUID PRIMARY KEY,
    api_key_hash VARCHAR(255) UNIQUE NOT NULL,
    plan VARCHAR(50) DEFAULT 'free',
    created_at TIMESTAMP DEFAULT NOW(),
    metadata JSONB
);

-- Schema Catalog (tracks how data is partitioned)
CREATE TABLE schema_mappings (
    id UUID PRIMARY KEY,
    tenant_id UUID REFERENCES tenants(tenant_id),
    dataset_id VARCHAR(255) NOT NULL,
    entity_name VARCHAR(255) NOT NULL,
    field_name VARCHAR(255),
    destination_db VARCHAR(50), -- 'postgresql', 'mongodb', 'elasticsearch'
    field_type VARCHAR(100),
    is_nullable BOOLEAN,
    is_primary_key BOOLEAN,
    is_foreign_key BOOLEAN,
    foreign_key_target TEXT,
    manual_override BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(tenant_id, dataset_id, entity_name, field_name)
);

-- Query Execution Log
CREATE TABLE query_execution_log (
    id UUID PRIMARY KEY,
    tenant_id UUID REFERENCES tenants(tenant_id),
    query_hash VARCHAR(255),
    raw_query TEXT,
    execution_start TIMESTAMP,
    execution_duration_ms INT,
    rows_returned INT,
    stores_queried VARCHAR(50)[],
    success BOOLEAN,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    INDEX idx_tenant_created (tenant_id, created_at)
);

-- Data Statistics
CREATE TABLE data_statistics (
    id UUID PRIMARY KEY,
    tenant_id UUID REFERENCES tenants(tenant_id),
    dataset_id VARCHAR(255),
    entity_name VARCHAR(255),
    row_count BIGINT,
    estimated_size_bytes BIGINT,
    avg_row_size_bytes INT,
    last_updated TIMESTAMP,
    UNIQUE(tenant_id, dataset_id, entity_name)
);

-- Audit Trail
CREATE TABLE audit_log (
    id UUID PRIMARY KEY,
    tenant_id UUID REFERENCES tenants(tenant_id),
    action VARCHAR(100), -- 'ingest', 'query', 'override'
    resource_id VARCHAR(255),
    details JSONB,
    created_at TIMESTAMP DEFAULT NOW()
);
```

---

## 🔐 Security Model

**Tenant Isolation:**
- API key per tenant (hashed, stored in DB)
- Row-level security: All queries filtered by tenant_id
- No cross-tenant data leakage

**Encryption:**
- In-transit: TLS 1.2+
- At-rest: AES-256 encryption for sensitive fields (optional, Enterprise tier)
- API key storage: bcrypt hash

**Audit & Compliance:**
- All data access logged with timestamp, user, query
- Retention: 90 days (configurable)
- GDPR: Delete operation clears all tenant data

---

## 🚀 Deployment Architecture

### **Development**
```bash
docker-compose up  # Spins up API, Postgres, MongoDB, Redis
```

### **Production (AWS)**
```
┌─────────────────────────────────────┐
│      CloudFront (CDN) / ALB         │
└────────────┬────────────────────────┘
             │
┌────────────▼────────────────────────┐
│  ECS Fargate (API servers, x3)      │
│  Auto-scaling based on CPU/memory   │
└────────────┬────────────────────────┘
             │
    ┌────────┼────────┐
    │        │        │
┌───▼──┐ ┌──▼───┐ ┌──▼────┐
│ RDS  │ │Atlas │ │ES     │
│ PG   │ │Mongo │ │Cloud  │
└──────┘ └──────┘ └───────┘

+ Redis (ElastiCache)
+ Kafka (MSK) for CDC
+ Monitoring: CloudWatch + Datadog
```

### **Infrastructure as Code (Terraform)**
```hcl
# terraform/main.tf
resource "aws_ecs_service" "ploy_api" {
  name = "ploy-api"
  cluster = aws_ecs_cluster.main.id
  desired_count = 3
  task_definition = aws_ecs_task_definition.ploy.arn

  load_balancer {
    target_group_arn = aws_lb_target_group.ploy.arn
    container_name = "ploy-api"
    container_port = 3000
  }

  auto_scaling_group {
    min_capacity = 2
    max_capacity = 10
    target_cpu = 70
  }
}

resource "aws_db_instance" "postgres" {
  identifier = "ploy-postgres"
  engine = "postgres"
  instance_class = "db.t3.medium"
  allocated_storage = 100

  multi_az = true
  backup_retention_period = 30
}
```

---

## 🧪 Testing Strategy

### **Unit Tests**
- Analyzer logic (scoring, recommendations)
- Query parser and router
- Metadata catalog operations

### **Integration Tests**
- End-to-end: ingest → analyze → query
- Multi-store joins (Postgres + MongoDB)
- Cross-tenant isolation

### **Load Tests**
- 100 concurrent ingest requests
- 1000 QPS query load
- 10GB dataset partitioning

### **Example Test:**
```typescript
// tests/integration.test.ts
describe('End-to-end: Ingest + Query', () => {
  it('should partition data and return correct results', async () => {
    const testData = {
      users: [{ id: 1, name: 'Alice', email: 'alice@example.com' }],
      logs: [{ user_id: 1, event: 'login', timestamp: '...' }]
    };

    // Ingest
    const result = await client.ingest({
      data: testData,
      auto_partition: true
    });
    expect(result.status).toBe('success');

    // Query across stores
    const query = 'SELECT u.name, l.event FROM users u JOIN logs l ON u.id = l.user_id';
    const queryResult = await client.query({ query });
    expect(queryResult.results.length).toBe(1);
    expect(queryResult.results[0].name).toBe('Alice');
  });
});
```

---

## 📊 Performance Targets

| Operation | Target | Notes |
|-----------|--------|-------|
| Single-store query | <50ms | Direct DB pass-through |
| Small cross-store join (<100K rows) | <500ms | In-memory join |
| Large cross-store query | <2s | Materialized view or Trino |
| Data analysis + ingest (10K rows) | <5s | Parallel processing |
| Schema inference | <1s | Profiling on sample (1K rows) |

---

## 🛣️ Migration Path for Users

**Week 1:** Upload sample data, analyze recommendations
**Week 2:** Ingest full dataset, run sample queries
**Week 3:** Migrate application queries to PLOYGLO-DB API
**Week 4:** Cut over to PLOYGLO-DB in production

---

## 📝 Success Metrics

**Technical:**
- Analyzer accuracy: >85% correct partitioning decisions
- Query latency: <500ms for 95th percentile
- Availability: >99.5% uptime
- Zero cross-tenant data leakage

**Product:**
- TTM (time-to-first-query): <10 minutes
- Setup complexity score: <3/10 (very easy)
- Query language support: SQL + REST JSON

**Business:**
- Free → Pro conversion: >5%
- Customer retention: >90% (12-month)
- NPS: >50 within first year

---

## 🎯 Known Limitations (v1.0)

1. **Cross-store joins** can't scale beyond ~100K rows per side (use materialization)
2. **Global ACID transactions** not supported (relational parts are ACID; cross-store is eventual consistency)
3. **Schema evolution** requires re-analysis and re-partitioning
4. **Real-time sync** between stores has ~1-5min latency (CDC refresh interval)
5. **Query syntax** limited to SQL (no custom DSL yet)

---

**This architecture is production-ready for MVP. Refine based on real usage patterns and feedback from beta users.**
