import React, { useEffect, useMemo, useState } from 'react';
import { askQuestion, fetchDocuments, fetchHealth, uploadPdf } from './api.js';

const STARTER_QUESTIONS = [
  {
    label: 'Coffman conditions',
    question: 'What are the four Coffman conditions required for a deadlock?',
    subject: 'Operating Systems',
  },
  {
    label: 'ACID properties',
    question: 'Explain the four ACID properties of database transactions.',
    subject: 'DBMS',
  },
  {
    label: '2NF vs 1NF',
    question: 'What distinguishes Second Normal Form (2NF) from First Normal Form (1NF)?',
    subject: 'DBMS',
  },
  {
    label: 'TLB in paging',
    question: 'What role does the Translation Lookaside Buffer (TLB) play in paging?',
    subject: 'Operating Systems',
  },
  {
    label: 'Test refusal',
    question: 'Who won the 2024 ICC T20 Cricket World Cup final match?',
    subject: '',
  },
];

const CITATION_REGEX = /(\[[^,\[\]]+?,\s*p\.\d+\])/g;

function CitedText({ text, onSelectCitation, activeTag }) {
  const paragraphs = text.split(/\n{2,}/);
  return (
    <div className="answer-prose">
      {paragraphs.map((para, pIdx) => {
        const parts = para.split(CITATION_REGEX);
        return (
          <p key={pIdx}>
            {parts.map((part, idx) => {
              if (/^\[[^,\[\]]+?,\s*p\.\d+\]$/.test(part)) {
                const isActive = activeTag === part;
                return (
                  <button
                    key={idx}
                    type="button"
                    className={`cite-chip ${isActive ? 'is-active' : ''}`}
                    onClick={() => onSelectCitation(part)}
                    title="Click to inspect source chunk"
                  >
                    {part}
                  </button>
                );
              }
              return <React.Fragment key={idx}>{part}</React.Fragment>;
            })}
          </p>
        );
      })}
    </div>
  );
}

