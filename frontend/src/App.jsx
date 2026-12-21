import React, { useEffect, useMemo, useRef, useState } from 'react';
import { askQuestion, fetchDocuments, fetchHealth, uploadPdf } from './api.js';

const STARTER_QUESTIONS = [
  {
    label: 'Coffman conditions',
    question: 'What are the four Coffman conditions required for a deadlock?',
    subject: 'Operating Systems',
    kind: 'in-scope',
  },
  {
    label: 'ACID properties',
    question: 'Explain the four ACID properties of database transactions.',
    subject: 'DBMS',
    kind: 'in-scope',
  },
  {
    label: '2NF vs 1NF',
    question: 'What distinguishes Second Normal Form (2NF) from First Normal Form (1NF)?',
    subject: 'DBMS',
    kind: 'in-scope',
  },
  {
    label: 'TLB in paging',
    question: 'What role does the Translation Lookaside Buffer (TLB) play in paging?',
    subject: 'Operating Systems',
    kind: 'in-scope',
  },
  {
    label: 'Test refusal (out-of-scope)',
    question: 'Who won the 2024 ICC T20 Cricket World Cup final match?',
    subject: '',
    kind: 'out-of-scope',
  },
];

const SUBJECT_LABELS = {
  'Operating Systems': 'OS',
  DBMS: 'DBMS',
};

function formatSubjectLabel(subj) {
  return SUBJECT_LABELS[subj] || subj;
}

