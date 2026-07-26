# PLOYGLO-DB: Multi-Database Management Guide

**Core Question:** How does the system know which data is in which database and how to query across them?

---

## 🏗️ High-Level Overview

```
User Uploads Data
        ↓
┌──────────────────────────────────────┐
│  ANALYZER: Profile & Score Data      │
│  (Which DB is optimal for each field?)
└──────────────────────────────────────┘
        ↓
┌──────────────────────────────────────┐
│ PARTITIONER: Split Data              │
│ Field A → PostgreSQL                 │
│ Field B → MongoDB                    │
│ Field C → Elasticsearch              │
└──────────────────────────────────────┘
        ↓
┌──────────────────────────────────────┐
│ STORAGE LAYER: Write to Each DB      │
│ ┌─────────────┐ ┌────────────┐       │
│ │ PostgreSQL  │ │  MongoDB   │       │
│ │ (Field A)   │ │ (Field B)  │       │
│ └─────────────┘ └────────────┘       │
└──────────────────────────────────────┘
        ↓
┌──────────────────────────────────────┐
│ METADATA CATALOG: Track Everything   │
│ "users.id → PostgreSQL"              │
│ "users.tags → MongoDB"               │
│ "orders → PostgreSQL"                │
└──────────────────────────────────────┘
        ↓
User Queries Data
        ↓
┌──────────────────────────────────────┐
│ QUERY ROUTER: Where is this data?    │
│ (Look up in catalog)                 │
└──────────────────────────────────────┘
        ↓
┌──────────────────────────────────────┐
│ FETCH & MERGE: Get from correct DB(s)│
│ Execute on Postgres, MongoDB, ES     │
│ Combine results                      │
└──────────────────────────────────────┘
        ↓
Results to User
```

---

## 🗂️ The Metadata Catalog (The Brain)

The **Metadata Catalog** is the most important component. It's like a "map" that tells you where every piece of data lives.

### **What Does It Track?**

```typescript
// Metadata Catalog Structure

interface SchemaMapping {
  dataset_name: string;           // "users", "orders", etc.
  creation_date: string;
  entities: {
    [entityName: string]: {
      destination: string;         // "postgresql", "mongodb", "elasticsearch"
      fields: {
        [fieldName: string]: {
          data_type: string;        // "string", "number", "array", etc.
          destination: string;      // Which DB has this field
          nullable: boolean;
          is_key: boolean;
        }
      }
      record_count: number;
      size_bytes: number;
    }
  }
}

// EXAMPLE:
{
  dataset_name: "users",
  entities: {
    users: {
      destination: "postgresql",
      fields: {
        id: { data_type: "integer", destination: "postgresql", is_key: true },
        name: { data_type: "string", destination: "postgresql" },
        email: { data_type: "string", destination: "postgresql" },
        tags: { data_type: "array", destination: "mongodb" },
        metadata: { data_type: "object", destination: "mongodb" }
      },
      record_count: 1000,
      size_bytes: 256000
    }
  }
}
```

### **Where Is the Catalog Stored?**

```
┌─────────────────────────────────────┐
│   CATALOG STORAGE OPTIONS           │
├─────────────────────────────────────┤
│ Option 1: In-Memory (MVP)           │
│ ├─ Speed: ⚡ Very Fast              │
│ ├─ Persistence: ❌ Lost on restart   │
│ ├─ Use: Development, testing        │
│                                      │
│ Option 2: PostgreSQL Table (Prod)   │
│ ├─ Speed: ⚡ Fast                    │
│ ├─ Persistence: ✅ Durable          │
│ ├─ Use: Production                  │
│                                      │
│ Option 3: Redis Cache (Optional)    │
│ ├─ Speed: ⚡⚡ Fastest               │
│ ├─ Persistence: ✅ Durable          │
│ ├─ Use: High-traffic systems        │
└─────────────────────────────────────┘
```

### **Catalog in PostgreSQL (Production)**

