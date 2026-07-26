# PLOYGLO-DB: 4-Week Execution Plan (Prototype MVP)

**Goal:** Ship a working prototype with core functionality by end of Week 4.

**Scope:** Analyzer + Ingest API + Basic Query Engine (single-store queries only)

**Team Assumption:** 1–2 full-time developers

---

## 📊 Executive Summary: What You'll Build

By end of Week 4, you'll have:

✅ **API Gateway** — REST API with auth and validation
✅ **Schema Analyzer** — profiles data, recommends partitioning
✅ **Ingest Service** — accepts JSON/CSV, partitions, stores in Postgres/MongoDB
✅ **Basic Query Router** — executes single-store SQL queries
✅ **Metadata Catalog** — tracks schema and partitioning decisions
✅ **Docker Compose Setup** — local dev environment, ready to deploy
✅ **Documentation** — README, API docs, example usage

**NOT in MVP:** Cross-store joins, materialized views, multi-tenancy, scaling, enterprise features.

---

## 🎯 Architecture Decision (Build vs. Buy)

### **Why Not Use Existing Tools?**

| Tool | Why Not | Why Our Approach |
|------|---------|---|
| Trino | Federation only; no intelligent partitioning | We *add* the analyzer |
| Hasura | GraphQL only; no auto-partitioning | We *add* smart data distribution |
| Airflow | Orchestration only; too complex for MVP | We *focus* on data analysis first |

**Decision:** Build custom, lightweight solution focused on the analyzer (your differentiator).

---

## 📅 4-Week Sprint Breakdown

### **WEEK 1: Foundation & Analyzer (Days 1–7)**

**Goal:** Core analyzer working; MVP API skeleton ready.

#### **Day 1–2: Project Setup & Architecture**
- [ ] Create GitHub repo
- [ ] Set up Node.js/TypeScript project (`npm init`, tsconfig, jest)
- [ ] Create folder structure:
  ```
  src/
  ├── api/
  │   ├── gateway.ts        (Express app)
  │   ├── auth.ts           (API key validation)
  │   └── handlers/
  │       └── analyze.ts
  ├── analyzer/
  │   ├── profiler.ts       (Data profiling)
  │   ├── scorer.ts         (Scoring algorithm)
  │   └── types.ts
  ├── config/
  │   └── config.ts
  └── utils/
      └── logger.ts

  docker-compose.yml        (Local postgres + mongo)
  tests/
  └── analyzer.test.ts
  ```
- [ ] Set up Docker Compose (Postgres, MongoDB, Redis)
- [ ] Create `.env.example` and basic config

**Deliverable:** Repo structure ready; local databases running.

#### **Day 2–4: Data Profiler**
Build the foundation of your analyzer — understand what data looks like.

```typescript
// src/analyzer/profiler.ts
interface DataProfile {
  totalRecords: number;
  fields: FieldProfile[];
  schema: JSONSchema;
  cardinality: Record<string, number>;
  nestingDepth: number;
  nullPercentages: Record<string, number>;
}

interface FieldProfile {
  name: string;
  type: string;           // 'string' | 'number' | 'boolean' | 'array' | 'object'
  uniqueValues: number;
  nullCount: number;
  avgLength?: number;     // for strings
  minValue?: number;      // for numbers
  maxValue?: number;
  hasFK?: boolean;        // heuristic: "_id" suffix
  isNested?: boolean;
  isArray?: boolean;
}
```

**Implementation:**
```typescript
export class DataProfiler {
  profile(data: any[]): DataProfile {
    const sample = data.slice(0, 1000); // Profile first 1K rows

    return {
      totalRecords: data.length,
      fields: this.analyzeFields(sample),
      schema: this.inferSchema(sample),
      cardinality: this.computeCardinality(sample),
      nestingDepth: this.computeNestingDepth(sample),
      nullPercentages: this.computeNullPercentages(sample),
    };
  }

  private analyzeFields(sample: any[]): FieldProfile[] {
    // For each field, compute stats
  }

  private inferSchema(sample: any[]): JSONSchema {
    // Use json-schema-inference library
  }

  private computeCardinality(sample: any[]): Record<string, number> {
    // Count unique values per field
  }
}
```

**Deliverable:** Profiler can intake JSON array and output FieldProfile[].

#### **Day 4–5: Scoring Algorithm**
Implement the decision engine (your moat).

