const express = require('express');
const path = require('path');
const fs = require('fs');
const multer = require('multer');
const dotenv = require('dotenv');
const { createDatabase, importFile, getMetadata, buildMetadataSummary, buildMetadataTable, inferRoutingRecommendation, parseCsv, parseJson } = require('./database-service');
const { buildGeminiPrompt, parseGeminiRecommendation, callGemini } = require('./gemini-service');

dotenv.config({ path: path.join(__dirname, '.env') });
dotenv.config({ path: path.join(__dirname, '.env.example') });

const app = express();
const upload = multer({ dest: path.join(__dirname, 'uploads') });

app.use(express.urlencoded({ extended: true }));
app.use(express.json());
app.use('/static', express.static(path.join(__dirname, 'public')));

app.get('/', (req, res) => {
  res.sendFile(path.join(__dirname, 'views', 'index.html'));
});

app.post('/database/create', async (req, res) => {
  try {
    const { dbType, dbName, collectionName } = req.body;
    if (!dbType || !dbName) {
      return res.status(400).json({ success: false, message: 'Database type and name are required.' });
    }
    const result = await createDatabase({ dbType, dbName, collectionName });
    res.json({ success: true, message: 'Database request completed.', data: result });
  } catch (error) {
    console.error(error);
    res.status(500).json({ success: false, message: `Error creating database: ${error.message}` });
  }
});

app.post('/database/import', upload.single('datasetFile'), async (req, res) => {
  try {
    const { dbType, dbName, collectionName } = req.body;
    if (!req.file) {
      return res.status(400).json({ success: false, message: 'Please upload a JSON or CSV file.' });
    }
    const result = await importFile({
      dbType,
      dbName,
      collectionName,
      filePath: req.file.path,
      originalName: req.file.originalname,
    });
    res.json({ success: true, message: 'Data import completed.', data: result });
  } catch (error) {
    console.error(error);
    res.status(500).json({ success: false, message: `Error importing data: ${error.message}` });
  }
});

app.get('/metadata', async (req, res) => {
  try {
    const metadata = await getMetadata();
    res.json(metadata);
  } catch (error) {
    console.error(error);
    res.status(500).json({ error: error.message });
  }
});

app.get('/metadata/summary', async (req, res) => {
  try {
    const metadata = await getMetadata();
    res.json(buildMetadataSummary(metadata));
  } catch (error) {
    console.error(error);
    res.status(500).json({ error: error.message });
  }
});

app.get('/metadata/table', async (req, res) => {
  try {
    const metadata = await getMetadata();
    res.json(buildMetadataTable(metadata));
  } catch (error) {
    console.error(error);
    res.status(500).json({ error: error.message });
  }
});

app.post('/routing/recommend', async (req, res) => {
  try {
    const { rows, originalName, content } = req.body;
    let parsedRows = [];

    if (content) {
      const lowerName = (originalName || '').toLowerCase();
      if (lowerName.endsWith('.json')) {
        parsedRows = parseJson(content);
      } else if (lowerName.endsWith('.csv')) {
        parsedRows = parseCsv(content);
      }
    } else if (rows) {
      parsedRows = Array.isArray(rows) ? rows : [rows];
    }

    const metadata = await getMetadata();
    const ruleBased = inferRoutingRecommendation({ rows: parsedRows, originalName });

    const apiKey = process.env.GEMINI_API_KEY;
    if (!apiKey) {
      return res.json(ruleBased);
    }

    const prompt = buildGeminiPrompt({ rows: parsedRows, originalName, metadata: { totalImports: metadata.imports?.length || 0 } });
    const responseText = await callGemini({ apiKey, prompt });
    const geminiRecommendation = parseGeminiRecommendation(responseText);

    res.json({
      ...ruleBased,
      ...geminiRecommendation,
      source: 'gemini',
      promptPreview: prompt.split('\n').slice(0, 6).join(' | '),
    });
  } catch (error) {
    console.error(error);
    res.status(500).json({ error: error.message });
  }
});

app.get('/connections/status', (req, res) => {
  res.json({
    postgres: {
      label: 'PostgreSQL',
      status: process.env.PG_HOST || process.env.PG_USER ? 'ready' : 'pending',
      detail: process.env.PG_HOST ? 'configured' : 'set PG_HOST/PG_USER to enable',
    },
    mongodb: {
      label: 'MongoDB',
      status: process.env.MONGO_URI ? 'ready' : 'pending',
      detail: process.env.MONGO_URI ? 'configured' : 'set MONGO_URI to enable',
    },
    elasticsearch: {
      label: 'Elasticsearch',
      status: process.env.ELASTICSEARCH_URL ? 'ready' : 'pending',
      detail: process.env.ELASTICSEARCH_URL ? 'configured' : 'set ELASTICSEARCH_URL to enable',
    },
  });
});

app.get('/health', (req, res) => {
  res.json({ status: 'ok' });
});

const port = process.env.PORT || 3000;
app.listen(port, () => {
  console.log(`MAESTRO UI running at http://localhost:${port}`);
});
