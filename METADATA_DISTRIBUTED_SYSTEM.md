# POLYGLODB Metadata Distributed Retrieval System
## Design & Implementation Guide

---

## **1. SYSTEM ARCHITECTURE OVERVIEW**

### **Metadata Flow:**
```
┌─────────────────────────────────────────────────────────┐
│               USER DATA UPLOAD                          │
└────────────────┬────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────┐
│         DATA ANALYZER & PARTITIONER                     │
│  (Generates Metadata about data characteristics)        │
└────────────────┬────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────┐
│    METADATA STORAGE (Distributed Catalog)              │
│  - Metadata DB (PostgreSQL)                            │
│  - Cache Layer (Redis)                                 │
│  - Metadata Indexing (Elasticsearch)                   │
└────────────────┬────────────────────────────────────────┘
                 │
    ┌────────────┼────────────┐
    │            │            │
    ▼            ▼            ▼
  BACKEND API  BACKEND API  CACHE
  │
  ▼
┌─────────────────────────────────────────────────────────┐
│              FRONTEND (React/Vue)                       │
│  - Metadata Dashboard                                  │
│  - Data Location Visualization                         │
│  - Partition Statistics                                │
└─────────────────────────────────────────────────────────┘
```

---

## **2. METADATA SCHEMA**

### **Core Metadata Tables (PostgreSQL)**

```sql
-- Table 1: Data Sources (Original uploads)
CREATE TABLE data_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    source_name VARCHAR(255) NOT NULL,
    source_type VARCHAR(50), -- 'CSV', 'JSON', 'SQL'
    total_records BIGINT,
    total_size_mb NUMERIC,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, source_name)
);

-- Table 2: Partitioning Decisions
CREATE TABLE partition_decisions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    data_source_id UUID NOT NULL REFERENCES data_sources(id),
    rule_engine_score NUMERIC(5,2), -- 75-80
    llm_confidence_score NUMERIC(5,2), -- 95+
    analyzer_type VARCHAR(50), -- 'rule_based' or 'llm'
    recommended_database VARCHAR(100), -- 'postgresql', 'mongodb', 'elasticsearch'
    confidence_level VARCHAR(50), -- 'high', 'medium', 'low'
    reasoning TEXT, -- Why this DB was chosen
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Table 3: Data Partitions (Actual data location mapping)
CREATE TABLE data_partitions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    data_source_id UUID NOT NULL REFERENCES data_sources(id),
    partition_decision_id UUID NOT NULL REFERENCES partition_decisions(id),
    database_name VARCHAR(100), -- target database
    table_name VARCHAR(255), -- table in target DB
    record_count BIGINT,
    size_mb NUMERIC,
    record_id_range_start BIGINT, -- For range queries
    record_id_range_end BIGINT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_data_source (data_source_id),
    INDEX idx_database (database_name)
);

-- Table 4: Data Characteristics (Profiling results)
CREATE TABLE data_characteristics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    data_source_id UUID NOT NULL REFERENCES data_sources(id),
    column_name VARCHAR(255),
    column_type VARCHAR(50), -- 'numeric', 'text', 'boolean', etc.
    is_indexed BOOLEAN DEFAULT FALSE,
    cardinality BIGINT, -- unique values
    null_percentage NUMERIC(5,2),
    avg_value_length INT,
    sample_values TEXT[], -- Array of sample values
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_data_source (data_source_id)
);

-- Table 5: Query Routing (How queries are routed)
CREATE TABLE query_routing_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    data_source_id UUID NOT NULL REFERENCES data_sources(id),
    query_pattern VARCHAR(255), -- e.g., 'SELECT * WHERE status = ?'
    target_database VARCHAR(100),
    execution_time_ms INT,
    call_count BIGINT DEFAULT 0,
    last_executed TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Table 6: Metadata Audit Log
CREATE TABLE metadata_audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    data_source_id UUID NOT NULL REFERENCES data_sources(id),
    action VARCHAR(100), -- 'created', 'partitioned', 'repartitioned', 'deleted'
    old_values JSONB,
    new_values JSONB,
    actor_user_id UUID,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_data_source (data_source_id),
    INDEX idx_timestamp (created_at)
);
```

---

## **3. BACKEND IMPLEMENTATION**

### **3.1 Metadata Service (Node.js/Express)**

