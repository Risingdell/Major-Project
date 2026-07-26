# PLOYGLO-DB Senior Developer Overview

## 1. Short Summary

PLOYGLO-DB is a research prototype for an intelligent polyglot database layer. The main idea is to remove the manual decision of "which database should this data go into?" by profiling the data, recommending the best storage engine, partitioning the data, and maintaining a metadata catalog that tells the query layer where every dataset or partition lives.

The current project is primarily a research/design implementation package. The `maestro` folder currently contains dependency setup for Node.js connectors, but the repository mostly consists of architecture notes, simplified explanations, presentation material, and implementation guides. The core design targets PostgreSQL, MongoDB, Elasticsearch, and Redis-backed metadata retrieval.

## 2. Problem It Solves

Modern applications rarely fit perfectly into one database model. Relational data needs ACID guarantees, document-like data benefits from flexible schema, and text-heavy/search data works better in search engines. In normal projects, developers manually choose one database early and then live with that decision, even if it later becomes inefficient.

PLOYGLO-DB solves this by acting as a decision and routing layer above multiple databases:

- It analyzes incoming data automatically.
- It recommends the best database or combination of databases.
- It records why the decision was made.
- It stores partition/location metadata.
- It lets the query router fetch data from the correct database without the application needing to know the physical storage location.

The intended outcome is reduced database design overhead, better query performance through engine-specific storage, and less vendor lock-in.

## 3. Architecture

The system is designed as five logical layers:

1. **Input Layer**
   Accepts CSV, JSON, SQL exports, or SQL query result sets. It validates the input and stages it for profiling.

2. **Analysis Layer**
   Profiles the data structure. It detects field types, null percentage, cardinality, nesting, text-heavy fields, relationship patterns, indexing candidates, and workload hints.

3. **Decision Layer**
   Uses a hybrid approach:
   - Rule-based scoring for fast deterministic decisions.
   - LLM-based analysis for ambiguous cases.
   - A merger step that combines both outputs into a final recommendation and confidence score.

4. **Execution Layer**
   Partitions the data according to the decision. This may be:
   - Single-store placement, such as all records in PostgreSQL.
   - Horizontal partitioning, such as splitting rows by ID ranges.
   - Vertical partitioning, such as core customer fields in PostgreSQL and text/review fields in Elasticsearch.
   - Replicated/search projection, where the same logical record exists in one transactional store and one search index.

5. **Storage and Query Layer**
   Stores data in target databases and uses a metadata catalog to route future queries. The query router checks metadata, sends single-store queries directly, and federates cross-store queries when needed.

## 4. Key Components

**Data Profiler**
Reads the input data and creates statistical and structural metadata. It identifies whether the data is relational, document-like, search-heavy, time-series-like, or analytics-oriented.

**Pattern Detector**
Looks for workload and data-access patterns such as full-text search, joins, high-cardinality lookup fields, nested objects, append-only data, read-heavy access, or transactional consistency needs.

**Hybrid Analyzer**
Combines rules and LLM reasoning. Rules are cheap, fast, and explainable. The LLM is used for cases where multiple database choices are valid or where human-like architectural reasoning is needed.

**Partitioner**
Takes the analyzer output and turns it into physical placement. It creates the mapping between logical data and physical database/table/index/collection locations.

**Metadata Catalog**
Stores the system memory: source data, decisions, partition maps, field characteristics, query routing rules, and audit history.

**Query Router**
Uses metadata to decide where a query should run. For example, a customer lookup may go to PostgreSQL, while a review text search may go to Elasticsearch. If a query spans stores, the router executes subqueries and combines results.

## 5. Innovation

The innovation is not simply using multiple databases. Many systems already do that. The research contribution is the automation layer around polyglot persistence.

The novel parts are:

- **Automatic database selection** based on actual data characteristics instead of manual architectural guessing.
- **Hybrid decision making** that combines rule-based reliability with LLM reasoning.
- **Metadata-driven query routing**, where the system remembers where data lives and uses that map during query execution.
- **Explainable placement decisions**, meaning the system stores not only the decision but also confidence scores and reasoning.
- **Adaptive architecture potential**, where future repartitioning is possible because placement decisions are tracked as metadata instead of being hidden in application code.

## 6. How Metadata Is Stored

The proposed metadata catalog uses PostgreSQL as the durable source of truth. Redis is used as a cache for fast metadata retrieval. Elasticsearch can optionally be used to index metadata for search/filtering in a dashboard.

The important catalog tables are:

- `data_sources`: original uploaded dataset or query result.
- `partition_decisions`: analyzer result, confidence score, selected database, and reasoning.
- `data_partitions`: physical location mapping for each partition.
- `data_characteristics`: column-level profile information.
- `query_routing_rules`: query pattern to target database mapping.
- `metadata_audit_log`: history of metadata changes.

This is the core idea: the data can be distributed, but the metadata must be centralized and fast to read.