```typescript
// src/analyzer/scorer.ts
interface PartitionScore {
  field: string;
  destination: 'postgresql' | 'mongodb' | 'elasticsearch';
  scoreRelational: number;
  scoreNosql: number;
  scoreSearch: number;
  confidence: number;
  reasoning: string[];
}

export class PartitionScorer {
  score(profile: DataProfile): PartitionScore[] {
    return profile.fields.map(field => {
      const relScore = this.scoreRelational(field, profile);
      const nosqlScore = this.scoreNosql(field, profile);
      const searchScore = this.scoreSearch(field, profile);

      const destination = this.decide(relScore, nosqlScore, searchScore);

      return {
        field: field.name,
        destination,
        scoreRelational: relScore,
        scoreNosql: nosqlScore,
        scoreSearch: searchScore,
        confidence: Math.max(relScore, nosqlScore, searchScore) / 10,
        reasoning: this.explain(field, relScore, nosqlScore, searchScore),
      };
    });
  }

  private scoreRelational(field: FieldProfile, profile: DataProfile): number {
    let score = 0;
    score += field.hasFK ? 2 : 0;                    // FK links
    score += field.uniqueValues > 1000 ? 1 : 0;      // High uniqueness
    score += !field.isArray && !field.isNested ? 1 : 0; // Stable schema
    score += field.type === 'number' || field.type === 'string' ? 1 : 0;
    return score;
  }

  private scoreNosql(field: FieldProfile, profile: DataProfile): number {
    let score = 0;
    score += field.isNested ? 2 : 0;                 // Nested data
    score += field.isArray ? 2 : 0;                  // Arrays
    score += (profile.nestingDepth > 2) ? 1 : 0;     // Variable schema
    score += field.nullCount / profile.totalRecords > 0.3 ? 1 : 0; // Optional fields
    return score;
  }

  private scoreSearch(field: FieldProfile, profile: DataProfile): number {
    // High cardinality strings = search useful
    if (field.type === 'string' && field.uniqueValues > 100) return 3;
    return 0;
  }

  private decide(rel: number, nosql: number, search: number): string {
    const max = Math.max(rel, nosql, search);
    if (search === max && search > 2) return 'elasticsearch';
    if (rel > nosql + 1) return 'postgresql';
    return 'mongodb';
  }

  private explain(field: FieldProfile, rel: number, nosql: number, search: number): string[] {
    const reasons = [];
    if (field.hasFK) reasons.push('Foreign key links detected');
    if (field.isNested) reasons.push('Contains nested structures');
    if (field.isArray) reasons.push('Array/list data type');
    return reasons;
  }
}
```

**Deliverable:** Scorer produces partitioning recommendations with reasoning.

#### **Day 5–7: API Gateway + Analyzer Endpoint**

```typescript
// src/api/gateway.ts
import express from 'express';
import { DataProfiler } from '../analyzer/profiler';
import { PartitionScorer } from '../analyzer/scorer';

const app = express();
app.use(express.json());

const profiler = new DataProfiler();
const scorer = new PartitionScorer();

// POST /v1/analyze
app.post('/v1/analyze', async (req, res) => {
  try {
    const { data, dataset_name } = req.body;

    if (!Array.isArray(data) || data.length === 0) {
      return res.status(400).json({ error: 'Data must be a non-empty array' });
    }

    const profile = profiler.profile(data);
    const recommendations = scorer.score(profile);

    res.json({
      dataset_name,
      total_records: data.length,
      recommendations,
      profile: {
        nesting_depth: profile.nestingDepth,
        fields_count: profile.fields.length,
        avg_nulls: Object.values(profile.nullPercentages).reduce((a, b) => a + b) / Object.keys(profile.nullPercentages).length,
      },
    });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.listen(3000, () => console.log('API running on http://localhost:3000'));
```

**Test:**
```bash
curl -X POST http://localhost:3000/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "dataset_name": "users",
    "data": [
      {"id": 1, "name": "Alice", "email": "alice@example.com", "tags": ["vip"], "created_at": "2024-01-01"},
      {"id": 2, "name": "Bob", "email": "bob@example.com", "tags": ["regular"], "created_at": "2024-01-02"}
    ]
  }'
```

**Deliverable:** `/v1/analyze` endpoint works end-to-end.

---

### **WEEK 2: Storage & Ingest (Days 8–14)**

**Goal:** Data ingestion working; data partitioned and stored in both DBs.

#### **Day 8–9: Database Connectors**