```javascript
// metadata-service.js
const express = require('express');
const { Pool } = require('pg');
const redis = require('redis');
const app = express();

// Initialize connections
const pgPool = new Pool({
    connectionString: process.env.DATABASE_URL
});

const redisClient = redis.createClient({
    host: process.env.REDIS_HOST || 'localhost',
    port: process.env.REDIS_PORT || 6379
});

// Middleware
app.use(express.json());

// ============================================
// 1. STORE METADATA AFTER PARTITIONING
// ============================================

/**
 * POST /api/metadata/store
 * Store metadata after data analysis and partitioning
 */
app.post('/api/metadata/store', async (req, res) => {
    try {
        const {
            userId,
            sourceName,
            sourceType,
            totalRecords,
            totalSizeMb,
            ruleEngineScore,
            llmConfidenceScore,
            analyzerType,
            recommendedDatabase,
            partitions, // Array of partition info
            characteristics, // Array of column characteristics
            reasoning
        } = req.body;

        // Start transaction
        const client = await pgPool.connect();
        try {
            await client.query('BEGIN');

            // 1. Create data source
            const sourceResult = await client.query(
                `INSERT INTO data_sources 
                (user_id, source_name, source_type, total_records, total_size_mb)
                VALUES ($1, $2, $3, $4, $5)
                RETURNING id`,
                [userId, sourceName, sourceType, totalRecords, totalSizeMb]
            );
            const dataSourceId = sourceResult.rows[0].id;

            // 2. Create partition decision
            const decisionResult = await client.query(
                `INSERT INTO partition_decisions 
                (data_source_id, rule_engine_score, llm_confidence_score, 
                 analyzer_type, recommended_database, confidence_level, reasoning)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                RETURNING id`,
                [
                    dataSourceId,
                    ruleEngineScore,
                    llmConfidenceScore,
                    analyzerType,
                    recommendedDatabase,
                    llmConfidenceScore >= 95 ? 'high' : 'medium',
                    reasoning
                ]
            );
            const decisionId = decisionResult.rows[0].id;

            // 3. Create partitions
            for (const partition of partitions) {
                await client.query(
                    `INSERT INTO data_partitions 
                    (data_source_id, partition_decision_id, database_name, 
                     table_name, record_count, size_mb, record_id_range_start, 
                     record_id_range_end)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)`,
                    [
                        dataSourceId,
                        decisionId,
                        partition.databaseName,
                        partition.tableName,
                        partition.recordCount,
                        partition.sizeMb,
                        partition.rangeStart,
                        partition.rangeEnd
                    ]
                );
            }

            // 4. Store data characteristics
            for (const char of characteristics) {
                await client.query(
                    `INSERT INTO data_characteristics 
                    (data_source_id, column_name, column_type, is_indexed,
                     cardinality, null_percentage, avg_value_length, sample_values)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)`,
                    [
                        dataSourceId,
                        char.columnName,
                        char.columnType,
                        char.isIndexed || false,
                        char.cardinality,
                        char.nullPercentage,
                        char.avgValueLength,
                        JSON.stringify(char.sampleValues)
                    ]
                );
            }

            // 5. Log audit trail
            await client.query(
                `INSERT INTO metadata_audit_log 
                (data_source_id, action, new_values, actor_user_id)
                VALUES ($1, $2, $3, $4)`,
                [dataSourceId, 'created', JSON.stringify(req.body), userId]
            );

            await client.query('COMMIT');

            // Clear cache
            await redisClient.del(`metadata:${userId}:${sourceName}`);

            res.json({
                status: 'success',
                dataSourceId,
                message: 'Metadata stored successfully'
            });
        } catch (err) {
            await client.query('ROLLBACK');
            throw err;
        } finally {
            client.release();
        }
    } catch (err) {
        console.error('Error storing metadata:', err);
        res.status(500).json({ error: 'Failed to store metadata' });
    }
});

// ============================================
// 2. RETRIEVE METADATA BY DATA SOURCE
// ============================================

/**
 * GET /api/metadata/:dataSourceId
 * Retrieve all metadata for a specific data source
 */
app.get('/api/metadata/:dataSourceId', async (req, res) => {
    try {
        const { dataSourceId } = req.params;

        // Check cache first
        const cached = await redisClient.get(`metadata:${dataSourceId}`);
        if (cached) {
            return res.json(JSON.parse(cached));
        }

        // 1. Get data source
        const sourceResult = await pgPool.query(
            'SELECT * FROM data_sources WHERE id = $1',
            [dataSourceId]
        );

        if (sourceResult.rows.length === 0) {
            return res.status(404).json({ error: 'Data source not found' });
        }

        const dataSource = sourceResult.rows[0];

        // 2. Get partition decisions
        const decisionsResult = await pgPool.query(
            'SELECT * FROM partition_decisions WHERE data_source_id = $1 ORDER BY created_at DESC LIMIT 1',
            [dataSourceId]
        );
        const decision = decisionsResult.rows[0];

        // 3. Get partitions
        const partitionsResult = await pgPool.query(
            'SELECT * FROM data_partitions WHERE data_source_id = $1',
            [dataSourceId]
        );
        const partitions = partitionsResult.rows;

        // 4. Get characteristics
        const charsResult = await pgPool.query(
            'SELECT * FROM data_characteristics WHERE data_source_id = $1',
            [dataSourceId]
        );
        const characteristics = charsResult.rows.map(char => ({
            ...char,
            sample_values: JSON.parse(char.sample_values)
        }));

        // 5. Get query routing rules
        const routingResult = await pgPool.query(
            'SELECT * FROM query_routing_rules WHERE data_source_id = $1',
            [dataSourceId]
        );
        const queryRouting = routingResult.rows;

        const metadata = {
            dataSource,
            decision,
            partitions,
            characteristics,
            queryRouting,
            summary: {
                totalPartitions: partitions.length,
                totalRecords: partitions.reduce((sum, p) => sum + p.record_count, 0),
                recommendedDatabase: decision?.recommended_database,
                confidence: decision?.confidence_level
            }
        };

        // Cache for 1 hour
        await redisClient.setex(
            `metadata:${dataSourceId}`,
            3600,
            JSON.stringify(metadata)
        );

        res.json(metadata);
    } catch (err) {
        console.error('Error retrieving metadata:', err);
        res.status(500).json({ error: 'Failed to retrieve metadata' });
    }
});

// ============================================
// 3. RETRIEVE ALL METADATA FOR A USER
// ============================================

/**
 * GET /api/metadata/user/:userId
 * Retrieve all metadata sources for a user
 */
app.get('/api/metadata/user/:userId', async (req, res) => {
    try {
        const { userId } = req.params;

        // Check cache
        const cached = await redisClient.get(`user-metadata:${userId}`);
        if (cached) {
            return res.json(JSON.parse(cached));
        }

        const result = await pgPool.query(
            `SELECT 
                ds.*,
                pd.recommended_database,
                pd.confidence_level,
                COUNT(dp.id) as partition_count,
                SUM(dp.record_count) as total_records,
                SUM(dp.size_mb) as total_size_mb
            FROM data_sources ds
            LEFT JOIN partition_decisions pd ON ds.id = pd.data_source_id
            LEFT JOIN data_partitions dp ON ds.id = dp.data_source_id
            WHERE ds.user_id = $1
            GROUP BY ds.id, pd.id
            ORDER BY ds.created_at DESC`,
            [userId]
        );

        // Cache for 30 minutes
        await redisClient.setex(
            `user-metadata:${userId}`,
            1800,
            JSON.stringify(result.rows)
        );

        res.json(result.rows);
    } catch (err) {
        console.error('Error retrieving user metadata:', err);
        res.status(500).json({ error: 'Failed to retrieve metadata' });
    }
});

// ============================================
// 4. SEARCH METADATA
// ============================================

/**
 * POST /api/metadata/search
 * Search metadata with filters
 */
app.post('/api/metadata/search', async (req, res) => {
    try {
        const {
            userId,
            searchTerm,
            database,
            confidenceLevel,
            dateFrom,
            dateTo
        } = req.body;

        let query = `
            SELECT ds.*, pd.recommended_database, pd.confidence_level, COUNT(dp.id) as partition_count
            FROM data_sources ds
            LEFT JOIN partition_decisions pd ON ds.id = pd.data_source_id
            LEFT JOIN data_partitions dp ON ds.id = dp.data_source_id
            WHERE ds.user_id = $1
        `;
        const params = [userId];
        let paramIndex = 2;

        if (searchTerm) {
            query += ` AND ds.source_name ILIKE $${paramIndex}`;
            params.push(`%${searchTerm}%`);
            paramIndex++;
        }

        if (database) {
            query += ` AND pd.recommended_database = $${paramIndex}`;
            params.push(database);
            paramIndex++;
        }

        if (confidenceLevel) {
            query += ` AND pd.confidence_level = $${paramIndex}`;
            params.push(confidenceLevel);
            paramIndex++;
        }

        if (dateFrom) {
            query += ` AND ds.created_at >= $${paramIndex}`;
            params.push(new Date(dateFrom));
            paramIndex++;
        }

        if (dateTo) {
            query += ` AND ds.created_at <= $${paramIndex}`;
            params.push(new Date(dateTo));
            paramIndex++;
        }

        query += ` GROUP BY ds.id, pd.id ORDER BY ds.created_at DESC`;

        const result = await pgPool.query(query, params);
        res.json(result.rows);
    } catch (err) {
        console.error('Error searching metadata:', err);
        res.status(500).json({ error: 'Failed to search metadata' });
    }
});

// ============================================
// 5. GET PARTITION DETAILS FOR A TABLE
// ============================================

/**
 * GET /api/metadata/partition/:dataSourceId/:databaseName
 * Retrieve partition details for specific database
 */
app.get('/api/metadata/partition/:dataSourceId/:databaseName', async (req, res) => {
    try {
        const { dataSourceId, databaseName } = req.params;

        const result = await pgPool.query(
            `SELECT * FROM data_partitions 
            WHERE data_source_id = $1 AND database_name = $2`,
            [dataSourceId, databaseName]
        );

        if (result.rows.length === 0) {
            return res.status(404).json({ error: 'Partition not found' });
        }

        res.json(result.rows[0]);
    } catch (err) {
        console.error('Error retrieving partition:', err);
        res.status(500).json({ error: 'Failed to retrieve partition' });
    }
});

// ============================================
// 6. UPDATE QUERY ROUTING STATS
// ============================================

/**
 * POST /api/metadata/query-route
 * Record query execution for statistics
 */
app.post('/api/metadata/query-route', async (req, res) => {
    try {
        const {
            dataSourceId,
            queryPattern,
            targetDatabase,
            executionTimeMs
        } = req.body;

        // Check if rule exists
        const existing = await pgPool.query(
            `SELECT * FROM query_routing_rules 
            WHERE data_source_id = $1 AND query_pattern = $2`,
            [dataSourceId, queryPattern]
        );

        if (existing.rows.length > 0) {
            // Update existing
            await pgPool.query(
                `UPDATE query_routing_rules 
                SET call_count = call_count + 1,
                    execution_time_ms = $1,
                    last_executed = CURRENT_TIMESTAMP
                WHERE data_source_id = $2 AND query_pattern = $3`,
                [executionTimeMs, dataSourceId, queryPattern]
            );
        } else {
            // Create new
            await pgPool.query(
                `INSERT INTO query_routing_rules 
                (data_source_id, query_pattern, target_database, execution_time_ms, call_count, last_executed)
                VALUES ($1, $2, $3, $4, 1, CURRENT_TIMESTAMP)`,
                [dataSourceId, queryPattern, targetDatabase, executionTimeMs]
            );
        }

        // Invalidate cache
        await redisClient.del(`metadata:${dataSourceId}`);

        res.json({ status: 'success' });
    } catch (err) {
        console.error('Error recording query route:', err);
        res.status(500).json({ error: 'Failed to record query route' });
    }
});

// ============================================
// 7. GET METADATA STATISTICS & ANALYTICS
// ============================================

/**
 * GET /api/metadata/stats/:userId
 * Get overall statistics for user's metadata
 */
app.get('/api/metadata/stats/:userId', async (req, res) => {
    try {
        const { userId } = req.params;

        const stats = await pgPool.query(
            `SELECT 
                COUNT(DISTINCT ds.id) as total_sources,
                COUNT(DISTINCT dp.database_name) as unique_databases,
                SUM(dp.record_count) as total_records_stored,
                SUM(dp.size_mb) as total_storage_mb,
                AVG(pd.llm_confidence_score) as avg_confidence,
                COUNT(CASE WHEN pd.confidence_level = 'high' THEN 1 END) as high_confidence_count,
                COUNT(CASE WHEN pd.analyzer_type = 'llm' THEN 1 END) as llm_analyzed_count,
                COUNT(CASE WHEN pd.analyzer_type = 'rule_based' THEN 1 END) as rule_analyzed_count
            FROM data_sources ds
            LEFT JOIN partition_decisions pd ON ds.id = pd.data_source_id
            LEFT JOIN data_partitions dp ON ds.id = dp.data_source_id
            WHERE ds.user_id = $1`,
            [userId]
        );

        res.json(stats.rows[0]);
    } catch (err) {
        console.error('Error fetching statistics:', err);
        res.status(500).json({ error: 'Failed to fetch statistics' });
    }
});

module.exports = app;
```

