# PLOYGLO-DB: Quick Start Execution Guide

**Goal:** Ship working prototype in 4 weeks.

**Prerequisites:**
- Node.js 18+
- PostgreSQL 15+ (or Docker)
- MongoDB (or Docker)
- Git
- Basic TypeScript knowledge

---

## ⚡ TL;DR: Get Started in 5 Minutes

```bash
# 1. Clone/create repo
git clone <your-repo> && cd PLOYGLO-DB

# 2. Install dependencies
npm install

# 3. Start databases
docker-compose up -d

# 4. Run server
npm run dev

# 5. Test analyzer
curl -X POST http://localhost:3000/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "dataset_name": "test",
    "data": [
      {"id": 1, "name": "Alice", "email": "alice@example.com", "tags": ["vip"]}
    ]
  }'
```

---

## 📦 Initial Setup (Day 1)

### **Step 1: Create Project Skeleton**

```bash
# Initialize Node.js project
mkdir PLOYGLO-DB && cd PLOYGLO-DB
npm init -y
npm install express typescript ts-node @types/express @types/node dotenv

# Add development dependencies
npm install --save-dev jest @types/jest ts-jest @testing-library/node nodemon

# Create TypeScript config
cat > tsconfig.json << 'EOF'
{
  "compilerOptions": {
    "target": "ES2020",
    "module": "commonjs",
    "lib": ["ES2020"],
    "outDir": "./dist",
    "rootDir": "./src",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "forceConsistentCasingInFileNames": true,
    "resolveJsonModule": true
  },
  "include": ["src"],
  "exclude": ["node_modules", "tests"]
}
EOF

# Create folder structure
mkdir -p src/{api,analyzer,storage,catalog,config,utils}
mkdir -p tests
```

### **Step 2: Create docker-compose.yml**

```yaml
# docker-compose.yml
version: '3.8'

services:
  postgres:
    image: postgres:15-alpine
    container_name: ploy_postgres
    environment:
      POSTGRES_USER: ploy_user
      POSTGRES_PASSWORD: ploy_password
      POSTGRES_DB: ploy_db
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ploy_user -d ploy_db"]
      interval: 10s
      timeout: 5s
      retries: 5

  mongodb:
    image: mongo:6-alpine
    container_name: ploy_mongodb
    environment:
      MONGO_INITDB_ROOT_USERNAME: ploy_user
      MONGO_INITDB_ROOT_PASSWORD: ploy_password
    ports:
      - "27017:27017"
    volumes:
      - mongo_data:/data/db
    healthcheck:
      test: echo 'db.runCommand("ping").ok' | mongosh localhost:27017/test --quiet
      interval: 10s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    container_name: ploy_redis
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 5s
      retries: 5

volumes:
  postgres_data:
  mongo_data:
```

### **Step 3: Start Databases**

```bash
docker-compose up -d

# Verify databases are running
docker ps
# Should see: ploy_postgres, ploy_mongodb, ploy_redis

# Test connections
# Postgres
PGPASSWORD=ploy_password psql -h localhost -U ploy_user -d ploy_db -c "SELECT 1;"

# MongoDB
mongosh "mongodb://ploy_user:ploy_password@localhost:27017/ploy_db"
```

### **Step 4: Create .env**

```bash
cat > .env << 'EOF'
NODE_ENV=development
PORT=3000

# Database connections
PG_HOST=localhost
PG_PORT=5432
PG_USER=ploy_user
PG_PASSWORD=ploy_password
PG_DATABASE=ploy_db

MONGO_HOST=localhost
MONGO_PORT=27017
MONGO_USER=ploy_user
MONGO_PASSWORD=ploy_password
MONGO_DATABASE=ploy_db

REDIS_HOST=localhost
REDIS_PORT=6379

# Logging
LOG_LEVEL=info
EOF

# Create .env.example for repo
cp .env .env.example
```

### **Step 5: Create package.json scripts**

```json
{
  "scripts": {
    "dev": "nodemon --exec ts-node src/index.ts",
    "build": "tsc",
    "start": "node dist/index.js",
    "test": "jest",
    "test:watch": "jest --watch",
    "test:coverage": "jest --coverage",
    "lint": "tsc --noEmit"
  }
}
```