```typescript
// src/storage/postgres.ts
import { Pool } from 'pg';

export class PostgresConnector {
  private pool: Pool;

  constructor(connectionString: string) {
    this.pool = new Pool({ connectionString });
  }

  async createTable(tableName: string, schema: JSONSchema): Promise<void> {
    const columns = this.schemaToDDL(schema);
    const sql = `CREATE TABLE IF NOT EXISTS ${tableName} (${columns})`;
    await this.pool.query(sql);
  }

  async insert(tableName: string, records: any[]): Promise<number> {
    const columns = Object.keys(records[0]);
    const placeholders = columns.map((_, i) => `$${i + 1}`).join(',');
    const sql = `INSERT INTO ${tableName} (${columns.join(',')}) VALUES (${placeholders})`;

    let inserted = 0;
    for (const record of records) {
      await this.pool.query(sql, Object.values(record));
      inserted++;
    }
    return inserted;
  }

  async query(sql: string, params?: any[]): Promise<any[]> {
    const result = await this.pool.query(sql, params);
    return result.rows;
  }

  private schemaToDDL(schema: JSONSchema): string {
    // Convert JSON Schema to PostgreSQL DDL
    const columns = [];
    for (const [field, props] of Object.entries(schema.properties || {})) {
      const type = this.mapType(props.type);
      columns.push(`${field} ${type}`);
    }
    columns.push('id SERIAL PRIMARY KEY');
    return columns.join(',');
  }

  private mapType(jsonType: string): string {
    const mapping = {
      string: 'VARCHAR(255)',
      number: 'NUMERIC',
      integer: 'INTEGER',
      boolean: 'BOOLEAN',
      'null': 'VARCHAR(255)',
    };
    return mapping[jsonType] || 'VARCHAR(255)';
  }

  async close(): Promise<void> {
    await this.pool.end();
  }
}
```

```typescript
// src/storage/mongodb.ts
import { MongoClient, Db } from 'mongodb';

export class MongoDBConnector {
  private client: MongoClient;
  private db: Db;

  async connect(uri: string, dbName: string): Promise<void> {
    this.client = new MongoClient(uri);
    await this.client.connect();
    this.db = this.client.db(dbName);
  }

  async insert(collectionName: string, documents: any[]): Promise<number> {
    const collection = this.db.collection(collectionName);
    const result = await collection.insertMany(documents);
    return result.insertedCount;
  }

  async query(collectionName: string, filter: any = {}): Promise<any[]> {
    const collection = this.db.collection(collectionName);
    return await collection.find(filter).toArray();
  }

  async close(): Promise<void> {
    await this.client.close();
  }
}
```

**Deliverable:** Both connectors can read/write to their respective DBs.

#### **Day 9–10: Partitioner Service**

```typescript
// src/ingest/partitioner.ts
export class DataPartitioner {
  partition(data: any[], recommendations: PartitionScore[]): Record<string, any[]> {
    const partitioned = {
      postgresql: [],
      mongodb: [],
      elasticsearch: [],
    };

    for (const record of data) {
      const pgRecord = {};
      const mongoRecord = {};
      const esRecord = {};

      for (const field in record) {
        const rec = recommendations.find(r => r.field === field);
        const destination = rec?.destination || 'mongodb';

        if (destination === 'postgresql') {
          pgRecord[field] = record[field];
        } else if (destination === 'mongodb') {
          mongoRecord[field] = record[field];
        } else if (destination === 'elasticsearch') {
          esRecord[field] = record[field];
        }
      }

      if (Object.keys(pgRecord).length > 0) partitioned.postgresql.push(pgRecord);
      if (Object.keys(mongoRecord).length > 0) partitioned.mongodb.push(mongoRecord);
      if (Object.keys(esRecord).length > 0) partitioned.elasticsearch.push(esRecord);
    }

    return partitioned;
  }
}
```

**Deliverable:** Data can be split into relational vs. document portions.

#### **Day 10–12: Ingest Endpoint**