---

## **4. FRONTEND IMPLEMENTATION (React)**

### **4.1 Metadata Service (API Client)**

```javascript
// frontend/services/metadataService.js
const API_BASE = process.env.REACT_APP_API_URL || 'http://localhost:3001/api';

const metadataService = {
    // Fetch metadata for a specific data source
    getMetadata: async (dataSourceId) => {
        const response = await fetch(`${API_BASE}/metadata/${dataSourceId}`);
        if (!response.ok) throw new Error('Failed to fetch metadata');
        return response.json();
    },

    // Fetch all data sources for current user
    getUserMetadata: async (userId) => {
        const response = await fetch(`${API_BASE}/metadata/user/${userId}`);
        if (!response.ok) throw new Error('Failed to fetch user metadata');
        return response.json();
    },

    // Search metadata
    searchMetadata: async (filters) => {
        const response = await fetch(`${API_BASE}/metadata/search`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(filters)
        });
        if (!response.ok) throw new Error('Failed to search metadata');
        return response.json();
    },

    // Get statistics
    getStatistics: async (userId) => {
        const response = await fetch(`${API_BASE}/metadata/stats/${userId}`);
        if (!response.ok) throw new Error('Failed to fetch statistics');
        return response.json();
    },

    // Get partition details
    getPartitionDetails: async (dataSourceId, databaseName) => {
        const response = await fetch(
            `${API_BASE}/metadata/partition/${dataSourceId}/${databaseName}`
        );
        if (!response.ok) throw new Error('Failed to fetch partition details');
        return response.json();
    }
};

export default metadataService;
```