---

## 🔧 Week 1: Building the Analyzer (Days 1–7)

### **Install Required Libraries**

```bash
npm install json-schema-inference pg mongodb redis
npm install --save-dev @types/pg
```

### **Day 3: Create DataProfiler**

```typescript
// src/analyzer/types.ts
export interface FieldProfile {
  name: string;
  type: string; // 'string' | 'number' | 'boolean' | 'array' | 'object' | 'null'
  uniqueValues: number;
  nullCount: number;
  avgLength?: number;
  minValue?: number;
  maxValue?: number;
  hasFK?: boolean;
  isNested?: boolean;
  isArray?: boolean;
  cardinality: number;
}

export interface DataProfile {
  totalRecords: number;
  fields: FieldProfile[];
  nestingDepth: number;
  nullPercentages: Record<string, number>;
  estimatedSize: number;
}
```

```typescript
// src/analyzer/profiler.ts
export class DataProfiler {
  profile(data: any[]): DataProfile {
    if (!data || data.length === 0) {
      throw new Error('Data must be a non-empty array');
    }

    const sample = data.slice(0, Math.min(1000, data.length));

    return {
      totalRecords: data.length,
      fields: this.analyzeFields(sample),
      nestingDepth: this.computeNestingDepth(sample[0]),
      nullPercentages: this.computeNullPercentages(sample),
      estimatedSize: JSON.stringify(data).length,
    };
  }

  private analyzeFields(sample: any[]): FieldProfile[] {
    const firstRecord = sample[0];
    const fieldNames = Object.keys(firstRecord);

    return fieldNames.map(fieldName => {
      const values = sample.map(r => r[fieldName]);
      const uniqueValues = new Set(values.filter(v => v !== null)).size;
      const nullCount = values.filter(v => v === null).length;

      return {
        name: fieldName,
        type: this.inferType(values[0]),
        uniqueValues,
        nullCount,
        cardinality: uniqueValues / sample.length,
        hasFK: fieldName.includes('_id') || fieldName.includes('id'),
        isNested: typeof values[0] === 'object' && values[0] !== null && !Array.isArray(values[0]),
        isArray: Array.isArray(values[0]),
        avgLength: typeof values[0] === 'string' ? values.filter(v => typeof v === 'string').reduce((a, b) => a + b.length, 0) / values.length : undefined,
        minValue: typeof values[0] === 'number' ? Math.min(...values.filter(v => typeof v === 'number')) : undefined,
        maxValue: typeof values[0] === 'number' ? Math.max(...values.filter(v => typeof v === 'number')) : undefined,
      };
    });
  }

  private inferType(value: any): string {
    if (value === null) return 'null';
    if (Array.isArray(value)) return 'array';
    if (typeof value === 'object') return 'object';
    return typeof value;
  }

  private computeNestingDepth(obj: any, depth = 0): number {
    if (!obj || typeof obj !== 'object') return depth;
    const childDepths = Object.values(obj).map(v => this.computeNestingDepth(v, depth + 1));
    return Math.max(depth, ...childDepths);
  }

  private computeNullPercentages(sample: any[]): Record<string, number> {
    const firstRecord = sample[0];
    const fieldNames = Object.keys(firstRecord);
    const result: Record<string, number> = {};

    for (const field of fieldNames) {
      const nullCount = sample.filter(r => r[field] === null).length;
      result[field] = nullCount / sample.length;
    }

    return result;
  }
}
```

### **Day 4: Create PartitionScorer**

