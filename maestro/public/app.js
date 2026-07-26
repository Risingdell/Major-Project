async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.message || data.error || 'Request failed');
  }
  return data;
}

async function loadSummary() {
  const summary = await fetchJson('/metadata/summary');
  document.getElementById('summary-databases').textContent = summary.totalDatabases;
  document.getElementById('summary-imports').textContent = summary.totalImports;
  document.getElementById('summary-created').textContent = summary.createdDatabases;
  document.getElementById('summary-failed').textContent = summary.failedOperations;
  document.getElementById('summary-local').textContent = summary.localPlacements;
  document.getElementById('summary-updated').textContent = new Date(summary.lastUpdated).toLocaleString();
}

async function loadMetadata() {
  const tableRows = await fetchJson('/metadata/table');
  const tbody = document.getElementById('metadata-table-body');
  tbody.innerHTML = '';

  if (!tableRows.length) {
    tbody.innerHTML = '<tr><td colspan="5">No metadata yet. Create a database or import a file.</td></tr>';
    return;
  }

  tableRows.forEach(row => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td>${row.type}</td>
      <td>${row.name || 'unknown'}</td>
      <td>${row.target || 'n/a'}</td>
      <td><span class="badge ${row.status}">${row.status}</span></td>
      <td>${row.message || '—'}<br/><small>${row.timestamp || 'n/a'}</small></td>
    `;
    tbody.appendChild(tr);
  });
}

async function renderConnectionStatus() {
  const statusContainer = document.getElementById('connection-status-list');
  const connections = await fetchJson('/connections/status');
  statusContainer.innerHTML = '';

  Object.values(connections).forEach(connection => {
    const badge = document.createElement('span');
    badge.className = `badge ${connection.status}`;
    badge.textContent = `${connection.label}: ${connection.status}`;
    statusContainer.appendChild(badge);
  });
}

async function requestRoutingRecommendation(file = null) {
  const fileInput = document.getElementById('datasetFile');
  const selectedFile = file || fileInput.files[0];
  if (!selectedFile) {
    return;
  }

  const text = await selectedFile.text();
  let payload = { originalName: selectedFile.name, content: text };

  try {
    const parsed = JSON.parse(text);
    payload = { rows: Array.isArray(parsed) ? parsed : [parsed], originalName: selectedFile.name };
  } catch (error) {
    payload = { originalName: selectedFile.name, content: text };
  }

  const recommendation = await fetchJson('/routing/recommend', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  const card = document.getElementById('routing-card');
  card.innerHTML = `
    <h3>Routing Recommendation</h3>
    <p><strong>Target:</strong> ${recommendation.target}</p>
    <p><strong>Confidence:</strong> ${recommendation.confidence}</p>
    <p>${recommendation.reason}</p>
  `;
}

async function handleSubmit(event) {
  event.preventDefault();
  const form = event.target;
  const formData = new FormData(form);
  const button = form.querySelector('button');
  const status = form.querySelector('.status');
  const previewFile = form.querySelector('input[type="file"]')?.files?.[0];

  button.disabled = true;
  status.textContent = 'Working...';

  try {
    const response = await fetch(form.action, {
      method: 'POST',
      body: formData,
    });
    const data = await response.json();
    if (!response.ok || !data.success) {
      throw new Error(data.message || 'Request failed');
    }
    status.textContent = data.message;
    if (form.dataset.kind === 'import' && previewFile) {
      await requestRoutingRecommendation(previewFile);
    }
    form.reset();
    await loadSummary();
    await loadMetadata();
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('form').forEach(form => {
    form.addEventListener('submit', handleSubmit);
  });

  const dropzone = document.getElementById('dropzone');
  const fileInput = document.getElementById('datasetFile');
  const dropLabel = document.getElementById('drop-label');

  ['dragenter', 'dragover'].forEach(eventName => {
    dropzone.addEventListener(eventName, event => {
      event.preventDefault();
      dropzone.classList.add('dragover');
    });
  });

  ['dragleave', 'drop'].forEach(eventName => {
    dropzone.addEventListener(eventName, event => {
      event.preventDefault();
      dropzone.classList.remove('dragover');
    });
  });

  dropzone.addEventListener('drop', event => {
    const droppedFile = event.dataTransfer.files[0];
    if (droppedFile) {
      fileInput.files = event.dataTransfer.files;
      dropLabel.textContent = droppedFile.name;
    }
  });

  fileInput.addEventListener('change', () => {
    dropLabel.textContent = fileInput.files[0] ? fileInput.files[0].name : 'Drop a CSV or JSON file here';
    if (fileInput.files[0]) {
      requestRoutingRecommendation(fileInput.files[0]).catch(() => {});
    }
  });

  renderConnectionStatus().catch(() => {});
  loadSummary().catch(() => {});
  loadMetadata().catch(() => {});
});
