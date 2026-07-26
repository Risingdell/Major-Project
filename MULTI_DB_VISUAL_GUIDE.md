# PLOYGLO-DB: Multi-Database Management - Visual Quick Reference

---

## 🎯 The Core Concept in 30 Seconds

```
Question: Where does each piece of data live?
Answer: In a METADATA CATALOG that acts like a map.

User Data
   ↓
ANALYZER: "field X goes in PostgreSQL, field Y in MongoDB"
   ↓
CATALOG: Records this decision (like a map)
   ↓
Data Stored in Both Places
   ↓
User Queries: "Get me field X and field Y"
   ↓
Router looks at CATALOG: "X is in PG, Y is in Mongo"
   ↓
Fetches from both, merges results
   ↓
User gets answer ✅
```

---

## 🗺️ Visual: How Data Flows Through the System

```
INPUT: Raw Data
┌────────────────────────────────────┐
│ {                                  │
│   order_id: 1,                     │
│   user_id: 100,                    │
│   items: [{...}, {...}],           │
│   notes: "Customer requested..."   │
│ }                                  │
└────────────────────────────────────┘
           ↓ ANALYZE
┌────────────────────────────────────┐
│ Field Types Detected:              │
│ - order_id: numeric key            │
│ - user_id: numeric key             │
│ - items: nested array              │
│ - notes: long text                 │
└────────────────────────────────────┘
           ↓ SCORE
┌────────────────────────────────────┐
│ Recommendations:                   │
│ - order_id → PostgreSQL (8.5/10)   │
│ - user_id → PostgreSQL (8.5/10)    │
│ - items → MongoDB (9.0/10)         │
│ - notes → Elasticsearch (9.5/10)   │
└────────────────────────────────────┘
           ↓ PARTITION
┌──────────────────────┬──────────────────────┐
│   PostgreSQL         │    MongoDB           │
├──────────────────────┼──────────────────────┤
│ - order_id: 1        │ - order_id: 1        │
│ - user_id: 100       │ - user_id: 100       │
│                      │ - items: [...]       │
└──────────────────────┴──────────────────────┘
           ↓ CATALOG RECORDS MAPPING
┌────────────────────────────────────┐
│ Metadata Catalog:                  │
│ {                                  │
│   orders: {                        │
│     order_id: "postgresql",        │
│     user_id: "postgresql",         │
│     items: "mongodb",              │
│     notes: "elasticsearch"         │
│   }                                │
│ }                                  │
└────────────────────────────────────┘
           ↓ DATA STORED
┌──────────────┬──────────────┬──────────────┐
│ PostgreSQL   │ MongoDB      │ Elasticsearch│
├──────────────┼──────────────┼──────────────┤
│ Table:       │ Collection:  │ Index:       │
│ orders       │ orders       │ orders_notes │
│ ┌──────────┐ │ ┌──────────┐ │ ┌──────────┐ │
│ │order_id  │ │ │order_id  │ │ │order_id  │ │
│ │user_id   │ │ │user_id   │ │ │notes     │ │
│ │...       │ │ │items     │ │ │...       │ │
│ └──────────┘ │ │...       │ │ └──────────┘ │
│              │ └──────────┘ │              │
└──────────────┴──────────────┴──────────────┘
```

---

## 🗂️ The Metadata Catalog: The "Brain" of the System

### **What Is It?**

A simple table/database that records: **"Field X lives in Database Y"**

### **Simple Example**

```
Table: schema_catalog

dataset    | field      | destination  | data_type
-----------|------------|--------------|----------
orders     | order_id   | postgresql   | integer
orders     | user_id    | postgresql   | integer
orders     | items      | mongodb      | array
orders     | notes      | elasticsearch| string

USERS
-----------|------------|--------------|----------
users      | user_id    | postgresql   | integer
users      | email      | postgresql   | string
users      | preferences| mongodb      | object
users      | bio        | elasticsearch| string
```

### **Querying the Catalog**

```typescript
// When user asks: "Give me order_id, items, and notes for order 1"

// System checks catalog:
const fieldLocations = {
  order_id: "postgresql",
  items: "mongodb",
  notes: "elasticsearch"
};

// System sees: Multiple stores needed!
// Action: Query all three, merge results
```