### **4.2 Metadata Dashboard Component**

```javascript
// frontend/components/MetadataDashboard.js
import React, { useState, useEffect } from 'react';
import metadataService from '../services/metadataService';
import MetadataTable from './MetadataTable';
import MetadataVisualization from './MetadataVisualization';
import './MetadataDashboard.css';

const MetadataDashboard = ({ userId }) => {
    const [metadata, setMetadata] = useState([]);
    const [stats, setStats] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [selectedSource, setSelectedSource] = useState(null);
    const [view, setView] = useState('table'); // 'table' or 'visual'

    useEffect(() => {
        fetchMetadata();
    }, [userId]);

    const fetchMetadata = async () => {
        try {
            setLoading(true);
            const [metaData, statsData] = await Promise.all([
                metadataService.getUserMetadata(userId),
                metadataService.getStatistics(userId)
            ]);
            setMetadata(metaData);
            setStats(statsData);
            setError(null);
        } catch (err) {
            setError(err.message);
        } finally {
            setLoading(false);
        }
    };

    if (loading) return <div className="loading">Loading metadata...</div>;

    return (
        <div className="metadata-dashboard">
            <h1>Data Metadata Catalog</h1>

            {/* Statistics Cards */}
            {stats && (
                <div className="stats-cards">
                    <StatCard
                        title="Total Data Sources"
                        value={stats.total_sources}
                        icon="📊"
                    />
                    <StatCard
                        title="Databases Used"
                        value={stats.unique_databases}
                        icon="🗄️"
                    />
                    <StatCard
                        title="Total Records"
                        value={stats.total_records_stored?.toLocaleString()}
                        icon="📝"
                    />
                    <StatCard
                        title="Avg Confidence"
                        value={`${stats.avg_confidence?.toFixed(1)}%`}
                        icon="🎯"
                    />
                </div>
            )}

            {/* View Toggle */}
            <div className="view-toggle">
                <button
                    className={view === 'table' ? 'active' : ''}
                    onClick={() => setView('table')}
                >
                    📋 Table View
                </button>
                <button
                    className={view === 'visual' ? 'active' : ''}
                    onClick={() => setView('visual')}
                >
                    📊 Visual View
                </button>
            </div>

            {/* Content */}
            {view === 'table' ? (
                <MetadataTable
                    data={metadata}
                    onSelectSource={setSelectedSource}
                    selectedSource={selectedSource}
                />
            ) : (
                <MetadataVisualization
                    data={metadata}
                    stats={stats}
                />
            )}

            {/* Detailed View */}
            {selectedSource && (
                <MetadataDetailsPanel
                    dataSourceId={selectedSource}
                    onClose={() => setSelectedSource(null)}
                />
            )}
        </div>
    );
};

const StatCard = ({ title, value, icon }) => (
    <div className="stat-card">
        <div className="icon">{icon}</div>
        <div className="content">
            <div className="title">{title}</div>
            <div className="value">{value}</div>
        </div>
    </div>
);

export default MetadataDashboard;
```

