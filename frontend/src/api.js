const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';

async function parseJsonOrThrow(response) {
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const detail = payload?.detail || `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return payload;
}

export async function fetchHealth() {
  const res = await fetch(`${API_BASE}/health`);
  return parseJsonOrThrow(res);
}

export async function fetchDocuments() {
  const res = await fetch(`${API_BASE}/documents`);
  return parseJsonOrThrow(res);
}

export async function askQuestion({ question, subject, doc }) {
  const body = { question };
  if (subject) body.subject = subject;
  if (doc) body.doc = doc;
  const res = await fetch(`${API_BASE}/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return parseJsonOrThrow(res);
}

export async function uploadPdf({ file, subject }) {
  const form = new FormData();
  form.append('file', file);
  if (subject && subject.trim()) {
    form.append('subject', subject.trim());
  }
  const res = await fetch(`${API_BASE}/ingest`, {
    method: 'POST',
    body: form,
  });
  return parseJsonOrThrow(res);
}