## 7. Custom Metadata Calling Method

The difficult part in this project is understanding how the frontend/query layer should fetch metadata without directly knowing the database internals. The proposed solution is a custom metadata service API.

Instead of exposing raw catalog tables everywhere, the system uses specific calls:

- `POST /api/metadata/store`
  Called after profiling and partitioning. It stores the data source, decision, partition list, characteristics, and audit log in one transaction.

- `GET /api/metadata/:dataSourceId`
  Fetches the full metadata bundle for one dataset. It checks Redis first, then PostgreSQL if cache is missing.

- `GET /api/metadata/user/:userId`
  Fetches all datasets owned by a user with summary information.

- `POST /api/metadata/search`
  Searches metadata by source name, target database, confidence level, or date range.

- `GET /api/metadata/partition/:dataSourceId/:databaseName`
  Fetches only the partition details for a specific database.

- `POST /api/metadata/query-route`
  Records or updates routing statistics for a query pattern, including target database, execution time, and call count.

This custom calling method is important because it hides catalog complexity behind predictable API contracts. The application, dashboard, and router do not need to know all table joins. They call one metadata endpoint and receive a ready-to-use structure.

## 8. How Metadata Fetching Works

The intended read path is:

1. A user or query router asks for metadata using a dataset ID.
2. The metadata service checks Redis using a key such as `metadata:{dataSourceId}`.
3. If found, cached metadata is returned quickly.
4. If missing, the service queries PostgreSQL tables.
5. It joins source, decision, partition, characteristic, and routing data into one response.
6. The response is cached in Redis for future calls.
7. The caller uses the returned metadata to display details or route a query.

This solves the earlier confusion: metadata is not fetched by asking each database where data is. The catalog already knows. The query router asks the catalog first, then goes to the correct physical database.

## 9. Area Where We Have Been Struggling

The main struggle has been separating **actual user data** from **metadata about that data**.

Actual data lives in PostgreSQL, MongoDB, Elasticsearch, or other target stores. Metadata lives in the catalog and describes where the actual data lives.

The second struggle is the custom call flow. It is easy to think the frontend or router should directly query `data_sources`, `data_partitions`, and `partition_decisions`. That creates too much coupling. The better design is to use a metadata service that returns a complete metadata object through custom endpoints.

The third challenge is keeping metadata consistent. When data is partitioned, the catalog update must happen transactionally. If the data moves but metadata is not updated, the query router will send queries to the wrong place. That is why `POST /api/metadata/store` should store source, decision, partitions, characteristics, and audit log together.

## 10. Query Routing Example

Example metadata:

- `customers` core fields are in PostgreSQL.
- `customer_reviews` text fields are indexed in Elasticsearch.
- Product specification documents are stored in MongoDB.

Query examples:

- `SELECT * FROM customers WHERE id = 123`
  Router checks metadata and sends it only to PostgreSQL.

- Search reviews containing `"excellent"`
  Router checks metadata and sends it to Elasticsearch.

- Join customer name with review text
  Router fetches customer records from PostgreSQL, review records from Elasticsearch, and joins them using the shared key such as `customer_id`.

The application experiences this as one logical system, even though the data is physically split.

## 11. Advancement and Research Value

PLOYGLO-DB advances database architecture by shifting polyglot persistence from a manual expert-driven process to a metadata-driven automated process.

The expected advantages are:

- Faster database design decisions.
- Better use of specialized database engines.
- Transparent query access across multiple stores.
- Lower dependency on database architecture specialists.
- Reduced lock-in because physical placement is abstracted behind metadata.
- Explainable decisions, useful for debugging and academic validation.

The strongest research angle is the combination of:

1. Data profiling.
2. Rule-based database scoring.
3. LLM-assisted architectural reasoning.
4. Metadata-backed partitioning.
5. Query routing/federation.

That combination forms the core contribution of the project.

## 12. Current State and Next Engineering Steps

Based on the repository, the current work is a detailed research and architecture package rather than a fully implemented production service. The next engineering steps should be:

1. Implement the metadata service in `maestro` using Express, PostgreSQL, and Redis.
2. Create the catalog schema migrations for metadata tables.
3. Implement `POST /api/metadata/store` first because all later functionality depends on reliable catalog writes.
4. Implement `GET /api/metadata/:dataSourceId` with Redis caching.
5. Implement a minimal query router that reads metadata and routes simple single-store queries.
6. Add integration tests with sample datasets and mocked PostgreSQL/MongoDB/Elasticsearch connectors.
7. Add a dashboard only after the metadata write/read path is stable.

## 13. One-Line Explanation for Review

PLOYGLO-DB is an intelligent metadata-driven polyglot database layer that profiles data, chooses the best storage engine, partitions records, stores the placement map in a catalog, and uses that catalog to route queries transparently across PostgreSQL, MongoDB, and Elasticsearch.
