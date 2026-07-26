const fs = require('fs');
const path = require('path');
const { Client } = require('pg');
const { MongoClient } = require('mongodb');
const { Client: ESClient } = require('@elastic/elasticsearch');
const dotenv = require('dotenv');

dotenv.config({ path: path.join(__dirname, '.env') });
dotenv.config({ path: path.join(__dirname, '.env.example') });

const DATA_DIR = path.join(__dirname, 'data');
const METADATA_FILE = path.join(DATA_DIR, 'metadata.json');

if (!fs.existsSync(DATA_DIR)) {
  fs.mkdirSync(DATA_DIR, { recursive: true });
}

function saveMetadata(metadata) {
  fs.writeFileSync(METADATA_FILE, JSON.stringify(metadata, null, 2), 'utf8');
}

function loadMetadata() {
  if (!fs.existsSync(METADATA_FILE)) {
    return { databases: [], imports: [] };
  }
  return JSON.parse(fs.readFileSync(METADATA_FILE, 'utf8'));
}

function buildMetadataSummary(metadata = {}) {
  const databases = metadata.databases || [];
  const imports = metadata.imports || [];
  const allOperations = [...databases, ...imports];

  return {
    totalDatabases: databases.length,
    totalImports: imports.length,
    createdDatabases: databases.filter(item => item.status === 'created').length,
    failedOperations: allOperations.filter(item => item.status === 'error').length > 0 ? 1 : 0,
    localPlacements: imports.filter(item => item.status === 'local').length,
    lastUpdated: new Date().toISOString(),
  };
}

function inferRoutingRecommendation({ rows = [], originalName = '' } = {}) {
  const sampleText = JSON.stringify(rows.slice(0, 5)).toLowerCase();
  const isSearchHeavy = /title|content|description|text|search|article|document/.test(sampleText) || originalName.toLowerCase().includes('search');
  const isTransactional = /order|customer|invoice|payment|user|account/.test(sampleText);

  if (isSearchHeavy) {
    return {
      target: 'elasticsearch',
      reason: 'Search-oriented fields suggest Elasticsearch for fast text retrieval.',
      confidence: 'high',
    };
  }

  if (isTransactional) {
    return {
      target: 'postgres',
      reason: 'Transactional records fit a relational store with strong consistency.',
      confidence: 'medium',
    };
  }

  return {
    target: 'mongodb',
    reason: 'Flexible document data is a strong fit for MongoDB.',
    confidence: 'medium',
  };
}

function buildMetadataTable(metadata = {}) {
  const databases = metadata.databases || [];
  const imports = metadata.imports || [];

  return [
    ...databases.map(item => ({
      type: 'database',
      name: item.dbName,
      target: item.dbType,
      status: item.status,
      message: item.message,
      timestamp: item.createdAt || item.importedAt,
    })),
    ...imports.map(item => ({
      type: 'import',
      name: item.dbName,
      target: item.dbType,
      status: item.status,
      message: item.message,
      timestamp: item.importedAt || item.createdAt,
      rowCount: item.rowCount,
    })),
  ].sort((a, b) => new Date(b.timestamp || 0) - new Date(a.timestamp || 0));
}

async function createDatabase({ dbType, dbName, collectionName }) {
  const metadata = loadMetadata();
  const record = { dbType, dbName, collectionName: collectionName || null, createdAt: new Date().toISOString(), status: 'pending' };

  try {
    if (dbType === 'postgres') {
      const client = new Client({
        host: process.env.PG_HOST || 'localhost',
        port: Number(process.env.PG_PORT || 5432),
        user: process.env.PG_USER || 'postgres',
        password: process.env.PG_PASSWORD || '',
        database: process.env.PG_DATABASE || 'postgres',
      });
      await client.connect();
      await client.query(`CREATE DATABASE ${dbName}`);
      await client.end();
      record.status = 'created';
      record.message = `PostgreSQL database '${dbName}' created successfully.`;
    } else if (dbType === 'mongodb') {
      const uri = process.env.MONGO_URI || 'mongodb://localhost:27017';
      const client = new MongoClient(uri);
      await client.connect();
      const db = client.db(dbName);
      if (collectionName) {
        await db.createCollection(collectionName);
      }
      await client.close();
      record.status = 'created';
      record.message = `MongoDB database '${dbName}' created successfully.`;
    } else if (dbType === 'elasticsearch') {
      const client = new ESClient({ node: process.env.ELASTICSEARCH_URL || 'http://localhost:9200' });
      await client.indices.create({ index: dbName });
      record.status = 'created';
      record.message = `Elasticsearch index '${dbName}' created successfully.`;
    } else {
      record.status = 'local';
      record.message = 'Local metadata placeholder created for unsupported dbType.';
    }
  } catch (error) {
    record.status = 'error';
    record.message = error.message;
  }

  metadata.databases = metadata.databases || [];
  metadata.databases.push(record);
  saveMetadata(metadata);
  return record;
}

