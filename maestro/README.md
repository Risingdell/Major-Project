# MAESTRO UI and Data Import

This folder provides a simple Express-based UI for creating databases and importing CSV/JSON data files into PostgreSQL, MongoDB, Elasticsearch, or a local JSON placeholder.

## Setup

1. Install dependencies:
```bash
npm install
```

2. Start the local database services with Docker Compose:
```bash
docker compose up -d
```

3. Create a `.env` file if you want to configure database connections:
```text
PORT=3000
PG_HOST=localhost
PG_PORT=5432
PG_USER=postgres
PG_PASSWORD=postgres
PG_DATABASE=postgres
MONGO_URI=mongodb://localhost:27017
ELASTICSEARCH_URL=http://localhost:9200
REDIS_URL=redis://localhost:6379
```

4. Start the server:
```bash
npm start
```

5. Open the UI in your browser:
`http://localhost:3000`

### Docker services
- PostgreSQL: `localhost:5432`
- MongoDB: `localhost:27017`
- Elasticsearch: `localhost:9200`
- Redis: `localhost:6379`

## Features

- Create a new PostgreSQL database, MongoDB database, or Elasticsearch index.
- Upload a CSV or JSON file and import it into your target database.
- Store a local JSON file if you do not have a database service available.
- View import/create metadata at `/metadata`.