```sql
-- Table to store schema mappings
CREATE TABLE schema_catalog (
    id UUID PRIMARY KEY,
    tenant_id UUID NOT NULL,
    dataset_name VARCHAR(255) NOT NULL,
    entity_name VARCHAR(255) NOT NULL,

    -- Full mapping as JSON
    mapping JSONB NOT NULL,  -- Stores the entire SchemaMapping

    -- Quick lookup fields
    destination_db VARCHAR(50),  -- 'postgresql', 'mongodb', 'elasticsearch'
    record_count BIGINT,
    estimated_size_bytes BIGINT,

    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),

    UNIQUE(tenant_id, dataset_name, entity_name),
    INDEX idx_tenant_dataset (tenant_id, dataset_name)
);

-- Example row:
-- id: uuid-123
-- tenant_id: tenant-abc
-- dataset_name: "users"
-- entity_name: "users"
-- destination_db: "postgresql"
-- mapping: { "fields": {...}, "record_count": 1000 }
-- record_count: 1000
-- created_at: 2024-01-15 10:30:00
```

---

## 📍 How Data Gets Distributed (Step by Step)

### **Step 1: User Uploads Data**

```json
POST /v1/ingest
{
  "dataset_name": "ecommerce",
  "data": [
    {
      "order_id": 1,
      "user_id": 100,
      "user_name": "Alice",
      "items": [
        { "product_id": 101, "quantity": 2, "price": 29.99 }
      ],
      "shipping": {
        "address": "123 Main St",
        "city": "NYC",
        "zip": "10001"
      },
      "status": "delivered",
      "tags": ["urgent", "vip"],
      "notes": "Customer requested expedited shipping"
    }
  ]
}
```

### **Step 2: Analyzer Profiles Data**

```typescript
// src/analyzer/profiler.ts

const profile = profiler.profile(data);

// Output:
{
  totalRecords: 1,
  fields: [
    { name: "order_id", type: "number", cardinality: 1.0, hasFK: true },
    { name: "user_id", type: "number", cardinality: 1.0, hasFK: true },
    { name: "user_name", type: "string", cardinality: 1.0 },
    { name: "items", type: "array", cardinality: 1.0, isArray: true },
    { name: "shipping", type: "object", cardinality: 1.0, isNested: true },
    { name: "status", type: "string", cardinality: 0.1 },
    { name: "tags", type: "array", cardinality: 0.3, isArray: true },
    { name: "notes", type: "string", cardinality: 1.0, avgLength: 150 }
  ],
  nestingDepth: 3,
  ...
}
```

### **Step 3: Scorer Recommends Distribution**

```typescript
// src/analyzer/scorer.ts

const recommendations = scorer.score(profile);

// Output:
[
  {
    field: "order_id",
    destination: "postgresql",
    scoreRelational: 8.0,
    scoring: "High FK indicator + numeric key field",
    confidence: 0.95
  },
  {
    field: "user_id",
    destination: "postgresql",
    scoreRelational: 8.0,
    scoring: "FK to users table",
    confidence: 0.95
  },
  {
    field: "user_name",
    destination: "postgresql",
    scoreRelational: 6.0,
    scoring: "Stable string field, likely join target",
    confidence: 0.85
  },
  {
    field: "items",
    destination: "mongodb",
    scoreNosql: 8.0,
    scoring: "Array of objects, nested structure",
    confidence: 0.9
  },
  {
    field: "shipping",
    destination: "mongodb",
    scoreNosql: 8.5,
    scoring: "Nested object, variable schema",
    confidence: 0.95
  },
  {
    field: "status",
    destination: "postgresql",
    scoreRelational: 5.0,
    scoring: "Enum-like string, low cardinality",
    confidence: 0.8
  },
  {
    field: "tags",
    destination: "mongodb",
    scoreNosql: 7.5,
    scoring: "Array field, flexible schema",
    confidence: 0.9
  },
  {
    field: "notes",
    destination: "elasticsearch",
    scoreSearch: 3.0,
    scoring: "Long string, full-text search use case",
    confidence: 0.85
  }
]
```

### **Step 4: Partitioner Splits Data**