---

## 🔀 Three Types of Queries

### **Type 1: Single-Store Query (FAST ⚡)**

```sql
SELECT order_id, user_id FROM orders WHERE order_id = 1
```

**Catalog Check:**
```
order_id → postgresql ✓
user_id → postgresql ✓
WHERE clause → postgresql ✓
```

**Result:** All in one place → direct query

**Flow:**
```
Query → Catalog Check → PostgreSQL → Results
Total time: ~50ms
```

---

### **Type 2: Cross-Store Query (MEDIUM ⚡⚡)**

```sql
SELECT order_id, items, notes FROM orders WHERE order_id = 1
```

**Catalog Check:**
```
order_id → postgresql ✓
items → mongodb ✗ (different DB)
notes → elasticsearch ✗ (different DB)
```

**Result:** Multiple stores needed → split & merge

**Flow:**
```
Query
  ↓
┌─────────────────────────────────────┐
│ Query All Three in Parallel         │
│                                     │
│ PostgreSQL:    SELECT order_id      │ ⚡ ~50ms
│ MongoDB:       FIND items           │ ⚡ ~80ms
│ Elasticsearch: SEARCH notes         │ ⚡ ~100ms
└─────────────────────────────────────┘
  ↓
In-Memory Join on order_id
  ↓
Results
Total time: ~120ms (not ~230ms because parallel)
```

---

### **Type 3: Complex Join Query (SLOW 🐢 OR FAST ⚡ with materialization)**

```sql
SELECT u.email, o.order_id, o.items, o.notes
FROM users u
JOIN orders o ON u.user_id = o.user_id
WHERE u.user_id = 100
```

**Catalog Check:**
```
users table:
  - user_id → postgresql
  - email → postgresql

orders table:
  - order_id → postgresql
  - user_id → postgresql
  - items → mongodb
  - notes → elasticsearch
```

**Strategy:**
1. If join is SMALL: In-memory join (OK)
2. If join is LARGE: Suggest materialized view

**With Materialized View:**
```
Pre-computed view stored in PostgreSQL:
  users_orders_view = {
    email,
    order_id,
    items,      ← Denormalized from MongoDB
    notes       ← Denormalized from Elasticsearch
  }

Query → Direct to view → Fast! ⚡
```

---

## 🔗 How Join Keys Work

### **Problem**

```
If order_id is only in PostgreSQL,
how does MongoDB record know which order it belongs to?
```

### **Solution: Always Include Join Keys**

```
PostgreSQL: orders table
┌─────────────────────────────────┐
│ order_id (JOIN KEY) ← Include   │
│ user_id (FK)                    │
│ status                          │
└─────────────────────────────────┘

MongoDB: orders collection
┌─────────────────────────────────┐
│ order_id (JOIN KEY) ← Include   │
│ user_id (FK)                    │
│ items                           │
│ shipping_address                │
└─────────────────────────────────┘

Elasticsearch: orders_search index
┌─────────────────────────────────┐
│ order_id (JOIN KEY) ← Include   │
│ notes                           │
│ searchable_fields               │
└─────────────────────────────────┘
```

**Result:** Can join on `order_id` across all stores! ✅

---

## 📊 Real-World Example: E-Commerce Order System

### **Scenario**

User has uploaded 10,000 orders with:
- Order ID, User ID, Status (relational)
- Items list, Shipping address (nested documents)
- Customer notes (long text)

### **Step 1: System Analyzes Data**

```
Analyzer Output:
├─ Order ID (numeric, key) → PostgreSQL
├─ User ID (numeric, FK) → PostgreSQL
├─ Status (string, enum) → PostgreSQL
├─ Items (array of objects) → MongoDB
├─ Shipping (nested object) → MongoDB
└─ Notes (long text) → Elasticsearch
```

### **Step 2: Data Gets Partitioned**

```
Original 10,000 records
        ↓
PostgreSQL: 10,000 records (order_id, user_id, status)
            Size: ~2MB
            Indexes: order_id (primary), user_id (foreign)

MongoDB: 10,000 documents (order_id, user_id, items, shipping)
         Size: ~50MB (documents are larger)
         Indexes: order_id (for joins)

Elasticsearch: 10,000 docs (order_id, notes)
               Size: ~30MB (full-text indexed)
               Indexes: full-text index on notes
```

