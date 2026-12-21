const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';

const NETWORK_ERROR_MESSAGE =
  'Unable to reach the study assistant API. Please check your connection or ensure the backend service is running.';

function normalizeError(err) {
  const msg = err?.message || '';
  if (
    err instanceof TypeError ||
    /failed to fetch|networkerror|load failed|fetch/i.test(msg)
  ) {
    return new Error(NETWORK_ERROR_MESSAGE);
  }
  return err instanceof Error ? err : new Error('An unexpected error occurred.');
}

async function requestJson(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch (err) {
    throw normalizeError(err);
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const detail =
      payload?.detail ||
      (response.status >= 500
        ? `Server error (${response.status}). Please try again.`
        : `Request failed (${response.status}).`);
    throw new Error(detail);
  }

  return payload;
}

export async function fetchHealth() {
  return requestJson(`${API_BASE}/health`);
}

export async function fetchDocuments() {
  return requestJson(`${API_BASE}/documents`);
}

export async function askQuestion({ question, subject, doc }) {
  const body = { question };
  if (subject) body.subject = subject;
  if (doc) body.doc = doc;
  return requestJson(`${API_BASE}/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

export async function uploadPdf({ file, subject }) {
  const form = new FormData();
  form.append('file', file);
  if (subject && subject.trim()) {
    form.append('subject', subject.trim());
  }
  return requestJson(`${API_BASE}/ingest`, {
    method: 'POST',
    body: form,
  });
}