```typescript
// src/api/handlers/ingest.ts
app.post('/v1/ingest', async (req, res) => {
  try {
    const { data, dataset_name } = req.body;

    // 1. Analyze
    const profile = profiler.profile(data);
    const recommendations = scorer.score(profile);

    // 2. Partition
    const partitioner = new DataPartitioner();
    const partitioned = partitioner.partition(data, recommendations);

    // 3. Store in Postgres
    if (partitioned.postgresql.length > 0) {
      const pgConnector = new PostgresConnector(process.env.PG_CONN_STRING);
      const tableName = `${dataset_name}_relational`;
      await pgConnector.createTable(tableName, profile.schema);
      await pgConnector.insert(tableName, partitioned.postgresql);
      await pgConnector.close();
    }

    // 4. Store in MongoDB
    if (partitioned.mongodb.length > 0) {
      const mongoConnector = new MongoDBConnector();
      await mongoConnector.connect(process.env.MONGO_URI, 'ploy_db');
      const collectionName = `${dataset_name}_documents`;
      await mongoConnector.insert(collectionName, partitioned.mongodb);
      await mongoConnector.close();
    }

    res.json({
      status: 'success',
      dataset_name,
      summary: {
        total_records: data.length,
        postgres_records: partitioned.postgresql.length,
        mongodb_records: partitioned.mongodb.length,
      },
      recommendations,
    });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});
```

**Deliverable:** `/v1/ingest` endpoint accepts data, analyzes, partitions, and stores.

#### **Day 12–14: Metadata Catalog**

Create simple in-memory catalog for MVP (upgrade to DB later).

```typescript
// src/catalog/metadata.ts
export interface SchemaMapping {
  dataset_name: string;
  entities: Record<string, {
    destination: string;
    fields: string[];
    record_count: number;
  }>;
  created_at: string;
}

export class MetadataCatalog {
  private catalog: Map<string, SchemaMapping> = new Map();

  register(mapping: SchemaMapping): void {
    this.catalog.set(mapping.dataset_name, mapping);
  }

  getMapping(dataset_name: string): SchemaMapping | undefined {
    return this.catalog.get(dataset_name);
  }

  getAllMappings(): SchemaMapping[] {
    return Array.from(this.catalog.values());
  }
}
```

**Deliverable:** Schema mappings persisted in-memory and loggable.

---

### **WEEK 3: Query Engine & Testing (Days 15–21)**

**Goal:** Basic query execution working; tests passing.

#### **Day 15–17: Query Router**

```typescript
// src/query/router.ts
export class QueryRouter {
  constructor(private catalog: MetadataCatalog) {}

  async route(query: string, dataset_name: string): Promise<any[]> {
    const mapping = this.catalog.getMapping(dataset_name);
    if (!mapping) {
      throw new Error(`Dataset ${dataset_name} not found`);
    }

    // Simple SQL parsing (MVP: support SELECT * FROM table WHERE conditions)
    const matches = query.match(/FROM\s+(\w+)/i);
    if (!matches) {
      throw new Error('Invalid query: must contain FROM clause');
    }

    const tableName = matches[1];
    const destination = this.getDestination(mapping, tableName);

    if (destination === 'postgresql') {
      return await this.executePostgres(query);
    } else if (destination === 'mongodb') {
      return await this.executeMongo(query, tableName);
    } else {
      throw new Error(`Unsupported destination: ${destination}`);
    }
  }

  private getDestination(mapping: SchemaMapping, tableName: string): string {
    const entity = Object.entries(mapping.entities).find(([name]) => name === tableName);
    return entity ? entity[1].destination : 'mongodb';
  }

  private async executePostgres(query: string): Promise<any[]> {
    const pg = new PostgresConnector(process.env.PG_CONN_STRING);
    const results = await pg.query(query);
    await pg.close();
    return results;
  }

  private async executeMongo(query: string, collectionName: string): Promise<any[]> {
    const mongo = new MongoDBConnector();
    await mongo.connect(process.env.MONGO_URI, 'ploy_db');
    const results = await mongo.query(collectionName);
    await mongo.close();
    return results;
  }
}
```

**Deliverable:** Can route and execute single-store queries.

#### **Day 17–19: Query Endpoint**

```typescript
// src/api/handlers/query.ts
app.post('/v1/query', async (req, res) => {
  try {
    const { query, dataset_name } = req.body;

    const router = new QueryRouter(catalog);
    const results = await router.route(query, dataset_name);

    res.json({
      status: 'success',
      query,
      results,
      row_count: results.length,
    });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});
```

**Deliverable:** `/v1/query` endpoint works for single-store queries.

#### **Day 19–21: Tests & Documentation**