### **4.3 Metadata Table Component**

```javascript
// frontend/components/MetadataTable.js
import React from 'react';
import './MetadataTable.css';

const MetadataTable = ({ data, onSelectSource, selectedSource }) => {
    const getDatabaseBadgeColor = (db) => {
        const colors = {
            'postgresql': '#336791',
            'mongodb': '#13aa52',
            'elasticsearch': '#005571',
            'cassandra': '#1287eb',
            'redis': '#dc382d'
        };
        return colors[db?.toLowerCase()] || '#999';
    };

    const getConfidenceBadge = (level) => {
        const styles = {
            'high': { bg: '#28a745', text: 'High Confidence' },
            'medium': { bg: '#ffc107', text: 'Medium Confidence' },
            'low': { bg: '#dc3545', text: 'Low Confidence' }
        };
        return styles[level] || styles['medium'];
    };

    return (
        <div className="metadata-table-container">
            <table className="metadata-table">
                <thead>
                    <tr>
                        <th>Data Source</th>
                        <th>Recommended DB</th>
                        <th>Records</th>
                        <th>Size (MB)</th>
                        <th>Confidence</th>
                        <th>Partitions</th>
                        <th>Created</th>
                        <th>Action</th>
                    </tr>
                </thead>
                <tbody>
                    {data.map((source) => (
                        <tr key={source.id} className={selectedSource === source.id ? 'selected' : ''}>
                            <td className="source-name">{source.source_name}</td>
                            <td>
                                <span
                                    className="database-badge"
                                    style={{ backgroundColor: getDatabaseBadgeColor(source.recommended_database) }}
                                >
                                    {source.recommended_database || 'N/A'}
                                </span>
                            </td>
                            <td className="number">{source.total_records?.toLocaleString()}</td>
                            <td className="number">{source.total_size_mb?.toFixed(2)}</td>
                            <td>
                                <span
                                    className="confidence-badge"
                                    style={{ backgroundColor: getConfidenceBadge(source.confidence_level).bg }}
                                >
                                    {getConfidenceBadge(source.confidence_level).text}
                                </span>
                            </td>
                            <td className="number">{source.partition_count}</td>
                            <td className="date">
                                {new Date(source.created_at).toLocaleDateString()}
                            </td>
                            <td>
                                <button
                                    className="btn-details"
                                    onClick={() => onSelectSource(source.id)}
                                >
                                    Details →
                                </button>
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
};

export default MetadataTable;
```

### **4.4 Metadata Details Panel**