export default function App() {
  const [health, setHealth] = useState(null);
  const [docsInfo, setDocsInfo] = useState({ documents: [], subjects: [] });
  const [apiError, setApiError] = useState('');

  const [question, setQuestion] = useState('');
  const [subject, setSubject] = useState('');
  const [selectedDoc, setSelectedDoc] = useState('');
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState('');
  const [result, setResult] = useState(null);
  const [expandedChunks, setExpandedChunks] = useState({});
  const [activeTag, setActiveTag] = useState('');

  const [uploadFile, setUploadFile] = useState(null);
  const [uploadSubject, setUploadSubject] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState(null);

  const loadWorkspace = async () => {
    try {
      const [h, d] = await Promise.all([fetchHealth(), fetchDocuments()]);
      setHealth(h);
      setDocsInfo(d);
      setApiError('');
    } catch (err) {
      setApiError(
        `Backend unreachable (${err.message}). Start FastAPI with: uvicorn app.main:app --reload`,
      );
    }
  };

  useEffect(() => {
    loadWorkspace();
  }, []);

  const filteredDocs = useMemo(() => {
    if (!subject) return docsInfo.documents;
    return docsInfo.documents.filter((d) => d.subject === subject);
  }, [docsInfo.documents, subject]);

  const handleSubjectChange = (nextSubject) => {
    setSubject(nextSubject);
    if (
      selectedDoc &&
      nextSubject &&
      !docsInfo.documents.some((d) => d.doc === selectedDoc && d.subject === nextSubject)
    ) {
      setSelectedDoc('');
    }
  };

  const runQuery = async (qText, subj = subject, doc = selectedDoc) => {
    const trimmed = qText.trim();
    if (trimmed.length < 2) {
      setAskError('Please enter at least 2 characters.');
      return;
    }
    setAsking(true);
    setAskError('');
    setActiveTag('');
    try {
      const data = await askQuestion({
        question: trimmed,
        subject: subj || undefined,
        doc: doc || undefined,
      });
      setResult(data);
      // Expand first cited chunk by default for fast verification.
      const nextExpanded = {};
      if (data.citations?.length > 0) {
        nextExpanded[data.citations[0].chunk_id] = true;
      }
      setExpandedChunks(nextExpanded);
    } catch (err) {
      setAskError(err.message);
    } finally {
      setAsking(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    runQuery(question);
  };

  const handleStarterClick = (starter) => {
    setQuestion(starter.question);
    setSubject(starter.subject);
    setSelectedDoc('');
    runQuery(starter.question, starter.subject, '');
  };

  const handleCitationClick = (tag) => {
    if (!result) return;
    setActiveTag(tag);
    const matchingSources = result.sources.filter(
      (s) => `[${s.doc}, p.${s.page}]` === tag,
    );
    if (matchingSources.length > 0) {
      setExpandedChunks((prev) => {
        const next = { ...prev };
        for (const s of matchingSources) {
          next[s.chunk_id] = true;
        }
        return next;
      });
      const el = document.getElementById(`chunk-${matchingSources[0].chunk_id}`);
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  };

  const toggleChunk = (chunkId) => {
    setExpandedChunks((prev) => ({ ...prev, [chunkId]: !prev[chunkId] }));
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!uploadFile) {
      setUploadMessage({ kind: 'error', text: 'Select a PDF file first.' });
      return;
    }
    setUploading(true);
    setUploadMessage(null);
    try {
      const resp = await uploadPdf({ file: uploadFile, subject: uploadSubject });
      setUploadMessage({
        kind: 'success',
        text: `Indexed ${resp.document.doc} (${resp.document.pages} pages, ${resp.document.chunks} chunks) under ${resp.document.subject}.`,
      });
      setUploadFile(null);
      setUploadSubject('');
      e.target.reset();
      await loadWorkspace();
    } catch (err) {
      setUploadMessage({ kind: 'error', text: err.message });
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="page-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">BSc. CSIT Revision Workspace</p>
          <h1>CSIT Study Assistant</h1>
          <p className="subtitle">
            Ask questions over your course PDFs. Every claim cites an exact page and refuses what is not in the notes.
          </p>
        </div>
        <div className="status-strip">
          <span className={`status-dot ${health ? 'online' : 'offline'}`} />
          <div>
            <strong>{health ? 'API Connected' : 'Offline'}</strong>
            <p className="status-meta">
              {health
                ? `${health.total_docs} docs · ${health.total_pages} pages · ${health.total_chunks} chunks`
                : 'Waiting for backend'}
            </p>
            {health && (
              <p className="status-meta">
                mode: <code>{health.llm_mode}</code> · threshold: <code>{health.refusal_threshold}</code>
              </p>
            )}
          </div>
        </div>
      </header>

      {apiError && <div className="banner banner-error">{apiError}</div>}

      <main className="layout-grid">
        <section className="main-column">
          <div className="card">
            <div className="filter-row">
              <div className="filter-group">
                <span className="filter-label">Subject</span>
                <div className="pill-row">
                  <button
                    type="button"
                    className={`pill ${subject === '' ? 'is-active' : ''}`}
                    onClick={() => handleSubjectChange('')}
                  >
                    All
                  </button>
                  {docsInfo.subjects.map((subj) => (
                    <button
                      key={subj}
                      type="button"
                      className={`pill ${subject === subj ? 'is-active' : ''}`}
                      onClick={() => handleSubjectChange(subj)}
                    >
                      {subj}
                    </button>
                  ))}
                </div>
              </div>

              <div className="filter-group doc-select-group">
                <label className="filter-label" htmlFor="doc-filter">
                  Document
                </label>
                <select
                  id="doc-filter"
                  value={selectedDoc}
                  onChange={(e) => setSelectedDoc(e.target.value)}
                >
                  <option value="">All documents</option>
                  {filteredDocs.map((d) => (
                    <option key={d.doc} value={d.doc}>
                      {d.doc} ({d.pages}p)
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <form className="ask-form" onSubmit={handleSubmit}>
              <label htmlFor="question-input" className="sr-only">
                Ask a question
              </label>
              <textarea
                id="question-input"
                rows={3}
                placeholder="Ask a question from your OS or DBMS notes, e.g. 'How does Banker's algorithm avoid deadlocks?'"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
              />
              <div className="ask-actions">
                <div className="starter-row">
                  <span className="starter-label">Try:</span>
                  {STARTER_QUESTIONS.map((s) => (
                    <button
                      key={s.label}
                      type="button"
                      className="starter-chip"
                      onClick={() => handleStarterClick(s)}
                    >
                      {s.label}
                    </button>
                  ))}
                </div>
                <button type="submit" className="btn-primary" disabled={asking}>
                  {asking ? 'Searching notes…' : 'Ask notes'}
                </button>
              </div>
            </form>

            {askError && <div className="banner banner-error compact">{askError}</div>}
          </div>

          {result && (
            <div className={`card result-card ${result.refused ? 'is-refusal' : ''}`}>
              <div className="result-header">
                <span className={`badge ${result.refused ? 'badge-refusal' : 'badge-ok'}`}>
                  {result.refused ? 'Refused — out of scope' : 'Grounded Answer'}
                </span>
                <span className="score-meta">
                  best score <strong>{result.best_score.toFixed(4)}</strong> / threshold{' '}
                  <strong>{result.threshold.toFixed(2)}</strong>
                  {result.mode && ` · ${result.mode}`}
                </span>
              </div>

              {result.warnings?.length > 0 && (
                <div className="banner banner-warn compact">
                  {result.warnings.map((w, i) => (
                    <div key={i}>{w}</div>
                  ))}
                </div>
              )}

              {result.refused ? (
                <div className="refusal-box">
                  <h2>{result.answer}</h2>
                  <p>
                    The top similarity score ({result.best_score.toFixed(4)}) fell below the refusal threshold ({result.threshold.toFixed(2)}).
                    Try loosening the subject/document filter, rephrasing with textbook terms, or uploading the relevant chapter PDF.
                  </p>
                </div>
              ) : (
                <>
                  <CitedText
                    text={result.answer}
                    onSelectCitation={handleCitationClick}
                    activeTag={activeTag}
                  />

                  <div className="citations-bar">
                    <span className="filter-label">Verified citations</span>
                    <div className="pill-row">
                      {result.citations.map((c) => (
                        <button
                          key={c.chunk_id}
                          type="button"
                          className={`cite-chip ${activeTag === c.tag ? 'is-active' : ''}`}
                          onClick={() => handleCitationClick(c.tag)}
                        >
                          {c.tag}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="sources-section">
                    <h3>Retrieved source passages ({result.sources.length})</h3>
                    {result.sources.map((src) => {
                      const tag = `[${src.doc}, p.${src.page}]`;
                      const isOpen = Boolean(expandedChunks[src.chunk_id]);
                      const isHighlighted = activeTag === tag;
                      return (
                        <div
                          key={src.chunk_id}
                          id={`chunk-${src.chunk_id}`}
                          className={`source-item ${isHighlighted ? 'is-highlighted' : ''}`}
                        >
                          <button
                            type="button"
                            className="source-toggle"
                            onClick={() => toggleChunk(src.chunk_id)}
                            aria-expanded={isOpen}
                          >
                            <span className="source-title">
                              <strong>{src.doc}</strong> · Page {src.page}
                              <span className="subject-tag">{src.subject}</span>
                            </span>
                            <span className="source-score">
                              score {src.score.toFixed(4)} {isOpen ? '▾' : '▸'}
                            </span>
                          </button>
                          {isOpen && (
                            <div className="source-body">
                              <p>{src.text}</p>
                              <span className="chunk-id">chunk: {src.chunk_id}</span>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </>
              )}
            </div>
          )}
        </section>

        <aside className="side-column">
          <div className="card">
            <h2>Indexed Notes</h2>
            {docsInfo.documents.length === 0 ? (
              <p className="muted">No PDFs indexed yet.</p>
            ) : (
              <ul className="doc-list">
                {docsInfo.documents.map((doc) => (
                  <li key={doc.sha256} className="doc-item">
                    <div>
                      <strong>{doc.doc}</strong>
                      <div className="doc-meta">
                        <span className="subject-tag">{doc.subject}</span>
                        <span>
                          {doc.pages} pages · {doc.chunks} chunks
                        </span>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="card">
            <h2>Upload Course PDF</h2>
            <p className="muted small">
              Text-based PDFs only. Duplicates are blocked by SHA-256 hash and scanned/image-only files are rejected cleanly.
            </p>
            <form className="upload-form" onSubmit={handleUpload}>
              <label className="field">
                <span className="filter-label">PDF file</span>
                <input
                  type="file"
                  accept="application/pdf,.pdf"
                  onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                />
              </label>
              <label className="field">
                <span className="filter-label">Subject (optional)</span>
                <input
                  type="text"
                  placeholder="e.g. Computer Networks"
                  value={uploadSubject}
                  onChange={(e) => setUploadSubject(e.target.value)}
                />
              </label>
              <button type="submit" className="btn-secondary" disabled={uploading}>
                {uploading ? 'Indexing…' : 'Upload & Index'}
              </button>
            </form>
            {uploadMessage && (
              <div
                className={`banner compact ${
                  uploadMessage.kind === 'error' ? 'banner-error' : 'banner-ok'
                }`}
              >
                {uploadMessage.text}
              </div>
            )}
          </div>
        </aside>
      </main>
    </div>
  );
}