```typescript
// src/analyzer/scorer.ts
export interface PartitionScore {
  field: string;
  destination: 'postgresql' | 'mongodb' | 'elasticsearch';
  scoreRelational: number;
  scoreNosql: number;
  scoreSearch: number;
  confidence: number;
  reasoning: string[];
}

export class PartitionScorer {
  private readonly RELATIONAL_THRESHOLD = 0.5;

  score(profile: DataProfile): PartitionScore[] {
    return profile.fields.map(field => {
      const relScore = this.scoreRelational(field, profile);
      const nosqlScore = this.scoreNosql(field, profile);
      const searchScore = this.scoreSearch(field, profile);

      const destination = this.decide(relScore, nosqlScore, searchScore);
      const maxScore = Math.max(relScore, nosqlScore, searchScore);

      return {
        field: field.name,
        destination,
        scoreRelational: relScore,
        scoreNosql: nosqlScore,
        scoreSearch: searchScore,
        confidence: Math.min(1, maxScore / 10),
        reasoning: this.explain(field, relScore, nosqlScore, searchScore),
      };
    });
  }

  private scoreRelational(field: FieldProfile, profile: DataProfile): number {
    let score = 0;

    // Foreign key indicator
    if (field.hasFK) score += 2;

    // High uniqueness suggests primary/unique key
    if (field.cardinality > 0.8) score += 1;

    // Stable types
    if (field.type === 'number' || field.type === 'string' || field.type === 'boolean') {
      score += 1;
    }

    // Few nulls = required field
    if (field.nullCount < profile.totalRecords * 0.1) score += 0.5;

    return score;
  }

  private scoreNosql(field: FieldProfile, profile: DataProfile): number {
    let score = 0;

    // Nested or array data
    if (field.isNested) score += 2;
    if (field.isArray) score += 2;

    // High null percentage = optional field
    if (field.nullCount > profile.totalRecords * 0.3) score += 1;

    // Variable schema (deep nesting)
    if (profile.nestingDepth > 2) score += 1;

    return score;
  }

  private scoreSearch(field: FieldProfile, profile: DataProfile): number {
    // High-cardinality strings are good for search
    if (field.type === 'string' && field.cardinality > 0.7 && field.avgLength && field.avgLength > 10) {
      return 3;
    }
    return 0;
  }

  private decide(rel: number, nosql: number, search: number): 'postgresql' | 'mongodb' | 'elasticsearch' {
    const max = Math.max(rel, nosql, search);

    if (search === max && search > 2) return 'elasticsearch';
    if (rel > nosql && rel > 2) return 'postgresql';
    return 'mongodb';
  }

  private explain(field: FieldProfile, rel: number, nosql: number, search: number): string[] {
    const reasons = [];

    if (field.hasFK) reasons.push('FK-like naming (contains _id or id)');
    if (field.cardinality > 0.8) reasons.push('High uniqueness suggests key field');
    if (field.isNested) reasons.push('Contains nested objects');
    if (field.isArray) reasons.push('Array/list field');
    if (field.nullCount > field.cardinality * 100) reasons.push('Optional field (many nulls)');

    return reasons.length > 0 ? reasons : ['Default partitioning'];
  }
}
```

### **Day 5–6: Create API Gateway & /v1/analyze Endpoint**

```typescript
// src/api/gateway.ts
import express, { Express, Request, Response } from 'express';
import { DataProfiler } from '../analyzer/profiler';
import { PartitionScorer } from '../analyzer/scorer';

export class APIGateway {
  private app: Express;
  private profiler: DataProfiler;
  private scorer: PartitionScorer;

  constructor() {
    this.app = express();
    this.profiler = new DataProfiler();
    this.scorer = new PartitionScorer();
    this.setupMiddleware();
    this.setupRoutes();
  }

  private setupMiddleware(): void {
    this.app.use(express.json({ limit: '10mb' }));
    this.app.use(this.logging);
    this.app.use(this.errorHandler);
  }

  private setupRoutes(): void {
    this.app.get('/health', (req, res) => {
      res.json({ status: 'ok', timestamp: new Date().toISOString() });
    });

    this.app.post('/v1/analyze', this.handleAnalyze.bind(this));
  }

  private async handleAnalyze(req: Request, res: Response): Promise<void> {
    try {
      const { data, dataset_name } = req.body;

      // Validation
      if (!Array.isArray(data) || data.length === 0) {
        res.status(400).json({ error: 'Data must be a non-empty array' });
        return;
      }

      if (!dataset_name || typeof dataset_name !== 'string') {
        res.status(400).json({ error: 'dataset_name is required and must be a string' });
        return;
      }

      // Profile
      const profile = this.profiler.profile(data);

      // Score
      const recommendations = this.scorer.score(profile);

      // Respond
      res.json({
        dataset_name,
        total_records: data.length,
        estimated_size_bytes: profile.estimatedSize,
        nesting_depth: profile.nestingDepth,
        fields_count: profile.fields.length,
        recommendations,
        execution_time_ms: Date.now(),
      });
    } catch (error: any) {
      res.status(500).json({ error: error.message });
    }
  }

  private logging(req: Request, res: Response, next: any): void {
    const start = Date.now();
    res.on('finish', () => {
      const duration = Date.now() - start;
      console.log(`[${new Date().toISOString()}] ${req.method} ${req.path} ${res.statusCode} ${duration}ms`);
    });
    next();
  }

  private errorHandler(err: any, req: Request, res: Response, next: any): void {
    console.error('[ERROR]', err);
    res.status(500).json({ error: 'Internal server error' });
  }

  start(port: number): void {
    this.app.listen(port, () => {
      console.log(`🚀 API running on http://localhost:${port}`);
    });
  }
}
```

```typescript
// src/index.ts
import { APIGateway } from './api/gateway';