```typescript
// src/ingest/partitioner.ts

const partitioned = partitioner.partition(data, recommendations);

// Output:
{
  postgresql: [
    {
      order_id: 1,
      user_id: 100,
      user_name: "Alice",
      status: "delivered"
      // Other relational fields
    }
  ],

  mongodb: [
    {
      order_id: 1,  // Keep as link back to relational
      items: [
        { product_id: 101, quantity: 2, price: 29.99 }
      ],
      shipping: {
        address: "123 Main St",
        city: "NYC",
        zip: "10001"
      },
      tags: ["urgent", "vip"]
    }
  ],

  elasticsearch: [
    {
      order_id: 1,  // Link field
      notes: "Customer requested expedited shipping",
      timestamp: "2024-01-15T10:30:00Z"
    }
  ]
}
```

### **Step 5: Storage Layer Writes to Each DB**

```typescript
// PostgreSQL (Relational)
INSERT INTO ecommerce_relational
(order_id, user_id, user_name, status, created_at)
VALUES (1, 100, 'Alice', 'delivered', NOW());

// MongoDB (Document)
db.ecommerce_documents.insertOne({
  order_id: 1,
  items: [...],
  shipping: {...},
  tags: [...]
});

// Elasticsearch (Search)
POST /ecommerce_search/_doc/
{
  order_id: 1,
  notes: "Customer requested expedited shipping",
  timestamp: "2024-01-15T10:30:00Z"
}
```

### **Step 6: Catalog Records Everything**

```typescript
// Record in metadata catalog

catalog.register({
  dataset_name: "ecommerce",
  entities: {
    orders: {
      destination: "postgresql",  // Primary store
      fields: {
        order_id: { destination: "postgresql", data_type: "integer" },
        user_id: { destination: "postgresql", data_type: "integer" },
        user_name: { destination: "postgresql", data_type: "string" },
        items: { destination: "mongodb", data_type: "array" },
        shipping: { destination: "mongodb", data_type: "object" },
        status: { destination: "postgresql", data_type: "string" },
        tags: { destination: "mongodb", data_type: "array" },
        notes: { destination: "elasticsearch", data_type: "string" }
      },
      record_count: 1,
      size_bytes: 2048
    }
  },
  created_at: "2024-01-15T10:30:00Z"
});

// Now the system KNOWS where everything is!
```

---

## 🔍 How Queries Are Routed (The Smart Part)

When a user executes a query, the system needs to figure out:
1. Where is this data?
2. Which DB(s) should I query?
3. How do I get all the pieces back together?

### **Example Query 1: Single-Store (Easy)**

```sql
SELECT order_id, user_name, status
FROM ecommerce_orders
WHERE status = 'delivered'
```

**Router Logic:**
```typescript
// src/query/router.ts

async function route(query: string, dataset_name: string) {
  // 1. Extract table name from query
  const table = extractTableName(query);  // "ecommerce_orders"

  // 2. Look up in catalog
  const mapping = catalog.getMapping(dataset_name);

  // 3. Determine which fields are requested
  const requestedFields = extractSelectFields(query);
  // ["order_id", "user_name", "status"]

  // 4. Check where each field lives
  const destinations = new Set();
  for (const field of requestedFields) {
    const dest = mapping.entities[table].fields[field].destination;
    destinations.add(dest);
  }
  // Result: Set { "postgresql" }

  // 5. Route decision
  if (destinations.size === 1) {
    const db = Array.from(destinations)[0];

    if (db === "postgresql") {
      return await queryPostgres(query);  // Direct pass-through
    } else if (db === "mongodb") {
      return await queryMongo(query, table);
    }
  }
}

// Result: Query runs directly on PostgreSQL
// Fast! ⚡ <100ms
```

**Execution:**
```
User Query
    ↓
Router checks catalog: "All fields in PostgreSQL"
    ↓
Direct pass-through to PostgreSQL
    ↓
Results returned immediately
```

---

### **Example Query 2: Cross-Store (Harder)**

```sql
SELECT order_id, user_name, items, notes
FROM ecommerce_orders
WHERE status = 'delivered'
```