```typescript
// tests/integration.test.ts
describe('End-to-End: Ingest + Query', () => {
  it('should partition and query data correctly', async () => {
    const testData = [
      { id: 1, name: 'Alice', email: 'alice@example.com', tags: ['vip'] },
      { id: 2, name: 'Bob', email: 'bob@example.com', tags: ['regular'] },
    ];

    // Ingest
    const ingestRes = await request(app)
      .post('/v1/ingest')
      .send({ dataset_name: 'test_users', data: testData });

    expect(ingestRes.status).toBe(200);
    expect(ingestRes.body.summary.total_records).toBe(2);

    // Query
    const queryRes = await request(app)
      .post('/v1/query')
      .send({
        dataset_name: 'test_users',
        query: 'SELECT * FROM test_users_relational'
      });

    expect(queryRes.status).toBe(200);
    expect(queryRes.body.results.length).toBeGreaterThan(0);
  });
});
```

Create `README.md` with:
- How to run locally (`docker-compose up` + `npm run dev`)
- API examples
- Project structure
- Next steps

**Deliverable:** Tests passing; documentation complete.

---

### **WEEK 4: Deployment & Polish (Days 22–28)**

**Goal:** Ship prototype; ready for beta testing.

#### **Day 22–24: Docker & Deployment**

```yaml
# docker-compose.yml
version: '3.8'

services:
  postgres:
    image: postgres:15
    environment:
      POSTGRES_USER: ploy
      POSTGRES_PASSWORD: password
      POSTGRES_DB: ploy_db
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

  mongodb:
    image: mongo:6
    environment:
      MONGO_INITDB_ROOT_USERNAME: ploy
      MONGO_INITDB_ROOT_PASSWORD: password
    ports:
      - "27017:27017"
    volumes:
      - mongo_data:/data/db

  redis:
    image: redis:7
    ports:
      - "6379:6379"

  api:
    build: .
    ports:
      - "3000:3000"
    environment:
      PG_CONN_STRING: postgres://ploy:password@postgres:5432/ploy_db
      MONGO_URI: mongodb://ploy:password@mongodb:27017/ploy_db
      REDIS_URL: redis://redis:6379
    depends_on:
      - postgres
      - mongodb
      - redis

volumes:
  postgres_data:
  mongo_data:
```

```dockerfile
# Dockerfile
FROM node:18-alpine

WORKDIR /app

COPY package*.json ./
RUN npm install

COPY . .
RUN npm run build

EXPOSE 3000

CMD ["npm", "run", "start"]
```

**Deliverable:** API containerized and ready to deploy.

#### **Day 24–26: Demo & Example Project**

Create `example.js` showing full workflow:

```javascript
// example.js
const axios = require('axios');

const API_URL = 'http://localhost:3000';

async function demo() {
  const sampleData = [
    { id: 1, name: 'Alice', email: 'alice@example.com', orders: [{ id: 101, total: 99.99 }], tags: ['premium'] },
    { id: 2, name: 'Bob', email: 'bob@example.com', orders: [{ id: 102, total: 49.99 }], tags: ['regular'] },
  ];

  // Step 1: Analyze
  console.log('📊 Analyzing data...');
  const analyzeRes = await axios.post(`${API_URL}/v1/analyze`, {
    dataset_name: 'users',
    data: sampleData,
  });
  console.log('✅ Recommendations:', analyzeRes.data.recommendations);

  // Step 2: Ingest
  console.log('\n📥 Ingesting data...');
  const ingestRes = await axios.post(`${API_URL}/v1/ingest`, {
    dataset_name: 'users',
    data: sampleData,
  });
  console.log('✅ Ingested:', ingestRes.data.summary);

  // Step 3: Query
  console.log('\n🔍 Querying data...');
  const queryRes = await axios.post(`${API_URL}/v1/query`, {
    dataset_name: 'users',
    query: 'SELECT * FROM users_relational',
  });
  console.log('✅ Results:', queryRes.data.results);
}

demo().catch(console.error);
```

**Deliverable:** Runnable example that shows full workflow.

#### **Day 26–28: Polish & Launch Readiness**

- [ ] README updated with screenshots/GIFs
- [ ] GitHub issues created for next phase (cross-store joins, materialization, multi-tenancy)
- [ ] Deployment instructions (AWS Lambda, Heroku, etc.)
- [ ] API documentation (Swagger/OpenAPI)
- [ ] Performance benchmarks (ingest speed, query latency)
- [ ] Known limitations documented

**Deliverable:** Clean repo, ready for beta testing.

---

## 🎯 Critical Success Factors (CSFs)