function parseCsv(contents) {
  const lines = contents.trim().split(/\r?\n/).map(line => line.trim());
  if (!lines.length) return [];
  const headers = lines[0].split(',').map(header => header.trim());
  return lines.slice(1).map(line => {
    const values = line.split(',').map(value => value.trim());
    const row = {};
    headers.forEach((header, idx) => {
      row[header] = values[idx] || null;
    });
    return row;
  });
}

function parseJson(contents) {
  const parsed = JSON.parse(contents);
  if (Array.isArray(parsed)) return parsed;
  if (typeof parsed === 'object') return [parsed];
  throw new Error('JSON file must contain an object or array.');
}

async function importFile({ dbType, dbName, collectionName, filePath, originalName }) {
  const metadata = loadMetadata();
  const contents = fs.readFileSync(filePath, 'utf8');
  let rows = [];
  if (originalName.toLowerCase().endsWith('.json')) {
    rows = parseJson(contents);
  } else if (originalName.toLowerCase().endsWith('.csv')) {
    rows = parseCsv(contents);
  } else {
    throw new Error('Unsupported file type. Only CSV and JSON are supported.');
  }

  const record = {
    dbType,
    dbName,
    collectionName: collectionName || null,
    originalName,
    rowCount: rows.length,
    importedAt: new Date().toISOString(),
    status: 'pending',
  };

  try {
    if (dbType === 'postgres') {
      const client = new Client({
        host: process.env.PG_HOST || 'localhost',
        port: Number(process.env.PG_PORT || 5432),
        user: process.env.PG_USER || 'postgres',
        password: process.env.PG_PASSWORD || '',
        database: dbName,
      });
      await client.connect();
      const tableName = collectionName || 'imported_data';
      const keys = Object.keys(rows[0] || {});
      const columns = keys.map(key => `"${key}" TEXT`).join(', ');
      await client.query(`CREATE TABLE IF NOT EXISTS "${tableName}" (${columns})`);
      for (const row of rows) {
        const values = keys.map(key => row[key]);
        const placeholders = values.map((_, idx) => `$${idx + 1}`).join(', ');
        await client.query(`INSERT INTO "${tableName}" (${keys.map(key => `"${key}"`).join(', ')}) VALUES (${placeholders})`, values);
      }
      await client.end();
      record.status = 'imported';
      record.message = `Imported ${rows.length} rows into PostgreSQL table '${collectionName || 'imported_data'}'.`;
    } else if (dbType === 'mongodb') {
      const uri = process.env.MONGO_URI || 'mongodb://localhost:27017';
      const client = new MongoClient(uri);
      await client.connect();
      const db = client.db(dbName);
      const coll = db.collection(collectionName || 'imported_data');
      await coll.insertMany(rows);
      await client.close();
      record.status = 'imported';
      record.message = `Imported ${rows.length} documents into MongoDB collection '${collectionName || 'imported_data'}'.`;
    } else if (dbType === 'elasticsearch') {
      const client = new ESClient({ node: process.env.ELASTICSEARCH_URL || 'http://localhost:9200' });
      const index = dbName;
      const bulk = [];
      rows.forEach(row => {
        bulk.push({ index: { _index: index } });
        bulk.push(row);
      });
      await client.bulk({ refresh: true, operations: bulk });
      record.status = 'imported';
      record.message = `Imported ${rows.length} documents into Elasticsearch index '${index}'.`;
    } else {
      const localPath = path.join(DATA_DIR, `${dbName}-${collectionName || 'imported_data'}.json`);
      fs.writeFileSync(localPath, JSON.stringify(rows, null, 2), 'utf8');
      record.status = 'local';
      record.message = `Saved ${rows.length} rows to local file ${localPath}.`;
    }
  } catch (error) {
    record.status = 'error';
    record.message = error.message;
  }

  metadata.imports = metadata.imports || [];
  metadata.imports.push(record);
  saveMetadata(metadata);
  return record;
}

async function getMetadata() {
  return loadMetadata();
}

module.exports = {
  createDatabase,
  importFile,
  getMetadata,
  parseCsv,
  parseJson,
  buildMetadataSummary,
  inferRoutingRecommendation,
  buildMetadataTable,
};