const PORT = parseInt(process.env.PORT || '3000', 10);
const gateway = new APIGateway();
gateway.start(PORT);
```

### **Day 7: Test**

```bash
npm run dev

# In another terminal
curl -X POST http://localhost:3000/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "dataset_name": "users",
    "data": [
      {
        "id": 1,
        "name": "Alice",
        "email": "alice@example.com",
        "orders": [{"id": 101, "total": 99.99}],
        "tags": ["premium", "vip"]
      },
      {
        "id": 2,
        "name": "Bob",
        "email": "bob@example.com",
        "orders": [{"id": 102, "total": 49.99}],
        "tags": ["regular"]
      }
    ]
  }'

# Expected: Recommendations suggesting:
# - id, name, email → postgresql (structured, key-like)
# - orders, tags → mongodb (nested, arrays)
```

---

## 💾 Week 2: Storage & Ingest (Days 8–14)

### **Install DB Drivers**

```bash
npm install pg mongodb
npm install --save-dev @types/mongodb
```

### **Day 8–9: Database Connectors**

```typescript
// src/storage/postgres.ts
import { Pool, PoolClient } from 'pg';

export class PostgresConnector {
  private pool: Pool;

  constructor(connectionString: string) {
    this.pool = new Pool({ connectionString });
  }

  async createTable(tableName: string, fields: Record<string, string>): Promise<void> {
    const columns = Object.entries(fields)
      .map(([name, type]) => `${name} ${type}`)
      .join(', ');

    const sql = `
      CREATE TABLE IF NOT EXISTS ${tableName} (
        id SERIAL PRIMARY KEY,
        ${columns},
        created_at TIMESTAMP DEFAULT NOW()
      )
    `;

    await this.pool.query(sql);
    console.log(`✅ Created table: ${tableName}`);
  }

  async insert(tableName: string, records: any[]): Promise<number> {
    if (records.length === 0) return 0;

    const columns = Object.keys(records[0]);
    const placeholders = records.map((_, i) => `(${columns.map((_, j) => `$${i * columns.length + j + 1}`).join(',')})`).join(',');
    const values = records.flatMap(r => columns.map(c => r[c]));

    const sql = `INSERT INTO ${tableName} (${columns.join(',')}) VALUES ${placeholders}`;

    try {
      const result = await this.pool.query(sql, values);
      console.log(`✅ Inserted ${result.rowCount} records into ${tableName}`);
      return result.rowCount || 0;
    } catch (error: any) {
      console.error(`Error inserting into ${tableName}:`, error);
      throw error;
    }
  }

  async query(sql: string, params?: any[]): Promise<any[]> {
    const result = await this.pool.query(sql, params);
    return result.rows;
  }

  async close(): Promise<void> {
    await this.pool.end();
  }
}
```

```typescript
// src/storage/mongodb.ts
import { MongoClient, Db, Collection } from 'mongodb';

export class MongoDBConnector {
  private client: MongoClient;
  private db: Db | null = null;

  constructor(uri: string) {
    this.client = new MongoClient(uri);
  }