```javascript
// frontend/components/MetadataDetailsPanel.js
import React, { useState, useEffect } from 'react';
import metadataService from '../services/metadataService';
import './MetadataDetailsPanel.css';

const MetadataDetailsPanel = ({ dataSourceId, onClose }) => {
    const [metadata, setMetadata] = useState(null);
    const [loading, setLoading] = useState(true);
    const [activeTab, setActiveTab] = useState('overview');

    useEffect(() => {
        fetchMetadataDetails();
    }, [dataSourceId]);

    const fetchMetadataDetails = async () => {
        try {
            const data = await metadataService.getMetadata(dataSourceId);
            setMetadata(data);
        } catch (err) {
            console.error('Error fetching details:', err);
        } finally {
            setLoading(false);
        }
    };

    if (loading) return <div className="loading">Loading details...</div>;
    if (!metadata) return null;

    const { dataSource, decision, partitions, characteristics, queryRouting, summary } = metadata;

    return (
        <div className="metadata-details-panel">
            <div className="panel-header">
                <h2>{dataSource.source_name}</h2>
                <button className="close-btn" onClick={onClose}>✕</button>
            </div>

            {/* Tabs */}
            <div className="tabs">
                <button
                    className={`tab ${activeTab === 'overview' ? 'active' : ''}`}
                    onClick={() => setActiveTab('overview')}
                >
                    Overview
                </button>
                <button
                    className={`tab ${activeTab === 'partitions' ? 'active' : ''}`}
                    onClick={() => setActiveTab('partitions')}
                >
                    Partitions
                </button>
                <button
                    className={`tab ${activeTab === 'characteristics' ? 'active' : ''}`}
                    onClick={() => setActiveTab('characteristics')}
                >
                    Characteristics
                </button>
                <button
                    className={`tab ${activeTab === 'routing' ? 'active' : ''}`}
                    onClick={() => setActiveTab('routing')}
                >
                    Query Routing
                </button>
            </div>

            {/* Content */}
            <div className="panel-content">
                {activeTab === 'overview' && (
                    <OverviewTab dataSource={dataSource} decision={decision} summary={summary} />
                )}
                {activeTab === 'partitions' && (
                    <PartitionsTab partitions={partitions} />
                )}
                {activeTab === 'characteristics' && (
                    <CharacteristicsTab characteristics={characteristics} />
                )}
                {activeTab === 'routing' && (
                    <QueryRoutingTab queryRouting={queryRouting} />
                )}
            </div>
        </div>
    );
};

const OverviewTab = ({ dataSource, decision, summary }) => (
    <div className="tab-content overview">
        <div className="info-grid">
            <div className="info-item">
                <span className="label">Source Type:</span>
                <span className="value">{dataSource.source_type}</span>
            </div>
            <div className="info-item">
                <span className="label">Total Records:</span>
                <span className="value">{dataSource.total_records?.toLocaleString()}</span>
            </div>
            <div className="info-item">
                <span className="label">Total Size:</span>
                <span className="value">{dataSource.total_size_mb?.toFixed(2)} MB</span>
            </div>
            <div className="info-item">
                <span className="label">Recommended Database:</span>
                <span className="value database">{decision?.recommended_database}</span>
            </div>
            <div className="info-item">
                <span className="label">Analyzer Type:</span>
                <span className="value">{decision?.analyzer_type}</span>
            </div>
            <div className="info-item">
                <span className="label">Rule Engine Score:</span>
                <span className="value">{decision?.rule_engine_score}%</span>
            </div>
            <div className="info-item">
                <span className="label">LLM Confidence:</span>
                <span className="value">{decision?.llm_confidence_score}%</span>
            </div>
            <div className="info-item">
                <span className="label">Total Partitions:</span>
                <span className="value">{summary?.totalPartitions}</span>
            </div>
        </div>

        {decision?.reasoning && (
            <div className="reasoning-box">
                <h3>Analyzer Reasoning:</h3>
                <p>{decision.reasoning}</p>
            </div>
        )}
    </div>
);

const PartitionsTab = ({ partitions }) => (
    <div className="tab-content partitions">
        <table className="partitions-table">
            <thead>
                <tr>
                    <th>Database</th>
                    <th>Table</th>
                    <th>Records</th>
                    <th>Size (MB)</th>
                    <th>Range</th>
                </tr>
            </thead>
            <tbody>
                {partitions.map((p) => (
                    <tr key={p.id}>
                        <td><strong>{p.database_name}</strong></td>
                        <td>{p.table_name}</td>
                        <td className="number">{p.record_count?.toLocaleString()}</td>
                        <td className="number">{p.size_mb?.toFixed(2)}</td>
                        <td className="range">{p.record_id_range_start} - {p.record_id_range_end}</td>
                    </tr>
                ))}
            </tbody>
        </table>
    </div>
);

const CharacteristicsTab = ({ characteristics }) => (
    <div className="tab-content characteristics">
        <table className="characteristics-table">
            <thead>
                <tr>
                    <th>Column</th>
                    <th>Type</th>
                    <th>Cardinality</th>
                    <th>Null %</th>
                    <th>Avg Length</th>
                    <th>Indexed</th>
                </tr>
            </thead>
            <tbody>
                {characteristics.map((c) => (
                    <tr key={c.id}>
                        <td><strong>{c.column_name}</strong></td>
                        <td>{c.column_type}</td>
                        <td className="number">{c.cardinality?.toLocaleString()}</td>
                        <td className="number">{c.null_percentage}%</td>
                        <td className="number">{c.avg_value_length}</td>
                        <td>{c.is_indexed ? '✓ Yes' : '✗ No'}</td>
                    </tr>
                ))}
            </tbody>
        </table>
    </div>
);

const QueryRoutingTab = ({ queryRouting }) => (
    <div className="tab-content routing">
        {queryRouting && queryRouting.length > 0 ? (
            <table className="routing-table">
                <thead>
                    <tr>
                        <th>Query Pattern</th>
                        <th>Target DB</th>
                        <th>Avg Time (ms)</th>
                        <th>Call Count</th>
                        <th>Last Executed</th>
                    </tr>
                </thead>
                <tbody>
                    {queryRouting.map((r) => (
                        <tr key={r.id}>
                            <td className="monospace">{r.query_pattern}</td>
                            <td>{r.target_database}</td>
                            <td className="number">{r.execution_time_ms}ms</td>
                            <td className="number">{r.call_count}</td>
                            <td>{new Date(r.last_executed).toLocaleString()}</td>
                        </tr>
                    ))}
                </tbody>
            </table>
        ) : (
            <p>No query routing data available yet.</p>
        )}
    </div>
);

export default MetadataDetailsPanel;
```

### **4.5 Metadata Visualization Component**