To finish on time, focus on these:

### **1. Scope Discipline (MOST IMPORTANT)**
- ✅ Single-store queries only (no cross-store joins)
- ✅ In-memory catalog (no DB persistence for metadata)
- ✅ Simple JSON schema inference (no complex type detection)
- ✅ No authentication, no rate limiting, no multi-tenancy
- ❌ Skip: Materialized views, Trino, advanced query optimization

### **2. Technology Choices**
- Use **existing libraries** (don't build from scratch)
  - `json-schema-inference` for schema detection
  - `sqlparse` for basic SQL parsing
  - `pg` + `mongodb` official drivers
- Skip custom DSLs; use SQL directly
- Use TypeScript for safety without overhead

### **3. Testing Strategy**
- Unit tests only for core logic (analyzer, partitioner)
- Integration tests for happy paths (E2E workflow)
- Don't test error cases exhaustively (MVP doesn't need 100% coverage)

### **4. Time Management**
- **Days 1–7:** Analyzer is critical; don't rush this
- **Days 8–14:** Storage/ingest should be straightforward; reuse standard patterns
- **Days 15–21:** Query engine is MVP-level simple
- **Days 22–28:** Polish shouldn't take >30% of time (if it does, you've over-engineered)

---

## 📋 Detailed Task Breakdown (Use This as Checklist)

```
WEEK 1: FOUNDATION & ANALYZER
├─ [ ] Day 1: GitHub repo, folder structure, Docker Compose
├─ [ ] Day 2: Node.js/TypeScript setup, initial commit
├─ [ ] Day 3: DataProfiler class (field analysis)
├─ [ ] Day 4: PartitionScorer class (scoring algorithm)
├─ [ ] Day 5: API Gateway (Express setup)
├─ [ ] Day 6: /v1/analyze endpoint
└─ [ ] Day 7: Test analyzer with sample data

WEEK 2: STORAGE & INGEST
├─ [ ] Day 8: PostgresConnector class
├─ [ ] Day 9: MongoDBConnector class
├─ [ ] Day 10: DataPartitioner class
├─ [ ] Day 11: /v1/ingest endpoint
├─ [ ] Day 12: MetadataCatalog class
├─ [ ] Day 13: Ingest + partition + store works end-to-end
└─ [ ] Day 14: Test with multiple datasets

WEEK 3: QUERY ENGINE & TESTING
├─ [ ] Day 15: QueryRouter class
├─ [ ] Day 16: /v1/query endpoint
├─ [ ] Day 17: Basic SQL parsing (SELECT * FROM table WHERE)
├─ [ ] Day 18: Unit tests for analyzer
├─ [ ] Day 19: Integration tests for ingest + query
├─ [ ] Day 20: Performance benchmarks
└─ [ ] Day 21: README, API docs, example.js

WEEK 4: DEPLOYMENT & POLISH
├─ [ ] Day 22: Dockerfile, docker-compose.yml
├─ [ ] Day 23: Deploy to local machine, test containerization
├─ [ ] Day 24: Create demo.js, example dataset
├─ [ ] Day 25: GitHub cleanup, issues/roadmap
├─ [ ] Day 26: Deployment instructions (Docker, Heroku)
├─ [ ] Day 27: Final testing, bug fixes
└─ [ ] Day 28: Release! Create GitHub Release tag
```

---

## ⏱️ Time Allocation (Per Developer)

Assuming **1 full-time developer** (40 hrs/week):

| Phase | Task | Hours | Days |
|-------|------|-------|------|
| **Week 1** | Analyzer (core) | 35 | 7 |
| **Week 2** | Storage + Ingest | 32 | 6 |
| **Week 3** | Query + Tests | 30 | 6 |
| **Week 4** | Deployment + Polish | 28 | 5 |
| **Buffer** | Bug fixes, refactoring | 12 | 2 |
| **TOTAL** | | 137 hrs | 26 days |

**With 2 developers:** Tasks can be parallelized (e.g., one on storage, one on query engine) → finish in 2 weeks instead of 4.

---

## 🚀 Deployment Options for Prototype

After Week 4, deploy to one of:

### **Option 1: Local (Docker Compose)**
```bash
git clone https://github.com/your-username/PLOYGLO-DB
cd PLOYGLO-DB
docker-compose up
# API running on http://localhost:3000
```