  async connect(dbName: string): Promise<void> {
    await this.client.connect();
    this.db = this.client.db(dbName);
    console.log(`✅ Connected to MongoDB: ${dbName}`);
  }

  async insert(collectionName: string, documents: any[]): Promise<number> {
    if (!this.db) throw new Error('Not connected to database');
    if (documents.length === 0) return 0;

    const collection = this.db.collection(collectionName);
    const result = await collection.insertMany(documents);
    console.log(`✅ Inserted ${result.insertedCount} documents into ${collectionName}`);
    return result.insertedCount;
  }

  async query(collectionName: string, filter: any = {}): Promise<any[]> {
    if (!this.db) throw new Error('Not connected to database');
    const collection = this.db.collection(collectionName);
    return await collection.find(filter).toArray();
  }

  async close(): Promise<void> {
    await this.client.close();
    console.log('✅ Disconnected from MongoDB');
  }
}
```

### **Day 10–11: Partitioner & Ingest**

```typescript
// src/ingest/partitioner.ts
import { PartitionScore } from '../analyzer/scorer';

export class DataPartitioner {
  partition(data: any[], recommendations: PartitionScore[]): Record<string, any[]> {
    const partitioned: Record<string, any[]> = {
      postgresql: [],
      mongodb: [],
      elasticsearch: [],
    };

    for (const record of data) {
      const pgRecord: any = {};
      const mongoRecord: any = {};
      const esRecord: any = {};

      for (const field in record) {
        const rec = recommendations.find(r => r.field === field);
        const dest = rec?.destination || 'mongodb';

        const value = record[field];

        if (dest === 'postgresql') {
          pgRecord[field] = value;
        } else if (dest === 'mongodb') {
          mongoRecord[field] = value;
        } else if (dest === 'elasticsearch') {
          esRecord[field] = value;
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

```typescript
// Add to src/api/gateway.ts
import { DataPartitioner } from '../ingest/partitioner';
import { PostgresConnector } from '../storage/postgres';
import { MongoDBConnector } from '../storage/mongodb';

export class APIGateway {
  // ... existing code ...

  private async handleIngest(req: Request, res: Response): Promise<void> {
    try {
      const { data, dataset_name } = req.body;

      if (!Array.isArray(data) || data.length === 0) {
        res.status(400).json({ error: 'Data must be a non-empty array' });
        return;
      }

      // Profile & score
      const profile = this.profiler.profile(data);
      const recommendations = this.scorer.score(profile);

      // Partition
      const partitioner = new DataPartitioner();
      const partitioned = partitioner.partition(data, recommendations);

      let pgInserted = 0;
      let mongoInserted = 0;

      // Store in Postgres
      if (partitioned.postgresql.length > 0) {
        const pgConnStr = `postgresql://${process.env.PG_USER}:${process.env.PG_PASSWORD}@${process.env.PG_HOST}:${process.env.PG_PORT}/${process.env.PG_DATABASE}`;
        const pg = new PostgresConnector(pgConnStr);
        const tableName = `${dataset_name}_relational`;
        const fields = Object.keys(partitioned.postgresql[0]).reduce((acc, field) => ({...acc, [field]: 'TEXT'}), {});
        await pg.createTable(tableName, fields);
        pgInserted = await pg.insert(tableName, partitioned.postgresql);
        await pg.close();
      }

      // Store in MongoDB
      if (partitioned.mongodb.length > 0) {
        const mongoUri = `mongodb://${process.env.MONGO_USER}:${process.env.MONGO_PASSWORD}@${process.env.MONGO_HOST}:${process.env.MONGO_PORT}`;
        const mongo = new MongoDBConnector(mongoUri);
        await mongo.connect(process.env.MONGO_DATABASE || 'ploy_db');
        const collectionName = `${dataset_name}_documents`;
        mongoInserted = await mongo.insert(collectionName, partitioned.mongodb);
        await mongo.close();
      }

      res.json({
        status: 'success',
        dataset_name,
        summary: {
          total_records: data.length,
          postgres_records: pgInserted,
          mongodb_records: mongoInserted,
          elasticsearch_records: partitioned.elasticsearch.length,
        },
        recommendations,
      });
    } catch (error: any) {
      res.status(500).json({ error: error.message });
    }
  }

  private setupRoutes(): void {
    // ... existing routes ...
    this.app.post('/v1/ingest', this.handleIngest.bind(this));
  }
}
```

### **Test Ingest**

```bash
npm run dev

# In another terminal
curl -X POST http://localhost:3000/v1/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "dataset_name": "test_users",
    "data": [
      {
        "id": 1,
        "name": "Alice",
        "email": "alice@example.com",
        "orders": [{"id": 101, "total": 99.99}],
        "tags": ["vip"]
      }
    ]
  }'