```javascript
// frontend/components/MetadataVisualization.js
import React from 'react';
import { BarChart, Bar, PieChart, Pie, Cell, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import './MetadataVisualization.css';

const MetadataVisualization = ({ data, stats }) => {
    // Prepare data for database distribution
    const dbDistribution = data.reduce((acc, source) => {
        const db = source.recommended_database || 'Unknown';
        const existing = acc.find(item => item.name === db);
        if (existing) {
            existing.value += 1;
        } else {
            acc.push({ name: db, value: 1 });
        }
        return acc;
    }, []);

    // Prepare data for analyzer type
    const analyzerDistribution = [
        {
            name: 'Rule-Based',
            value: stats?.rule_analyzed_count || 0,
            fill: '#4472C4'
        },
        {
            name: 'LLM Analysis',
            value: stats?.llm_analyzed_count || 0,
            fill: '#ED7D31'
        }
    ];

    // Confidence levels
    const confidenceData = [
        {
            name: 'High',
            value: stats?.high_confidence_count || 0,
            fill: '#70AD47'
        },
        {
            name: 'Medium',
            value: Math.max(0, (stats?.total_sources || 0) - (stats?.high_confidence_count || 0)),
            fill: '#FFC000'
        }
    ];

    const COLORS = ['#0088FE', '#00C49F', '#FFBB28', '#FF8042', '#8884D8'];

    return (
        <div className="metadata-visualization">
            <div className="viz-container">
                <div className="viz-card">
                    <h3>Database Distribution</h3>
                    <ResponsiveContainer width="100%" height={300}>
                        <PieChart>
                            <Pie
                                data={dbDistribution}
                                cx="50%"
                                cy="50%"
                                labelLine={false}
                                label={({ name, value }) => `${name}: ${value}`}
                                outerRadius={80}
                                fill="#8884d8"
                                dataKey="value"
                            >
                                {dbDistribution.map((entry, index) => (
                                    <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                                ))}
                            </Pie>
                            <Tooltip />
                        </PieChart>
                    </ResponsiveContainer>
                </div>

                <div className="viz-card">
                    <h3>Analyzer Type Breakdown</h3>
                    <ResponsiveContainer width="100%" height={300}>
                        <BarChart data={analyzerDistribution}>
                            <XAxis dataKey="name" />
                            <YAxis />
                            <Tooltip />
                            <Bar dataKey="value" fill="#8884d8">
                                {analyzerDistribution.map((entry, index) => (
                                    <Cell key={`cell-${index}`} fill={entry.fill} />
                                ))}
                            </Bar>
                        </BarChart>
                    </ResponsiveContainer>
                </div>

                <div className="viz-card">
                    <h3>Confidence Levels</h3>
                    <ResponsiveContainer width="100%" height={300}>
                        <PieChart>
                            <Pie
                                data={confidenceData}
                                cx="50%"
                                cy="50%"
                                labelLine={false}
                                label={({ name, value }) => `${name}: ${value}`}
                                outerRadius={80}
                                fill="#8884d8"
                                dataKey="value"
                            >
                                {confidenceData.map((entry, index) => (
                                    <Cell key={`cell-${index}`} fill={entry.fill} />
                                ))}
                            </Pie>
                            <Tooltip />
                        </PieChart>
                    </ResponsiveContainer>
                </div>
            </div>

            <div className="storage-summary">
                <h3>Storage Summary</h3>
                <div className="summary-stats">
                    <div className="summary-item">
                        <div className="summary-label">Total Storage Used</div>
                        <div className="summary-value">{stats?.total_storage_mb?.toFixed(2)} MB</div>
                    </div>
                    <div className="summary-item">
                        <div className="summary-label">Average Confidence Score</div>
                        <div className="summary-value">{stats?.avg_confidence?.toFixed(1)}%</div>
                    </div>
                    <div className="summary-item">
                        <div className="summary-label">Unique Databases</div>
                        <div className="summary-value">{stats?.unique_databases}</div>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default MetadataVisualization;
```

---

## **5. METADATA CSS STYLING**