**The Problem:**
- `order_id`, `user_name`, `status` → PostgreSQL
- `items` → MongoDB
- `notes` → Elasticsearch

**Router Logic:**

```typescript
async function route(query: string, dataset_name: string) {
  const table = extractTableName(query);
  const mapping = catalog.getMapping(dataset_name);
  const requestedFields = extractSelectFields(query);

  // Check where fields live
  const fieldLocations = {};
  for (const field of requestedFields) {
    fieldLocations[field] = mapping.entities[table].fields[field].destination;
  }

  // Result:
  // {
  //   order_id: "postgresql",
  //   user_name: "postgresql",
  //   items: "mongodb",
  //   notes: "elasticsearch"
  // }

  const destinations = new Set(Object.values(fieldLocations));

  // Multiple stores detected! Use federation strategy
  if (destinations.size > 1) {
    return executeFederatedQuery(query, fieldLocations, mapping);
  }
}

async function executeFederatedQuery(
  query: string,
  fieldLocations: Record<string, string>,
  mapping: SchemaMapping
) {
  // Strategy: Split into subqueries

  // 1. Query PostgreSQL for relational fields
  const pgQuery = `
    SELECT order_id, user_name, status
    FROM ecommerce_relational
    WHERE status = 'delivered'
  `;
  const pgResults = await queryPostgres(pgQuery);

  // 2. Query MongoDB for document fields
  const mongoQuery = {};  // Query builder for MongoDB
  const mongoResults = await queryMongo("ecommerce_documents", mongoQuery);

  // 3. Query Elasticsearch for search fields
  const esResults = await queryElasticsearch("ecommerce_search", {
    query: { match_all: {} }
  });

  // 4. Join in-memory (if small dataset)
  const joinedResults = inMemoryJoin(pgResults, mongoResults, esResults, "order_id");

  // 5. Filter and shape results
  const finalResults = joinedResults.filter(r => r.status === 'delivered');

  return finalResults;
}

function inMemoryJoin(
  pgResults: any[],
  mongoResults: any[],
  esResults: any[],
  joinKey: string
) {
  // Create maps for O(1) lookups
  const mongoMap = new Map(mongoResults.map(r => [r[joinKey], r]));
  const esMap = new Map(esResults.map(r => [r[joinKey], r]));

  // Join on order_id
  return pgResults.map(pgRow => ({
    ...pgRow,
    ...mongoMap.get(pgRow[joinKey]),
    ...esMap.get(pgRow[joinKey])
  }));
}
```

**Execution Flow:**

```
User Query (cross-store)
    ↓
Router checks catalog: "Multiple stores needed"
    ↓
┌─────────────────────────────────────────┐
│ Execute in Parallel                     │
├─────────────────────────────────────────┤
│ PostgreSQL: SELECT order_id, user_name  │ ⚡ 50ms
│ MongoDB: FIND documents                 │ ⚡ 80ms
│ Elasticsearch: SEARCH notes             │ ⚡ 120ms
└─────────────────────────────────────────┘
    ↓
In-Memory Join (combine results)
    ↓
Results returned to user
    ↓
Total latency: ~150ms (not 50+80+120=250ms because parallel)
```

---

## 🔗 How Cross-DB Relationships Are Managed

### **Problem: What if Data References Each Other?**

```
PostgreSQL: users table
├── id: 1
├── name: "Alice"

MongoDB: orders collection
├── order_id: 101
├── user_id: 1  ← References PostgreSQL user
├── items: [...]

Elasticsearch: activity logs
├── log_id: 5001
├── user_id: 1  ← Also references PostgreSQL user
├── event: "viewed_product"
```

### **Solution: Keep Join Keys in All Stores**

**Rule:** Always include **join keys** in every store, even if they're not "required" there.

