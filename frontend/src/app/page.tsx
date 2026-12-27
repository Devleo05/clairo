"use client";

import { useCallback, useRef, useState } from "react";
import { buildAssumptionScenarioRows, buildCostFlow, type CostCalculation } from "./costFlow";
import { financialFields, formatINR, label, type CaseDocument, type CaseState, type DocumentReview } from "./caseDashboard";
import ReviewCheckpoint from "./ReviewCheckpoint";
import BriefingPlayer, { type Briefing } from "./BriefingPlayer";
import VoicePicker, { type VoicePickerHandle } from "./VoicePicker";
import Icon, { StatusIcon } from "./Icon";
import SankeyCostFlow from "./SankeyCostFlow";
import ThemeToggle from "./ThemeToggle";
import SelectedFiles from "./SelectedFiles";

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000").trim().replace(/\/+$/, "");

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}/api/cases${path}`, init);
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status})`);
  }
  return body;
}

function jsonPost(body: unknown): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

function CostFlowView({
  title, calculation, workflowStatus,
}: {
  title: string;
  calculation: CostCalculation;
  workflowStatus: string;
}) {
  const stages = buildCostFlow(calculation, workflowStatus);

  return (
    <section aria-label={title} className="flow">
      <h3>{title}</h3>
      <SankeyCostFlow title={title} calculation={calculation} workflowStatus={workflowStatus} />
      <ol className="flow-grid">
        {stages.map((stage, index) => (
          <li key={stage.key} className="flow-stage" data-status={stage.status}>
            <span className="flow-label">{stage.label}</span>
            <strong className={stage.amountPaise === null ? "unknown-value" : "money"}>{formatINR(stage.amountPaise)}</strong>
            <span className="status-tag" data-status={stage.status}><StatusIcon status={stage.status} />{label(stage.status)}</span>
            <span className="sr-only">{stage.detail}</span>
            {index < stages.length - 1 && <Icon name="arrow-right" className="flow-arrow" />}
          </li>
        ))}
      </ol>
      <details className="disclosure">
        <summary>View values as a table</summary>
        <table className="flow-table">
          <caption className="sr-only">{title} values and calculation status</caption>
          <thead><tr><th scope="col">Stage</th><th scope="col">Amount</th><th scope="col">Status</th></tr></thead>
          <tbody>
            {stages.map((stage) => (
              <tr key={stage.key}>
                <th scope="row">{stage.label}</th>
                <td className={stage.amountPaise === null ? undefined : "money"}>{formatINR(stage.amountPaise)}</td>
                <td className="capitalize">{label(stage.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}

function DocumentEvidence({ document, review, pending }: {
  document: CaseDocument; review?: DocumentReview; pending: boolean;
}) {
  const amount = document.stated_total_rupees?.value;
  const verified = review?.human_verified === true && !pending;
  const confirmedTotal = review?.human_confirmed_total_rupees;
  const codeList = document.candidate_codes?.flatMap(({ code }) => code.value ? [code.value] : []);
  return (
    <li>
      <details className="document-evidence">
        <summary>
          <span className="mono file-name">{document.source_filename}</span>
          <span className="evidence-status">
            <span className="status-tag" data-status={document.extraction_status}>
              <StatusIcon status={document.extraction_status} />
              {document.document_type !== "user_query" ? "Extraction: " : ""}{label(document.extraction_status)}
            </span>
            {verified && <span className="status-tag" data-status="confirmed"><Icon name="done" /> Human verified</span>}
            {pending && <span className="status-tag" data-status="pending"><Icon name="pending" /> Review open</span>}
          </span>
        </summary>
        <div className="evidence-content">
          {document.patient_name?.value && <p>Patient: {document.patient_name.value}</p>}
          {amount != null && <p>Extracted total: <strong className="money">{formatINR(amount * 100)}</strong>{document.stated_total_rupees?.page_number ? ` · Page ${document.stated_total_rupees.page_number}` : ""}</p>}
          {confirmedTotal != null && <p>Human-confirmed total: <strong className="money">{formatINR(confirmedTotal * 100)}</strong></p>}
          {!!codeList?.length && <p>CPT candidates: <span className="mono">{codeList.join(", ")}</span></p>}
          {document.findings?.map((finding, index) => finding.value && (
            <p key={index}>{finding.value}{finding.page_number ? ` · Page ${finding.page_number}` : ""}</p>
          ))}
          {document.transcript && <p>{document.transcript}</p>}
          {!document.patient_name?.value && amount == null && !codeList?.length && !document.findings?.length && !document.transcript && <p>No extracted values to show.</p>}
        </div>
      </details>
    </li>
  );
}

export default function DashboardPage() {
  const [caseState, setCaseState] = useState<CaseState | null>(null);
  const [activity, setActivity] = useState<string | null>(null);
  const [insurerScenario, setInsurerScenario] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [simLowConf, setSimLowConf] = useState(false);
  const [simMismatch, setSimMismatch] = useState(false);
  const [showAssumptions, setShowAssumptions] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [letterModal, setLetterModal] = useState<{ insurer: string; content: string } | null>(null);
  const [audioBriefing, setAudioBriefing] = useState<Briefing | null>(null);
  const [voice, setVoice] = useState<string | null>(null);
  const voicePicker = useRef<VoicePickerHandle>(null);
  const briefingMedia = useRef<HTMLAudioElement>(null);

  const chooseVoice = useCallback((selection: string) => {
    setVoice(selection);
    setAudioBriefing(null);
  }, []);

  const loading = activity !== null;
  const casePath = caseState ? `/${caseState.case_id}` : "";
  const summary = caseState?.financial_summary;
  const householdCalculation: CostCalculation | null = summary
    ? {
        status:
          summary.household.patient_responsibility_paise !== null &&
          summary.household.primary_payment_paise !== null &&
          summary.household.secondary_payment_paise !== null
            ? "estimated"
            : "cannot_determine",
        billed_paise: summary.household.billed_paise,
        primary: {
          insurer: "Primary plans",
          payment_paise: summary.household.primary_payment_paise,
        },
        secondary: {
          insurer: "Secondary plans",
          payment_paise: summary.household.secondary_payment_paise,
        },
        patient_responsibility_paise: summary.household.patient_responsibility_paise,
      }
    : null;
  const assumptionRows = buildAssumptionScenarioRows(caseState?.assumption_scenarios);

  async function perform(message: string, action: () => Promise<void>) {
    if (loading) return;
    setActivity(message);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unexpected error");
    } finally {
      setActivity(null);
    }
  }

  async function runCase(path: string, simulate = false) {
    const params = new URLSearchParams();
    params.set("assumption_mode", "true");
    if (simulate) {
      params.set("simulate_low_confidence", String(simLowConf));
      params.set("simulate_total_mismatch", String(simMismatch));
      if (insurerScenario) params.set("insurer_scenario", insurerScenario);
    }
    const state = await api<CaseState>(`${path}/run?${params}`, { method: "POST" });
    setCaseState(state);
  }

  async function uploadFiles(path: string) {
    const form = new FormData();
    selectedFiles.forEach((file) => form.append("files", file));
    await api(`${path}/documents`, { method: "POST", body: form });
    setCaseState(await api<CaseState>(path));
  }

  function runScenario() {
    void perform(selectedFiles.length ? "Uploading and processing inputs" : "Running Sen scenario", async () => {
      setCaseState(null);
      setShowAssumptions(false);
      setVoice(null);
      setLetterModal(null);
      setAudioBriefing(null);
      const { case_id } = await api<{ case_id: string }>("", jsonPost({}));
      const path = `/${case_id}`;
      if (selectedFiles.length) await uploadFiles(path);
      await runCase(path, true);
    });
  }

  function updateFiles() {
    void perform("Updating the current case", async () => {
      await uploadFiles(casePath);
      setLetterModal(null);
      setAudioBriefing(null);
      await runCase(casePath);
    });
  }

  async function resolveCheckpoint(id: string, resolution: Record<string, unknown>) {
    await perform("Saving review and resuming", async () => {
      await api(`${casePath}/checkpoints/${id}/resolve`, jsonPost({ resolution }));
      setCaseState(await api<CaseState>(casePath));
      await runCase(casePath);
    });
  }

  function fetchLetter(insurer: string) {
    void perform("Loading letter", async () => {
      setLetterModal(await api(`${casePath}/letters/${encodeURIComponent(insurer)}`));
    });
  }

  function fetchAudioTranscript() {
    void perform("Preparing briefing", async () => {
      voicePicker.current?.stop();
      setAudioBriefing(null);
      const selection = voice ? `?voice=${encodeURIComponent(voice)}` : "";
      setAudioBriefing(await api(`${casePath}/audio${selection}`, { cache: "no-store" }));
    });
  }

  function updateAuthorization(insurer: string, submitted: boolean) {
    void perform(submitted ? "Checking mock authorization" : "Submitting mock authorization", async () => {
      voicePicker.current?.stop();
      setAudioBriefing(null);
      await api(`${casePath}/preauthorizations/${encodeURIComponent(insurer)}`, submitted ? undefined : jsonPost({}));
      setCaseState(await api<CaseState>(casePath));
    });
  }

  return (
    <>
      <a className="skip-link" href="#case-workspace">Skip to case workspace</a>
      <header className="site-header">
        <div className="shell masthead">
          <div className="brand" aria-label="DuCO-Agent">
            <span className="brand-mark"><Icon name="duco-mark" /></span>
            <span>DuCO<span className="brand-suffix"> / Agent</span></span>
          </div>
          <div className="masthead-tools">
            <span className="environment-label">Fictional policy demo</span>
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main id="case-workspace" className="shell workspace">
        <div className="case-intro">
          <div className="intro-copy">
            <h1>Coverage coordination</h1>
            <p>Review a household’s medical documents and see how two insurance plans share the cost.</p>
            {!caseState && (
              <ol className="intro-steps" aria-label="Case workflow">
                <li><Icon name="file-text" /> Add case files</li>
                <li><Icon name="evidence" /> Review extracted evidence</li>
                <li><Icon name="download" /> Download results</li>
              </ol>
            )}
          </div>

          <section className="panel intake-panel" aria-labelledby="intake-heading">
            <h2 id="intake-heading">Case intake</h2>
            <label className="file-drop">
              <Icon name="upload" />
              <span>Case files<span className="file-hint">Choose all four files together: MRI PDF, estimate JPG, invoice PNG, and transcript TXT.</span></span>
              <input type="file" multiple disabled={loading} accept=".png,.jpg,.jpeg,.pdf,.txt"
                onChange={(event) => setSelectedFiles(Array.from(event.target.files || []))} />
            </label>
            <SelectedFiles files={selectedFiles} />
            <div className="intake-actions">
              <button className="button primary" onClick={runScenario} disabled={loading}>
                {selectedFiles.length ? "Run uploaded case" : "Run Sen scenario"} <Icon name="arrow-right" />
              </button>
              {caseState && selectedFiles.length > 0 && caseState.status !== "completed" && (
                <button onClick={updateFiles} disabled={loading} className="button">Upload to current case</button>
              )}
            </div>
            <details className="disclosure demo-controls">
              <summary>Demo controls</summary>
              <div>
                <label className="check-control">
                  <input type="checkbox" checked={simLowConf} onChange={(event) => setSimLowConf(event.target.checked)} disabled={loading} />
                  Simulate Low OCR Confidence
                </label>
                <label className="check-control">
                  <input type="checkbox" checked={simMismatch} onChange={(event) => setSimMismatch(event.target.checked)} disabled={loading} />
                  Simulate Total Mismatch
                </label>
                <label className="select-control">
                  Simulated insurer response
                  <select value={insurerScenario} onChange={(event) => setInsurerScenario(event.target.value)} disabled={loading}>
                    <option value="">Use configured policies</option>
                    <option value="timeout">Timeout</option>
                    <option value="lapsed">Inactive coverage</option>
                  </select>
                </label>
              </div>
            </details>
          </section>
        </div>

        <div role="status" aria-live="polite" className={activity ? "feedback busy" : "sr-only"}>
          {activity && <Icon name="activity" />}{activity || (caseState ? label(caseState.status) : "")}
        </div>
        {error && <div role="alert" className="feedback error"><Icon name="warning" /><strong>Error</strong> {error}</div>}

        {caseState && (
          <div className="results" aria-busy={loading}>
            <section className="case-strip" aria-label="Current case">
              <div><span className="meta-label">Case ID</span><span className="mono file-name">{caseState.case_id}</span></div>
              <div><span className="meta-label">Current step</span><span className="mono capitalize">{label(caseState.current_node)}</span></div>
              <span className="status-tag" data-status={caseState.status}><StatusIcon status={caseState.status} />{label(caseState.status)}</span>
            </section>

            {(caseState.status === "blocked" || caseState.status === "running") && !loading && (
              <section aria-label="Workflow recovery" className="panel warning-panel">
                <h2 className="heading-icon"><Icon name={caseState.status === "blocked" ? "blocked" : "pending"} />{caseState.status === "blocked" ? "Insurer lookup blocked" : "Workflow paused"}</h2>
                <p>{caseState.validations.filter((item) => item.result === "fail").at(-1)?.details || "Continue the current run."}</p>
                <button className="button primary"
                  onClick={() => void perform("Resuming workflow", () => runCase(casePath, caseState.status === "running" && simLowConf))}>
                  {caseState.status === "blocked" ? "Retry insurer lookup" : "Continue workflow"}
                </button>
              </section>
            )}

            {caseState.status === "awaiting_human" && (
              <section className="review-queue" aria-labelledby="review-heading">
                <h2 id="review-heading" className="heading-icon"><Icon name="clinical" />Human review required</h2>
                <p className="muted">Open the source file to check each item. After you confirm it, the case resumes automatically.</p>
                {caseState.human_checkpoints.filter((cp) => cp.status === "open").map((cp) => (
                  <ReviewCheckpoint key={cp.checkpoint_id} checkpoint={cp} busy={loading} resolve={resolveCheckpoint} />
                ))}
              </section>
            )}

            {summary && (
              <section className="panel household" aria-labelledby="household-heading">
                <div className="panel-heading">
                  <h2 id="household-heading" className="heading-icon"><Icon name="finance" />Household financial breakdown</h2>
                  <a className="button primary" href={`${API_BASE}/api/cases${casePath}/report/pdf`}>
                    <Icon name="download" /> Download case report PDF
                  </a>
                </div>
                <dl className="household-grid">
                  {financialFields.map(([key, field]) => (
                    <div key={key} className="metric">
                      <dt>{field}</dt>
                      <dd className={summary.household[key] == null ? "unknown-value" : "money"}>{formatINR(summary.household[key])}</dd>
                    </div>
                  ))}
                </dl>
                {householdCalculation && (
                  <SankeyCostFlow
                    title="Household combined cost flow"
                    calculation={householdCalculation}
                    workflowStatus={caseState.status}
                  />
                )}
                {assumptionRows.length > 0 && (
                  <div className="assumption-block">
                    <label className="check-control assumption-toggle">
                      <input
                        type="checkbox"
                        checked={showAssumptions}
                        onChange={(event) => setShowAssumptions(event.target.checked)}
                      />
                      Show illustrative PT &amp; deductible rollover scenarios (assumes PT covered)
                    </label>
                    {showAssumptions && (
                      <section className="assumption-panel" aria-label="Illustrative PT and deductible rollover scenarios">
                        <span className="status-tag" data-status="pending">
                          <Icon name="warning" />
                          Illustrative assumption — PT coverage &amp; ICD-10 not confirmed in policy/invoice
                        </span>
                        <table className="flow-table">
                          <caption className="sr-only">
                            Comparison of illustrative per-member and family-shared deductible rollover scenarios
                          </caption>
                          <thead>
                            <tr>
                              <th scope="col">Deductible model</th>
                              <th scope="col">Plan A (Primary)</th>
                              <th scope="col">Plan B (Secondary)</th>
                              <th scope="col">Priya OOP</th>
                              <th scope="col">Household OOP</th>
                            </tr>
                          </thead>
                          <tbody>
                            {assumptionRows.map((row) => (
                              <tr key={row.key}>
                                <th scope="row">{row.label}</th>
                                <td className={row.primaryPaymentPaise === null ? undefined : "money"}>{formatINR(row.primaryPaymentPaise)}</td>
                                <td className={row.secondaryPaymentPaise === null ? undefined : "money"}>{formatINR(row.secondaryPaymentPaise)}</td>
                                <td className={row.priyaOopPaise === null ? undefined : "money"}>{formatINR(row.priyaOopPaise)}</td>
                                <td className={row.householdOopPaise === null ? undefined : "money"}>{formatINR(row.householdOopPaise)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                        {!!caseState.assumption_scenarios?.assumptions?.length && (
                          <ul className="assumption-notes muted">
                            {caseState.assumption_scenarios.assumptions.map((note, index) => (
                              <li key={index}>{note}</li>
                            ))}
                          </ul>
                        )}
                      </section>
                    )}
                  </div>
                )}
              </section>
            )}

            {summary?.claims.map((claim) => (
              <section key={claim.claim_id} className="panel claim-panel">
                <div className="panel-heading">
                  <div>
                    <h2>{claim.patient}</h2>
                    <p className="muted capitalize">{label(claim.kind)}</p>
                  </div>
                  <span className="status-tag" data-status={claim.status}><StatusIcon status={claim.status} />{label(claim.status)}</span>
                </div>
                <div className="coverage-strip">
                  {claim.payer_order.primary && claim.payer_order.secondary && (
                    <p>Primary: <strong>{claim.payer_order.primary.insurer}</strong> · Secondary: <strong>{claim.payer_order.secondary.insurer}</strong></p>
                  )}
                  <p>Eligible expenses: <strong className={claim.eligible_paise == null ? undefined : "money"}>{formatINR(claim.eligible_paise)}</strong></p>
                </div>
                {claim.missing_fields?.length ? <p className="muted">Missing: {claim.missing_fields.map(label).join(", ")}</p> : null}
                <CostFlowView title={`${claim.patient} cost flow`} calculation={claim} workflowStatus={caseState.status} />
                {claim.primary && claim.secondary && (
                  <p className="claim-note">Deductibles applied: <span className="money">{formatINR(claim.primary.deductible_applied_paise)}</span> primary, <span className="money">{formatINR(claim.secondary.deductible_applied_paise)}</span> secondary. Copays applied: <span className="money">{formatINR(claim.primary.copay_paise)}</span> primary, <span className="money">{formatINR(claim.secondary.copay_paise)}</span> secondary.</p>
                )}
              </section>
            ))}

            <section className="panel execution-panel">
              <div className="panel-heading"><h2>Agent execution</h2><Icon name="activity" /></div>
              <ol className="execution-grid">
                {caseState.plan.map((step) => (
                  <li key={step.step} data-status={step.status}>
                    <span className="capitalize">{label(step.step)}</span>
                    <span className="status-tag" data-status={step.status}><StatusIcon status={step.status} />{label(step.status)}</span>
                  </li>
                ))}
              </ol>
              {caseState.query_intents.length > 0 && <p className="muted">Request: {caseState.query_intents.map(label).join(", ")}</p>}
              {caseState.documents.length > 0 && <ul aria-label="Processed inputs" className="document-list">
                {caseState.documents.map((document) => (
                  <DocumentEvidence key={document.source_filename} document={document}
                    review={caseState.document_reviews?.[document.source_filename]}
                    pending={caseState.human_checkpoints.some((checkpoint) => checkpoint.status === "open"
                      && checkpoint.evidence[0]?.source_filename === document.source_filename)} />
                ))}
              </ul>}
            </section>

            {caseState.preauth.length > 0 && (
              <section className="panel">
                <div className="panel-heading"><h2>Pre-Authorization Letter Drafts</h2><Icon name="coverage" /></div>
                <div className="letter-grid">
                  {caseState.preauth.map((pa) => (
                    <article key={pa.insurer} className="letter">
                      <div className="panel-heading">
                        <h3>{pa.insurer} <span className="muted">({pa.coverage_designation})</span></h3>
                        <span className="status-tag" data-status={pa.status}><StatusIcon status={pa.status} />Mock status: {label(pa.status)}</span>
                      </div>
                      <p>{pa.letter_summary}</p>
                      <p className="muted">Missing fields: {(pa.missing_fields || []).join(", ")}</p>
                      <ul aria-label="Pre-authorization requirements" className="requirements">
                        {Object.entries(pa.requirements_by_cpt).map(([cpt, required]) => (
                          <li key={cpt}><span className="mono">CPT {cpt}</span>: {required === null ? "Undetermined" : required ? "Required" : "Not required"}</li>
                        ))}
                      </ul>
                      <div className="actions">
                        {(pa.request_id || Object.values(pa.requirements_by_cpt).includes(true)) && (
                          <button className="button" disabled={loading} onClick={() => updateAuthorization(pa.insurer, Boolean(pa.request_id))}>
                            {pa.request_id ? "Check mock status" : "Submit mock request"}
                          </button>
                        )}
                        <button className="button quiet" disabled={loading} onClick={() => fetchLetter(pa.insurer)}>View Draft Letter</button>
                        <a className="button" href={`${API_BASE}/api/cases/${caseState.case_id}/letters/${encodeURIComponent(pa.insurer)}/pdf`}>
                          <Icon name="download" /> Download {pa.insurer} PDF
                        </a>
                      </div>
                    </article>
                  ))}
                </div>
                {letterModal && (
                  <section className="letter-preview" aria-label={`${letterModal.insurer} pre-authorization draft preview`}>
                    <div className="panel-heading">
                      <h3>{letterModal.insurer} Pre-Auth Draft</h3>
                      <button onClick={() => setLetterModal(null)} className="button">Close</button>
                    </div>
                    <p className="mono">{letterModal.content}</p>
                  </section>
                )}
              </section>
            )}

            {caseState.status === "completed" && (
              <section className="panel audio-panel">
                <div className="panel-heading">
                  <h2>Patient Audio Briefing</h2>
                  <button onClick={fetchAudioTranscript} disabled={loading || voice === null} className="button primary">
                    <Icon name="briefing" /> {activity === "Preparing briefing" ? "Preparing briefing…" : "Generate Patient Briefing"}
                  </button>
                </div>
                <VoicePicker ref={voicePicker} apiBase={API_BASE} value={voice ?? ""} disabled={loading}
                  onChange={chooseVoice} onPreview={() => briefingMedia.current?.pause()} />
                {audioBriefing && <BriefingPlayer briefing={audioBriefing} audioRef={briefingMedia}
                  onPlay={() => voicePicker.current?.stop()} />}
              </section>
            )}

            {caseState.audit.length > 0 && (
              <section className="panel audit-panel">
                <div className="panel-heading"><h2>Agent Audit Trail</h2><Icon name="activity" /></div>
                <ul className="audit-list mono" tabIndex={0} aria-label="Tool calls and case events">
                  {caseState.audit.map((ev, i) => (
                    <li key={i}>
                      <time dateTime={ev.ts}>{new Date(ev.ts).toLocaleTimeString()}</time>
                      <span><strong>{label(ev.node)}</strong> · {label(ev.event_type)} · {ev.details}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        )}
        <footer className="site-footer"><span>DuCO-Agent</span><span>Synthetic case data · INR</span></footer>
      </main>
    </>
  );
}