# Verify data in databases
# Postgres
PGPASSWORD=ploy_password psql -h localhost -U ploy_user -d ploy_db -c "SELECT * FROM test_users_relational;"

# MongoDB
mongosh "mongodb://ploy_user:ploy_password@localhost:27017/ploy_db" --eval "db.test_users_documents.find()"
```

---

## 🔍 Week 3: Query Engine (Days 15–21)

### **Day 15–17: Query Router**

```typescript
// src/query/router.ts
import { MetadataCatalog } from '../catalog/metadata';
import { PostgresConnector } from '../storage/postgres';
import { MongoDBConnector } from '../storage/mongodb';

export class QueryRouter {
  constructor(private catalog: MetadataCatalog) {}

  async route(query: string, dataset_name: string): Promise<any[]> {
    // Extract table name from SQL
    const tableMatch = query.match(/FROM\s+(\w+)/i);
    if (!tableMatch) {
      throw new Error('Query must contain FROM clause');
    }

    const tableName = tableMatch[1];
    const mapping = this.catalog.getMapping(dataset_name);
    if (!mapping) {
      throw new Error(`Dataset ${dataset_name} not found`);
    }

    // Determine destination
    let destination = 'mongodb';
    if (tableName.includes('relational')) {
      destination = 'postgresql';
    }

    console.log(`📍 Routing to: ${destination}`);

    if (destination === 'postgresql') {
      return await this.queryPostgres(query);
    } else {
      return await this.queryMongo(tableName);
    }
  }

  private async queryPostgres(sql: string): Promise<any[]> {
    const pgConnStr = `postgresql://${process.env.PG_USER}:${process.env.PG_PASSWORD}@${process.env.PG_HOST}:${process.env.PG_PORT}/${process.env.PG_DATABASE}`;
    const pg = new PostgresConnector(pgConnStr);
    const results = await pg.query(sql);
    await pg.close();
    return results;
  }

  private async queryMongo(collectionName: string): Promise<any[]> {
    const mongoUri = `mongodb://${process.env.MONGO_USER}:${process.env.MONGO_PASSWORD}@${process.env.MONGO_HOST}:${process.env.MONGO_PORT}`;
    const mongo = new MongoDBConnector(mongoUri);
    await mongo.connect(process.env.MONGO_DATABASE || 'ploy_db');
    const results = await mongo.query(collectionName);
    await mongo.close();
    return results;
  }
}
```

### **Add /v1/query endpoint to gateway**

```typescript
// In src/api/gateway.ts
private async handleQuery(req: Request, res: Response): Promise<void> {
  try {
    const { query, dataset_name } = req.body;

    if (!query || !dataset_name) {
      res.status(400).json({ error: 'query and dataset_name are required' });
      return;
    }

    const router = new QueryRouter(this.catalog);
    const results = await router.route(query, dataset_name);

    res.json({
      status: 'success',
      query,
      results,
      row_count: results.length,
    });
  } catch (error: any) {
    res.status(500).json({ error: error.message });
  }
}

// Add to setupRoutes()
this.app.post('/v1/query', this.handleQuery.bind(this));
```

### **Test Query**

```bash
curl -X POST http://localhost:3000/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "dataset_name": "test_users",
    "query": "SELECT * FROM test_users_relational"
  }'
```

---

## 🧪 Writing Tests (Day 18–20)

```typescript
// tests/analyzer.test.ts
import { DataProfiler } from '../src/analyzer/profiler';
import { PartitionScorer } from '../src/analyzer/scorer';