### **Step 3: Catalog Recorded**

```
Catalog Entry for "orders" dataset:
{
  order_id: "postgresql",
  user_id: "postgresql",
  status: "postgresql",
  items: "mongodb",
  shipping: "mongodb",
  notes: "elasticsearch"
}
```

### **Step 4: Query Examples**

**Query 1: Find delivered orders**
```sql
SELECT order_id, status FROM orders WHERE status = 'delivered'
```
→ PostgreSQL only (all fields there) → ~50ms ⚡

**Query 2: Find delivered orders with items**
```sql
SELECT order_id, status, items FROM orders WHERE status = 'delivered'
```
→ PostgreSQL + MongoDB (cross-store) → ~120ms ⚡⚡

**Query 3: Find orders with "fragile" in notes**
```sql
SELECT order_id, notes FROM orders WHERE notes CONTAINS 'fragile'
```
→ Elasticsearch only (notes there) → ~100ms ⚡

**Query 4: Complex - Find all orders for user 100, with items and notes**
```sql
SELECT order_id, items, notes
FROM orders
WHERE user_id = 100
```
→ PostgreSQL (find order_ids) + MongoDB (get items) + ES (get notes) → ~150ms ⚡⚡

---

## 🔄 How Updates Work (Consistency Management)

### **Scenario: Update order status to "shipped"**

```
Step 1: User sends update
PUT /v1/orders/1001
{ "status": "shipped" }
           ↓
Step 2: Router determines primary store
(For orders, status lives in PostgreSQL)
           ↓
Step 3: Update primary store
UPDATE orders_table SET status = 'shipped' WHERE order_id = 1001
           ↓
Step 4: Emit change event
Event: { type: 'order_updated', order_id: 1001, status: 'shipped' }
Publish to: Kafka/Redis message bus
           ↓
Step 5: Consumers handle updates
- MongoDB Consumer:
  db.orders.updateOne({order_id: 1001}, {$set: {status: 'shipped'}})

- Elasticsearch Consumer:
  PUT /orders_search/1001
  { status: 'shipped' }

- Cache Consumer:
  redis.set('order:1001:status', 'shipped')
           ↓
Step 6: Return to user
Status: Success ✅
All databases eventually consistent (within seconds)
```

**Consistency Model:**
- PostgreSQL: Immediate (ACID)
- MongoDB: ~1 second later (eventual)
- Elasticsearch: ~2 seconds later (eventual)

---

## 💾 Storage Breakdown for 10K Orders

```
Total Raw Data: 100MB

PostgreSQL (Structured):
├─ Table size: 2MB
├─ Indexes: 0.5MB
└─ Total: 2.5MB (2.5% of data)
✓ Fast lookups
✓ ACID transactions
✓ Relational queries

MongoDB (Documents):
├─ Collection size: 50MB
├─ Indexes: 5MB
└─ Total: 55MB (55% of data)
✓ Nested structures
✓ Flexible schema
✓ Document queries

Elasticsearch (Searchable):
├─ Index size: 30MB
├─ Inverted indexes: 10MB
└─ Total: 40MB (40% of data)
✓ Full-text search
✓ Analytics
✓ Aggregations

Total Storage Used: 97.5MB (compared to 100MB original)
Overhead: -2.5% (actually more efficient!)
```

---

## 🎯 Decision Tree: Where Does This Field Go?

```
New Field Arrives
        ↓
    Is it a key? (id, _id, user_id, etc.)
    ├─ YES → PostgreSQL (join keys needed everywhere)
    └─ NO ↓
        Is it numeric or boolean?
        ├─ YES → PostgreSQL (efficient)
        └─ NO ↓
            Is it a long text? (notes, descriptions)
            ├─ YES → Elasticsearch (full-text search)
            └─ NO ↓
                Is it nested or array? (items[], address{})
                ├─ YES → MongoDB (flexible)
                └─ NO ↓
                    Is it changing frequently?
                    ├─ YES → PostgreSQL (transactional)
                    └─ NO → MongoDB (flexible)
```

---