### **Option 2: Heroku**
```bash
heroku login
heroku create ploy-db-prototype
heroku addons:create heroku-postgresql:hobby-dev
heroku addons:create mongolab:sandbox
git push heroku main
```

### **Option 3: AWS (EC2 + RDS)**
- EC2 instance (t3.micro free tier)
- RDS PostgreSQL (micro free tier)
- MongoDB Atlas free tier
- Deploy code via GitHub Actions

**Recommendation for MVP:** Start with local Docker Compose; add Heroku later.

---

## 📊 Success Metrics (End of Week 4)

Check these to validate you're on track:

| Metric | Target | How to Measure |
|--------|--------|---|
| **Analyzer accuracy** | >80% correct partitioning | Manual review of 10 test datasets |
| **Ingest speed** | >1000 rows/sec | Time 10K row ingest |
| **Query latency** | <100ms for small queries | Measure SELECT * queries |
| **Code coverage** | >70% for core logic | `npm run test:coverage` |
| **API uptime** | 100% (local) | No crashes during testing |
| **Documentation** | Complete | README, API docs, example |

---

## ⚠️ Common Pitfalls & How to Avoid

| Pitfall | Impact | Prevention |
|---------|--------|-----------|
| **Over-engineering schema** | Delays Week 1 by 5+ days | Use JSON Schema inference library; don't build custom |
| **Complex SQL parser** | Blocks Week 3 | Use simple regex; support SELECT * only initially |
| **Trying to handle all data types** | Scope creep | Support: string, number, boolean, array, object only |
| **Multi-store joins in MVP** | Massive scope creep | Explicitly don't support this; plan for Week 5 |
| **Perfectionist testing** | Week 3 blows up | Test happy paths only; defer edge cases |
| **Premature optimization** | Wasted time | Single-threaded OK for MVP; optimize after beta |

---

## 🎬 Daily Standups (Suggested Format)

Keep a `DAILY_LOG.md` in your repo:

```markdown
# Daily Log

## Day 1 (Mon, Jan 1)
**Completed:**
- [x] Created GitHub repo
- [x] Set up Docker Compose (Postgres, MongoDB)
- [x] Node.js/TypeScript scaffolding

**Blocked:** None

**Tomorrow:** Start DataProfiler

---

## Day 2 (Tue, Jan 2)
**Completed:**
- [x] DataProfiler class 60% done
- [x] Unit tests for profiler

**Blocked:** Need to choose JSON Schema library

**Tomorrow:** Finish profiler, start scorer
```

This helps you track progress and identify blockers early.

---

## 🎯 Go/No-Go Checkpoints

If at any checkpoint you're behind, **cut scope**, don't extend timeline.

| Checkpoint | Target Date | Go/No-Go Criteria |
|-----------|-------------|--|
| **Analyzer MVP** | Day 7 | `/v1/analyze` works with 2 test datasets |
| **Ingest MVP** | Day 14 | `/v1/ingest` partitions and stores data correctly |
| **Query MVP** | Day 21 | `/v1/query` returns results for single-store queries |
| **Ready to Ship** | Day 28 | Everything containerized; no critical bugs; README complete |

If any go/no-go fails, cut features (e.g., drop Elasticsearch, drop complex scoring) rather than extend timeline.

---

## 📦 What "Done" Means

By end of Week 4, you have:

✅ **Code:** Clean, documented, tested, version-controlled
✅ **Infrastructure:** Docker-based, easy to run locally
✅ **Documentation:** README, API docs, examples
✅ **Tests:** Unit + integration tests, >70% coverage
✅ **Demo:** A script showing full workflow (analyze → ingest → query)
✅ **Issues:** Next features documented in GitHub Issues

You do **NOT** have:
❌ Multi-store queries
❌ Multi-tenancy
❌ Authentication
❌ Performance optimization
❌ Production SLA / monitoring

---

## 🚀 Post-MVP (Week 5+)

With a working prototype, your next priorities are:

**Week 5–6:**
- [ ] Cross-store joins (in-memory)
- [ ] Materialized views
- [ ] Multi-tenancy (API keys)

**Week 7–8:**
- [ ] Authentication + authorization
- [ ] Rate limiting
- [ ] Monitoring/observability

**Week 9–12:**
- [ ] Customer feedback loops
- [ ] Performance tuning
- [ ] Enterprise features (encryption, audit logs)

---

**This plan is aggressive but achievable with discipline. The key: scope discipline + daily progress tracking + early problem detection.**

**You've got this. 🚀**