```typescript
// Partitioner should keep join keys
function partition(data: any[], recommendations: PartitionScore[]) {
  const partitioned = {
    postgresql: [],
    mongodb: [],
    elasticsearch: []
  };

  // Identify join keys
  const joinKeys = ["id", "user_id", "order_id"];

  for (const record of data) {
    const pgRecord = {};
    const mongoRecord = {};
    const esRecord = {};

    for (const field in record) {
      const rec = recommendations.find(r => r.field === field);
      const dest = rec?.destination || "mongodb";

      const value = record[field];

      // Always include join keys in every store
      if (joinKeys.includes(field)) {
        pgRecord[field] = value;
        mongoRecord[field] = value;
        esRecord[field] = value;
      }

      // Add field to primary destination
      if (dest === "postgresql") {
        pgRecord[field] = value;
      } else if (dest === "mongodb") {
        mongoRecord[field] = value;
      } else if (dest === "elasticsearch") {
        esRecord[field] = value;
      }
    }

    if (Object.keys(pgRecord).length > 0) partitioned.postgresql.push(pgRecord);
    if (Object.keys(mongoRecord).length > 0) partitioned.mongodb.push(mongoRecord);
    if (Object.keys(esRecord).length > 0) partitioned.elasticsearch.push(esRecord);
  }

  return partitioned;
}

// Result:
// PostgreSQL: { id, name, user_id, order_id, ... }  ← Join keys included
// MongoDB: { id, user_id, order_id, items, ... }    ← Join keys included
// Elasticsearch: { id, user_id, order_id, notes ... } ← Join keys included
```

---

## 📊 Metadata Catalog in Action (Complete Example)

### **Scenario: An E-commerce System**

**Raw Data:**
```json
{
  "orders": [
    {
      "order_id": 1001,
      "user_id": 500,
      "user_email": "alice@example.com",
      "created_at": "2024-01-15",
      "status": "delivered",
      "items": [
        { "product_id": 1, "name": "Laptop", "price": 999.99, "qty": 1 }
      ],
      "shipping_address": {
        "street": "123 Main St",
        "city": "NYC",
        "zip": "10001"
      },
      "notes": "Customer called to confirm delivery address. Prefer afternoon slots.",
      "tags": ["vip", "repeat_customer", "priority"]
    }
  ]
}
```

**Analysis Result:**

```
order_id          → PostgreSQL (FK, numeric key)
user_id           → PostgreSQL (FK, numeric key)
user_email        → PostgreSQL (string, indexed)
created_at        → PostgreSQL (timestamp, range queries)
status            → PostgreSQL (enum-like, low cardinality)
items             → MongoDB (nested array)
shipping_address  → MongoDB (nested object, variable schema)
notes             → Elasticsearch (full-text search)
tags              → MongoDB (array, flexible)
```

**Catalog Entry:**

```typescript
{
  dataset_name: "ecommerce",
  entities: {
    orders: {
      destination: "postgresql",
      fields: {
        order_id: {
          data_type: "integer",
          destination: "postgresql",
          is_primary_key: true,
          nullable: false
        },
        user_id: {
          data_type: "integer",
          destination: "postgresql",
          is_foreign_key: true,
          nullable: false
        },
        user_email: {
          data_type: "string",
          destination: "postgresql",
          nullable: false
        },
        created_at: {
          data_type: "timestamp",
          destination: "postgresql",
          nullable: false
        },
        status: {
          data_type: "string",
          destination: "postgresql",
          enum_values: ["pending", "processing", "shipped", "delivered", "returned"],
          nullable: false
        },
        items: {
          data_type: "array",
          destination: "mongodb",
          nullable: false
        },
        shipping_address: {
          data_type: "object",
          destination: "mongodb",
          nullable: false
        },
        notes: {
          data_type: "string",
          destination: "elasticsearch",
          full_text_indexed: true,
          nullable: true
        },
        tags: {
          data_type: "array",
          destination: "mongodb",
          nullable: true
        }
      },
      record_count: 1,
      estimated_size_bytes: 2048,
      storage_breakdown: {
        postgresql_bytes: 512,
        mongodb_bytes: 1024,
        elasticsearch_bytes: 512
      }
    }
  },
  created_at: "2024-01-15T10:30:00Z",
  updated_at: "2024-01-15T10:30:00Z"
}
```

---

## 🔄 Keeping Databases in Sync (Eventual Consistency)

### **The Challenge**

When data is split across multiple DBs, how do you keep them synchronized?