function formatFileSize(bytes) {
  if (!bytes && bytes !== 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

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
                    title="Click to highlight and expand matching source passage"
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
  const [retrying, setRetrying] = useState(false);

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
  const fileInputRef = useRef(null);

  const loadWorkspace = async () => {
    setRetrying(true);
    try {
      const [h, d] = await Promise.all([fetchHealth(), fetchDocuments()]);
      setHealth(h);
      setDocsInfo(d);
      setApiError('');
    } catch (err) {
      setHealth(null);
      setApiError(err.message);
    } finally {
      setRetrying(false);
    }
  };

  useEffect(() => {
    loadWorkspace();
  }, []);

  const subjectOptions = useMemo(() => {
    const base = docsInfo.subjects?.length ? docsInfo.subjects : ['Operating Systems', 'DBMS'];
    // Order Operating Systems (OS) before DBMS, then any additional subjects alphabetically
    const priority = { 'Operating Systems': 0, DBMS: 1 };
    return [...base].sort((a, b) => {
      const pa = priority[a] ?? 99;
      const pb = priority[b] ?? 99;
      if (pa !== pb) return pa - pb;
      return a.localeCompare(b);
    });
  }, [docsInfo.subjects]);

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
      setAskError('Please enter at least 2 characters to search your notes.');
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

  const handleTextareaKeyDown = (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      e.preventDefault();
      if (!asking) runQuery(question);
    }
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
      requestAnimationFrame(() => {
        const el = document.getElementById(`chunk-${matchingSources[0].chunk_id}`);
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      });
    }
  };

  const toggleChunk = (chunkId) => {
    setExpandedChunks((prev) => ({ ...prev, [chunkId]: !prev[chunkId] }));
  };

  const handleSidebarDocClick = (doc) => {
    if (selectedDoc === doc.doc) {
      setSelectedDoc('');
    } else {
      setSubject(doc.subject);
      setSelectedDoc(doc.doc);
    }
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
      if (fileInputRef.current) fileInputRef.current.value = '';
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
        <div className="brand-block">
          <div className="brand-badge" aria-hidden="true">
            <span>CS</span>
          </div>
          <div>
            <p className="eyebrow">BSc. CSIT Revision Workspace</p>
            <h1>CSIT Study Assistant</h1>
            <p className="subtitle">
              Grounded Q&amp;A over your course PDFs. Every claim cites an exact page and refuses what isn&apos;t in the notes.
            </p>
          </div>
        </div>

        <div className="status-strip">
          <span className={`status-dot ${health ? 'online' : 'offline'}`} />
          <div className="status-content">
            <div className="status-title-row">
              <strong>{health ? 'API Connected' : 'API Offline'}</strong>
              {health && <span className="status-pill">{health.llm_mode}</span>}
            </div>
            <p className="status-meta">
              {health
                ? `${health.total_docs} docs · ${health.total_pages} pages · ${health.total_chunks} chunks`
                : 'Backend status unavailable'}
            </p>
            {health && (
              <p className="status-meta">
                refusal threshold: <code>{health.refusal_threshold}</code>
              </p>
            )}
          </div>
        </div>
      </header>

      {apiError && (
        <div className="banner banner-error banner-with-action" role="alert">
          <span>{apiError}</span>
          <button
            type="button"
            className="btn-ghost-sm"
            onClick={loadWorkspace}
            disabled={retrying}
          >
            {retrying ? 'Retrying…' : 'Retry'}
          </button>
        </div>
      )}

      <main className="layout-grid">
        <section className="main-column">
          <div className="card query-card">
            <div className="filter-row">
              <div className="filter-group">
                <span className="filter-label">Subject</span>
                <div className="pill-row" role="group" aria-label="Filter by subject">
                  <button
                    type="button"
                    className={`pill ${subject === '' ? 'is-active' : ''}`}
                    onClick={() => handleSubjectChange('')}
                  >
                    All
                  </button>
                  {subjectOptions.map((subj) => (
                    <button
                      key={subj}
                      type="button"
                      className={`pill ${subject === subj ? 'is-active' : ''}`}
                      onClick={() => handleSubjectChange(subj)}
                      title={subj}
                    >
                      {formatSubjectLabel(subj)}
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
                onKeyDown={handleTextareaKeyDown}
              />
              <div className="ask-actions">
                <div className="starter-row">
                  <span className="starter-label">Try:</span>
                  {STARTER_QUESTIONS.map((s) => (
                    <button
                      key={s.label}
                      type="button"
                      className={`starter-chip ${s.kind === 'out-of-scope' ? 'is-refusal-test' : ''}`}
                      onClick={() => handleStarterClick(s)}
                      title={s.question}
                    >
                      {s.label}
                    </button>
                  ))}
                </div>
                <div className="submit-group">
                  <span className="shortcut-hint">Ctrl + Enter</span>
                  <button type="submit" className="btn-primary" disabled={asking}>
                    {asking ? 'Searching notes…' : 'Ask notes'}
                  </button>
                </div>
              </div>
            </form>

            {askError && (
              <div className="banner banner-error compact" role="alert">
                {askError}
              </div>
            )}
          </div>

          {!result && !asking && (
            <div className="card empty-state-card">
              <p className="empty-title">Ready to study</p>
              <p className="muted small">
                Select a starter prompt above or ask your own question. Answers include clickable{' '}
                <code>[doc, p.N]</code> citations linked directly to the retrieved textbook passages.
              </p>
            </div>
          )}

          {result && (
            <article className={`card result-card ${result.refused ? 'is-refusal' : 'is-grounded'}`}>
              <div className="result-header">
                <span className={`badge ${result.refused ? 'badge-refusal' : 'badge-ok'}`}>
                  {result.refused ? 'Refused — Out of Scope' : 'Grounded Answer'}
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
                    The top similarity score (<code>{result.best_score.toFixed(4)}</code>) fell below
                    the refusal threshold (<code>{result.threshold.toFixed(2)}</code>). Try loosening
                    your subject/document filter, rephrasing with textbook terms, or uploading the
                    relevant chapter PDF.
                  </p>
                </div>
              ) : (
                <>
                  <CitedText
                    text={result.answer}
                    onSelectCitation={handleCitationClick}
                    activeTag={activeTag}
                  />

                  {result.citations?.length > 0 && (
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
                  )}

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
                          className={`source-item ${isHighlighted ? 'is-highlighted' : ''} ${
                            isOpen ? 'is-open' : ''
                          }`}
                        >
                          <button
                            type="button"
                            className="source-toggle"
                            onClick={() => toggleChunk(src.chunk_id)}
                            aria-expanded={isOpen}
                          >
                            <span className="source-title">
                              <strong>{src.doc}</strong>
                              <span className="page-pill">p.{src.page}</span>
                              <span className="subject-tag">
                                {formatSubjectLabel(src.subject)}
                              </span>
                            </span>
                            <span className="source-score">
                              score {src.score.toFixed(4)}
                              <span className="chevron" aria-hidden="true">
                                {isOpen ? '▾' : '▸'}
                              </span>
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
            </article>
          )}
        </section>

        <aside className="side-column">
          <div className="card">
            <div className="card-header-row">
              <h2>Indexed Notes</h2>
              <span className="count-badge">{docsInfo.documents.length}</span>
            </div>
            {docsInfo.documents.length === 0 ? (
              <p className="muted small">No PDFs indexed yet.</p>
            ) : (
              <ul className="doc-list">
                {docsInfo.documents.map((doc) => {
                  const isSelected = selectedDoc === doc.doc;
                  return (
                    <li key={doc.sha256}>
                      <button
                        type="button"
                        className={`doc-item ${isSelected ? 'is-selected' : ''}`}
                        onClick={() => handleSidebarDocClick(doc)}
                        title={
                          isSelected
                            ? 'Click to clear document filter'
                            : `Filter questions to ${doc.doc}`
                        }
                      >
                        <span className="doc-name">{doc.doc}</span>
                        <div className="doc-meta">
                          <span className="subject-tag">
                            {formatSubjectLabel(doc.subject)}
                          </span>
                          <span>
                            {doc.pages}p · {doc.chunks} chunks
                          </span>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="card">
            <h2>Upload Course PDF</h2>
            <p className="muted small">
              Text-based PDFs only. Duplicates are blocked by SHA-256 hash and scanned/image-only
              files are rejected cleanly.
            </p>
            <form className="upload-form" onSubmit={handleUpload}>
              <div className="field">
                <span className="filter-label">PDF file</span>
                <label className="file-dropzone" htmlFor="pdf-upload-input">
                  <input
                    id="pdf-upload-input"
                    ref={fileInputRef}
                    type="file"
                    accept="application/pdf,.pdf"
                    className="sr-only"
                    onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                  />
                  {uploadFile ? (
                    <span className="file-selected">
                      <strong>{uploadFile.name}</strong>
                      <span className="file-size">{formatFileSize(uploadFile.size)}</span>
                    </span>
                  ) : (
                    <span className="file-placeholder">Choose a PDF file…</span>
                  )}
                </label>
              </div>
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
                role="status"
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