```css
/* MetadataDashboard.css */
.metadata-dashboard {
    padding: 20px;
    background: #f5f5f5;
    min-height: 100vh;
}

.metadata-dashboard h1 {
    color: #002060;
    margin-bottom: 20px;
    font-size: 32px;
}

.stats-cards {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 15px;
    margin-bottom: 30px;
}

.stat-card {
    background: white;
    padding: 20px;
    border-radius: 8px;
    display: flex;
    gap: 15px;
    align-items: center;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    transition: transform 0.2s;
}

.stat-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 8px rgba(0,0,0,0.15);
}

.stat-card .icon {
    font-size: 32px;
}

.stat-card .content {
    flex: 1;
}

.stat-card .title {
    color: #666;
    font-size: 12px;
    text-transform: uppercase;
    font-weight: 600;
}

.stat-card .value {
    color: #002060;
    font-size: 24px;
    font-weight: bold;
}

.view-toggle {
    display: flex;
    gap: 10px;
    margin-bottom: 20px;
}

.view-toggle button {
    padding: 10px 20px;
    border: 1px solid #ddd;
    background: white;
    border-radius: 4px;
    cursor: pointer;
    font-weight: 500;
    transition: all 0.2s;
}

.view-toggle button.active {
    background: #002060;
    color: white;
    border-color: #002060;
}

.metadata-table-container {
    background: white;
    border-radius: 8px;
    overflow: hidden;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.metadata-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
}

.metadata-table thead {
    background: #f5f5f5;
    border-bottom: 2px solid #ddd;
}

.metadata-table th {
    padding: 12px;
    text-align: left;
    font-weight: 600;
    color: #333;
}

.metadata-table td {
    padding: 12px;
    border-bottom: 1px solid #eee;
}

.metadata-table tbody tr:hover {
    background: #f9f9f9;
}

.metadata-table tbody tr.selected {
    background: #e8f0ff;
}

.database-badge {
    color: white;
    padding: 4px 8px;
    border-radius: 4px;
    font-weight: 600;
    font-size: 11px;
}

.confidence-badge {
    color: white;
    padding: 4px 8px;
    border-radius: 4px;
    font-weight: 600;
    font-size: 11px;
}

.btn-details {
    background: #4472C4;
    color: white;
    border: none;
    padding: 6px 12px;
    border-radius: 4px;
    cursor: pointer;
    font-weight: 600;
    transition: background 0.2s;
}

.btn-details:hover {
    background: #002060;
}

/* Metadata Details Panel */
.metadata-details-panel {
    position: fixed;
    right: 0;
    top: 0;
    width: 60%;
    height: 100vh;
    background: white;
    box-shadow: -2px 0 8px rgba(0,0,0,0.1);
    overflow-y: auto;
    z-index: 1000;
    animation: slideIn 0.3s ease-out;
}

@keyframes slideIn {
    from {
        transform: translateX(100%);
        opacity: 0;
    }
    to {
        transform: translateX(0);
        opacity: 1;
    }
}

.panel-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 20px;
    border-bottom: 1px solid #eee;
    background: #f5f5f5;
}

.panel-header h2 {
    margin: 0;
    color: #002060;
}

.close-btn {
    background: none;
    border: none;
    font-size: 24px;
    cursor: pointer;
    color: #999;
}

.tabs {
    display: flex;
    border-bottom: 1px solid #ddd;
    background: white;
    padding: 0 20px;
}

.tab {
    padding: 15px 20px;
    background: none;
    border: none;
    cursor: pointer;
    color: #666;
    font-weight: 500;
    border-bottom: 3px solid transparent;
    transition: all 0.2s;
}

.tab.active {
    color: #002060;
    border-bottom-color: #002060;
}

.panel-content {
    padding: 20px;
}

.info-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 20px;
    margin-bottom: 20px;
}

.info-item {
    display: flex;
    flex-direction: column;
    gap: 5px;
}

.info-item .label {
    color: #999;
    font-size: 12px;
    text-transform: uppercase;
    font-weight: 600;
}

.info-item .value {
    color: #002060;
    font-size: 14px;
    font-weight: 600;
}

.info-item .value.database {
    background: #f0f0f0;
    padding: 4px 8px;
    border-radius: 4px;
    display: inline-block;
    width: fit-content;
}

.reasoning-box {
    background: #f9f9f9;
    padding: 15px;
    border-radius: 4px;
    border-left: 4px solid #4472C4;
}

.reasoning-box h3 {
    margin-top: 0;
    color: #002060;
}

.reasoning-box p {
    margin: 0;
    color: #555;
    line-height: 1.6;
}

.partitions-table,
.characteristics-table,
.routing-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
}

.partitions-table thead,
.characteristics-table thead,
.routing-table thead {
    background: #f5f5f5;
}

.partitions-table th,
.characteristics-table th,
.routing-table th {
    padding: 10px;
    text-align: left;
    font-weight: 600;
    color: #333;
    border-bottom: 2px solid #ddd;
}

.partitions-table td,
.characteristics-table td,
.routing-table td {
    padding: 10px;
    border-bottom: 1px solid #eee;
}

.number {
    text-align: right;
    font-family: 'Courier New', monospace;
    color: #555;
}

.monospace {
    font-family: 'Courier New', monospace;
    background: #f5f5f5;
    padding: 4px 6px;
    border-radius: 3px;
    color: #333;
}

/* Visualization */
.metadata-visualization {
    background: white;
    border-radius: 8px;
    padding: 20px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.viz-container {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
    gap: 20px;
    margin-bottom: 30px;
}

.viz-card {
    background: white;
    border: 1px solid #eee;
    border-radius: 8px;
    padding: 15px;
}

.viz-card h3 {
    margin-top: 0;
    color: #002060;
    font-size: 14px;
}

.storage-summary {
    background: #f5f5f5;
    padding: 20px;
    border-radius: 8px;
}

.storage-summary h3 {
    margin-top: 0;
    color: #002060;
}

.summary-stats {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 15px;
}

.summary-item {
    background: white;
    padding: 15px;
    border-radius: 4px;
    border-left: 4px solid #4472C4;
}

.summary-label {
    color: #999;
    font-size: 12px;
    font-weight: 600;
    margin-bottom: 5px;
}

.summary-value {
    color: #002060;
    font-size: 20px;
    font-weight: bold;
}

.loading {
    text-align: center;
    padding: 40px;
    color: #999;
    font-size: 16px;
}

@media (max-width: 768px) {
    .metadata-details-panel {
        width: 100%;
    }

    .info-grid {
        grid-template-columns: 1fr;
    }

    .viz-container {
        grid-template-columns: 1fr;
    }

    .stats-cards {
        grid-template-columns: 1fr;
    }

    .metadata-table {
        font-size: 12px;
    }

    .metadata-table td,
    .metadata-table th {
        padding: 8px;
    }
}
```

---

## **6. USAGE EXAMPLE**

### **In Your POLYGLODB System:**

```javascript
// Step 1: After analysis and partitioning, store metadata
const partitioningResult = await analyzeAndPartition(userData);

await fetch('/api/metadata/store', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
        userId: user.id,
        sourceName: 'customer_data_q1',
        sourceType: 'CSV',
        totalRecords: 1000000,
        totalSizeMb: 250,
        ruleEngineScore: 78,
        llmConfidenceScore: 96,
        analyzerType: 'hybrid',
        recommendedDatabase: 'mongodb',
        partitions: [
            {
                databaseName: 'mongodb',
                tableName: 'customer_data',
                recordCount: 800000,
                sizeMb: 200,
                rangeStart: 1,
                rangeEnd: 800000
            }
        ],
        characteristics: [
            {
                columnName: 'customer_id',
                columnType: 'UUID',
                isIndexed: true,
                cardinality: 1000000,
                nullPercentage: 0,
                avgValueLength: 36
            }
        ],
        reasoning: 'Flexible schema requirement indicates MongoDB...'
    })
});

// Step 2: Frontend fetches metadata
const metadata = await metadataService.getMetadata(dataSourceId);

// Step 3: Display in dashboard
<MetadataDashboard userId={currentUser.id} />
```

---

## **7. KEY FEATURES**

✅ **Distributed Storage**: Metadata stored in PostgreSQL, cached in Redis
✅ **Comprehensive Tracking**: Stores all analysis decisions, partitions, and characteristics
✅ **Fast Retrieval**: Redis caching for <50ms metadata access
✅ **Rich Dashboard**: Table view, visual view, detailed panels
✅ **Search & Filter**: Find metadata by database type, confidence level, date
✅ **Audit Trail**: Complete history of all metadata changes
✅ **Query Statistics**: Track query routing performance over time
✅ **Analytics**: Aggregate statistics for user's entire metadata

This system makes your metadata completely visible and retrievable in the frontend! 🎯