describe('DataProfiler', () => {
  it('should profile simple data', () => {
    const profiler = new DataProfiler();
    const data = [
      { id: 1, name: 'Alice', email: 'alice@example.com' },
      { id: 2, name: 'Bob', email: 'bob@example.com' },
    ];

    const profile = profiler.profile(data);

    expect(profile.totalRecords).toBe(2);
    expect(profile.fields.length).toBe(3);
    expect(profile.fields[0].name).toBe('id');
  });

  it('should detect nested fields', () => {
    const profiler = new DataProfiler();
    const data = [
      { id: 1, user: { name: 'Alice', email: 'alice@example.com' } },
    ];

    const profile = profiler.profile(data);
    const userField = profile.fields.find(f => f.name === 'user');

    expect(userField?.isNested).toBe(true);
  });
});

describe('PartitionScorer', () => {
  it('should recommend postgresql for structured data', () => {
    const profiler = new DataProfiler();
    const scorer = new PartitionScorer();

    const data = [
      { id: 1, user_id: 10, name: 'Alice', email: 'alice@example.com' },
      { id: 2, user_id: 20, name: 'Bob', email: 'bob@example.com' },
    ];

    const profile = profiler.profile(data);
    const scores = scorer.score(profile);

    const idScore = scores.find(s => s.field === 'id');
    expect(idScore?.destination).toBe('postgresql');
  });

  it('should recommend mongodb for nested data', () => {
    const profiler = new DataProfiler();
    const scorer = new PartitionScorer();

    const data = [
      { id: 1, metadata: { tags: ['vip', 'active'], score: 95 } },
    ];

    const profile = profiler.profile(data);
    const scores = scorer.score(profile);

    const metadataScore = scores.find(s => s.field === 'metadata');
    expect(metadataScore?.destination).toBe('mongodb');
  });
});
```

```bash
npm run test
npm run test:coverage  # Check coverage
```

---

## 📝 Documentation (Day 21)

```markdown
# PLOYGLO-DB Prototype

## Quick Start

```bash
docker-compose up -d
npm install
npm run dev
```

## API Endpoints

### POST /v1/analyze
Analyze data and get partitioning recommendations.

**Request:**
```json
{
  "dataset_name": "users",
  "data": [...]
}
```

**Response:**
```json
{
  "recommendations": [...],
  "total_records": 2,
  "nesting_depth": 2
}
```

### POST /v1/ingest
Ingest and partition data.

**Request:**
```json
{
  "dataset_name": "users",
  "data": [...]
}
```

### POST /v1/query
Execute query across stores.

**Request:**
```json
{
  "dataset_name": "users",
  "query": "SELECT * FROM users_relational"
}
```

## Project Structure

```
src/
├── api/          # Express gateway
├── analyzer/     # Profiler + Scorer
├── storage/      # DB connectors
├── ingest/       # Partitioner
├── catalog/      # Metadata
└── query/        # Router
```

## Next Steps

- [ ] Cross-store joins (Week 5)
- [ ] Multi-tenancy (Week 6)
- [ ] Materialized views (Week 7)
```

---

## 🚀 Week 4: Deployment (Days 22–28)

### **Create Dockerfile**

```dockerfile
FROM node:18-alpine

WORKDIR /app

# Install dependencies
COPY package*.json ./
RUN npm install

# Copy source
COPY src ./src
COPY tsconfig.json ./

# Build
RUN npm run build

# Expose port
EXPOSE 3000

# Start
CMD ["npm", "start"]
```

### **Build & Deploy**

```bash
# Local
docker build -t ploy-db:latest .
docker run -p 3000:3000 --env-file .env ploy-db:latest

# Heroku (optional)
heroku login
heroku create ploy-db-prototype
git push heroku main
```

---

## ✅ Final Checklist (End of Week 4)

- [ ] API Gateway works
- [ ] Analyzer produces recommendations
- [ ] Ingest partitions and stores data
- [ ] Query router executes single-store queries
- [ ] Tests pass (>70% coverage)
- [ ] Docker image builds
- [ ] Documentation complete
- [ ] GitHub repo clean
- [ ] Demo script works
- [ ] README has quick start

---

**You're ready to ship! 🚀**