## 📈 Scalability: How It Grows

```
As data grows:

1,000 records:
├─ PostgreSQL: 2KB
├─ MongoDB: 50KB
└─ Elasticsearch: 30KB

1,000,000 records:
├─ PostgreSQL: 2MB (scales well!)
├─ MongoDB: 50MB (scales OK)
└─ Elasticsearch: 30MB (scales OK)

100,000,000 records:
├─ PostgreSQL: 200MB (add read replicas)
├─ MongoDB: 5GB (shard by order_id)
└─ Elasticsearch: 3GB (create indices by date)

Each store scales independently
based on its strengths! ✅
```

---

## 🔐 Security: Multi-Tenant Isolation

### **Scenario: Two Customers Using PLOYGLO-DB**

```
Customer A (SaaS Company)
├─ API Key: key_a_abc123
├─ Dataset: "customer_data"
└─ Databases:
   ├─ PostgreSQL: customer_a schema
   ├─ MongoDB: customer_a database
   └─ Elasticsearch: customer_a indices

Customer B (E-commerce Store)
├─ API Key: key_b_xyz789
├─ Dataset: "ecommerce_orders"
└─ Databases:
   ├─ PostgreSQL: customer_b schema
   ├─ MongoDB: customer_b database
   └─ Elasticsearch: customer_b indices
```

**How Isolation Works:**

```sql
-- When Customer A queries:
SELECT * FROM ecommerce_orders
WHERE tenant_id = 'customer_a'  ← Automatic filter

-- When Customer B queries:
SELECT * FROM ecommerce_orders
WHERE tenant_id = 'customer_b'  ← Different data!

-- Result: 100% isolation ✅
```

---

## ✅ Multi-Database Management Summary

| Aspect | How It Works |
|--------|-------------|
| **Where data goes** | Metadata Catalog maps field → DB |
| **Finding data** | Router checks catalog, routes to correct DB |
| **Joining data** | Join keys in all stores, in-memory merge |
| **Updates** | Update primary, emit event, other DBs sync |
| **Consistency** | ACID in primary, eventual in others |
| **Scalability** | Each DB scales independently |
| **Security** | Row-level filtering by tenant_id |

---

## 🚀 Code Template: How Router Works

```typescript
// src/query/router.ts
export class QueryRouter {
  constructor(private catalog: MetadataCatalog) {}

  async route(query: string, datasetName: string): Promise<any[]> {
    // 1. Look up in catalog
    const mapping = this.catalog.getMapping(datasetName);

    // 2. Extract fields from query
    const fields = extractSelectFields(query);

    // 3. Check where each field lives
    const destinations = this.getDestinations(fields, mapping);

    // 4. Route based on destinations
    if (destinations.size === 1) {
      // Single store: fast path
      return this.querySingleStore(query, Array.from(destinations)[0]);
    } else {
      // Cross-store: federation
      return this.queryMultiStore(query, destinations, mapping);
    }
  }

  private getDestinations(fields: string[], mapping: any): Set<string> {
    const dests = new Set<string>();
    for (const field of fields) {
      dests.add(mapping.fields[field].destination);
    }
    return dests;
  }

  private async querySingleStore(
    query: string,
    store: string
  ): Promise<any[]> {
    if (store === "postgresql") {
      return await this.pg.query(query);
    } else if (store === "mongodb") {
      return await this.mongo.query(query);
    } else if (store === "elasticsearch") {
      return await this.es.query(query);
    }
    throw new Error(`Unknown store: ${store}`);
  }

  private async queryMultiStore(
    query: string,
    destinations: Set<string>,
    mapping: any
  ): Promise<any[]> {
    const results = await Promise.all([
      this.pg.query(query),
      this.mongo.query(query),
      this.es.query(query)
    ]);

    return this.mergeResults(results, mapping);
  }

  private mergeResults(results: any[][], mapping: any): any[] {
    // Join results on common key (usually ID)
    return results[0].map((pgRow: any) => ({
      ...pgRow,
      ...results[1].find((r: any) => r.id === pgRow.id),
      ...results[2].find((r: any) => r.id === pgRow.id)
    }));
  }
}
```

---

**That's how multi-database management works in PLOYGLO-DB! 🎉**