```
PostgreSQL: order status = "shipped"
MongoDB: order status = still "processing"  ← Out of sync!
Elasticsearch: order status = "shipped"
```

### **The Solution: Event-Driven Sync**

```
Update Event
    ↓
┌─────────────────────────────────────┐
│ Step 1: Update Primary Store        │
│ (PostgreSQL for this record)         │
│ UPDATE orders SET status = 'shipped' │
│ WHERE order_id = 1001                │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ Step 2: Emit Change Event           │
│ Event: {                            │
│   type: "order_updated",            │
│   order_id: 1001,                   │
│   changes: { status: "shipped" }    │
│ }                                   │
│ → Publish to Kafka/Redis            │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ Step 3: Consumers Subscribe          │
│ MongoDB Consumer                    │
│ → Update MongoDB with new status    │
│                                     │
│ Elasticsearch Consumer              │
│ → Update ES with new status         │
│                                     │
│ Audit Log Consumer                  │
│ → Log the change                    │
└─────────────────────────────────────┘
    ↓
All Databases Eventually Consistent ✅
(Within seconds, not real-time)
```

**Code Example:**

```typescript
// src/storage/sync.ts
export class DataSynchronizer {
  async updateAndSync(
    dataset: string,
    entityId: string,
    updates: Record<string, any>,
    catalog: MetadataCatalog
  ) {
    const mapping = catalog.getMapping(dataset);

    // Step 1: Find which store is primary for this entity
    const primaryStore = mapping.entities[entityId].destination;

    // Step 2: Update primary store
    if (primaryStore === "postgresql") {
      await this.updatePostgres(entityId, updates);
    } else if (primaryStore === "mongodb") {
      await this.updateMongo(entityId, updates);
    }

    // Step 3: Emit event
    const event = {
      type: "entity_updated",
      dataset,
      entityId,
      changes: updates,
      timestamp: new Date().toISOString()
    };

    await this.publishEvent(event);  // To Kafka/Redis

    // Step 4: Other stores will receive event and update (asynchronously)
  }

  private async publishEvent(event: any) {
    // Publish to message broker
    // MongoDB consumer will pick it up and update
    // ES consumer will pick it up and update
  }
}
```

---

## ✅ Multi-Database Management Checklist

### **When Data Enters the System**

- [ ] **Analyze**: Profile data to understand structure
- [ ] **Score**: Determine optimal DB for each field
- [ ] **Partition**: Split data according to scores
- [ ] **Catalog**: Record metadata (which field → which DB)
- [ ] **Store**: Write to each database
- [ ] **Verify**: Confirm data in all stores

### **When User Queries Data**

- [ ] **Parse**: Extract table name, fields, conditions
- [ ] **Lookup**: Check catalog for field destinations
- [ ] **Route**: Determine single-store vs cross-store
- [ ] **Execute**: Query appropriate database(s)
- [ ] **Merge**: Combine results if cross-store
- [ ] **Return**: Send results to user

### **When Data Changes**

- [ ] **Update**: Modify primary store
- [ ] **Emit**: Publish change event
- [ ] **Sync**: Other stores consume event and update
- [ ] **Verify**: Confirm all stores eventually consistent

---

## 🎯 Summary: The Three Layers

```
┌────────────────────────────────────────┐
│ LAYER 1: INTELLIGENCE                  │
│ Analyzer + Scorer                      │
│ (Decides WHERE data should go)         │
└────────────────────────────────────────┘
                  ↓
┌────────────────────────────────────────┐
│ LAYER 2: TRACKING                      │
│ Metadata Catalog                       │
│ (Records WHERE data actually is)       │
└────────────────────────────────────────┘
                  ↓
┌────────────────────────────────────────┐
│ LAYER 3: ORCHESTRATION                 │
│ Query Router + Storage Connectors      │
│ (Fetches data from right place)        │
└────────────────────────────────────────┘
```

These three layers work together to:
1. **Decide** where to put data
2. **Track** where data is
3. **Retrieve** data from right place

**That's multi-database management in PLOYGLO-DB!** 🚀

