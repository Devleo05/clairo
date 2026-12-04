"use client";

import { useState } from "react";
import { buildCostFlow, type CostCalculation, type CostFlowStatus } from "./costFlow";
import { financialFields, formatINR, label, type CaseState } from "./caseDashboard";
import ReviewCheckpoint from "./ReviewCheckpoint";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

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

const flowStatusStyle: Record<CostFlowStatus, string> = {
  documented: "bg-slate-50 text-slate-800 border-slate-300",
  estimated: "bg-blue-50 text-blue-800 border-blue-200",
  pending: "bg-amber-50 text-amber-900 border-amber-300",
  confirmed: "bg-emerald-50 text-emerald-800 border-emerald-200",
  cannot_determine: "bg-slate-100 text-slate-700 border-slate-300",
};

function CostFlowView({
  title,
  calculation,
  workflowStatus,
}: {
  title: string;
  calculation: CostCalculation;
  workflowStatus: string;
}) {
  const stages = buildCostFlow(calculation, workflowStatus);
  const tableCaption = `${title} values and calculation status`;

  return (
    <section aria-label={title} className="space-y-3">
      <h3 className="font-semibold text-sm">{title}</h3>
      <ol className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {stages.map((stage, index) => (
          <li key={stage.key} className={`relative rounded-lg border p-3 ${flowStatusStyle[stage.status]}`}>
            <div className="text-xs font-semibold min-h-8">{stage.label}</div>
            <div className="text-lg font-bold">
              {stage.amountPaise === null ? "Cannot be determined" : formatINR(stage.amountPaise)}
            </div>
            <span className="mt-2 inline-flex rounded-full border border-current/20 px-2 py-0.5 text-[11px] font-medium capitalize">
              {stage.status.replaceAll("_", " ")}
            </span>
            <span className="sr-only">{stage.detail}</span>
            {index < stages.length - 1 && (
              <span aria-hidden="true" className="hidden lg:block absolute -right-3 top-1/2 z-10 text-slate-400">→</span>
            )}
          </li>
        ))}
      </ol>
      <details className="text-sm">
        <summary className="cursor-pointer text-slate-700 underline underline-offset-2">View values as a table</summary>
        <table className="mt-3 w-full border-collapse text-left text-sm">
          <caption className="sr-only">{tableCaption}</caption>
          <thead>
            <tr className="border-b border-slate-300 text-xs text-slate-600">
              <th scope="col" className="py-2 pr-3">Stage</th>
              <th scope="col" className="py-2 pr-3">Amount</th>
              <th scope="col" className="py-2">Status</th>
            </tr>
          </thead>
          <tbody>
            {stages.map((stage) => (
              <tr key={stage.key} className="border-b border-slate-200">
                <th scope="row" className="py-2 pr-3 font-medium">{stage.label}</th>
                <td className="py-2 pr-3">{stage.amountPaise === null ? "Cannot be determined" : formatINR(stage.amountPaise)}</td>
                <td className="py-2 capitalize">{stage.status.replaceAll("_", " ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}

export default function DashboardPage() {
  const [caseState, setCaseState] = useState<CaseState | null>(null);
  const [activity, setActivity] = useState<string | null>(null);
  const [insurerScenario, setInsurerScenario] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [simLowConf, setSimLowConf] = useState(false);
  const [simMismatch, setSimMismatch] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [letterModal, setLetterModal] = useState<{ insurer: string; content: string } | null>(null);
  const [audioBriefing, setAudioBriefing] = useState<{
    transcript: string;
    transcript_available: boolean;
    audio_available: boolean;
    audio_mime_type: string | null;
    audio_data: string | null;
    audio_reason: string | null;
  } | null>(null);

  const loading = activity !== null;
  const casePath = caseState ? `/${caseState.case_id}` : "";
  const summary = caseState?.financial_summary;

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
      setAudioBriefing(await api(`${casePath}/audio`));
    });
  }

  function updateAuthorization(insurer: string, submitted: boolean) {
    void perform(submitted ? "Checking mock authorization" : "Submitting mock authorization", async () => {
      await api(`${casePath}/preauthorizations/${encodeURIComponent(insurer)}`, submitted ? undefined : jsonPost({}));
      setCaseState(await api<CaseState>(casePath));
      setAudioBriefing(null);
    });
  }

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900 p-6 md:p-10">
      <div className="max-w-5xl mx-auto space-y-6">
        <header className="border-b border-slate-200 pb-4 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">DuCO-Agent Dashboard</h1>
            <p className="text-sm text-slate-600">
              Dual-Coverage Coordination of Benefits (Fictional Mock Policy Mode)
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              Case files (PDF, JPG, PNG and transcript TXT)
              <input
                type="file"
                multiple
                disabled={loading}
                accept=".png,.jpg,.jpeg,.pdf,.txt"
                onChange={(event) => setSelectedFiles(Array.from(event.target.files || []))}
                className="max-w-64 text-xs file:mr-2 file:rounded file:border-0 file:bg-slate-200 file:px-2 file:py-1"
              />
            </label>
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={simLowConf}
                onChange={(e) => setSimLowConf(e.target.checked)}
              />
              Simulate Low OCR Confidence
            </label>
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={simMismatch}
                onChange={(e) => setSimMismatch(e.target.checked)}
              />
              Simulate Total Mismatch
            </label>
            <label className="grid gap-1 text-xs">
              Simulated insurer response
              <select value={insurerScenario} onChange={(event) => setInsurerScenario(event.target.value)} disabled={loading}
                className="rounded border border-slate-300 bg-white px-2 py-1">
                <option value="">Use configured policies</option>
                <option value="timeout">Timeout</option>
                <option value="lapsed">Inactive coverage</option>
              </select>
            </label>
            <button
              onClick={runScenario}
              disabled={loading}
              className="px-4 py-2 bg-slate-900 text-white text-sm font-medium rounded-md hover:bg-slate-800 disabled:opacity-50"
            >
              {selectedFiles.length ? "Run uploaded case" : "Run Sen scenario"}
            </button>
            {caseState && selectedFiles.length > 0 && caseState.status !== "completed" && (
              <button onClick={updateFiles} disabled={loading} className="rounded border border-slate-400 px-3 py-2 text-sm">
                Upload to current case
              </button>
            )}
          </div>
        </header>
        {selectedFiles.length > 0 && <p className="break-words text-sm">Selected files: {selectedFiles.map((file) => file.name).join(", ")}</p>}
        <p role="status" aria-live="polite" className="text-sm font-medium capitalize">
          {activity || (caseState ? label(caseState.status) : "")}
        </p>

        {error && (
          <div role="alert" className="p-4 bg-red-50 border border-red-200 text-red-800 rounded-md text-sm">
            Error: {error}
          </div>
        )}

        {caseState && (
          <div className="space-y-6" aria-busy={loading}>
            <section className="bg-white p-4 rounded-lg border border-slate-200 flex flex-wrap gap-6 text-sm">
              <div>
                <span className="text-slate-500">Case ID:</span>{" "}
                <span className="break-all font-mono">{caseState.case_id}</span>
              </div>
              <div>
                <span className="text-slate-500">Workflow Status:</span>{" "}
                <span className="font-semibold uppercase">{label(caseState.status)}</span>
              </div>
              <div>
                <span className="text-slate-500">Current Node:</span>{" "}
                <span className="font-mono">{caseState.current_node}</span>
              </div>
            </section>

            {(caseState.status === "blocked" || caseState.status === "running") && !loading && (
              <section aria-label="Workflow recovery" className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-4">
                <p>{caseState.validations.filter((item) => item.result === "fail").at(-1)?.details || "Continue the current run."}</p>
                <button className="rounded bg-slate-900 px-3 py-2 text-sm text-white"
                  onClick={() => void perform("Resuming workflow", () => runCase(casePath, caseState.status === "running" && simLowConf))}>
                  {caseState.status === "blocked" ? "Retry insurer lookup" : "Continue workflow"}
                </button>
              </section>
            )}

            <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-lg font-semibold">Agent execution</h2>
              <ol className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-5">
                {caseState.plan.map((step) => <li key={step.step} className="rounded border border-slate-200 p-2 capitalize">
                  {label(step.step)} <span className="block font-semibold">{label(step.status)}</span>
                </li>)}
              </ol>
              {caseState.query_intents.length > 0 && <p className="text-sm">Request: {caseState.query_intents.map(label).join(", ")}</p>}
              {caseState.documents.length > 0 && <ul aria-label="Processed inputs" className="space-y-1 text-sm">
                {caseState.documents.map((document) => <li key={document.source_filename} className="break-all">
                  {document.source_filename} · {label(document.document_type)} · {label(document.extraction_status)}
                </li>)}
              </ul>}
            </section>

            {caseState.status === "awaiting_human" && (
              <section className="space-y-3" aria-labelledby="review-heading">
                <h2 id="review-heading" className="text-lg font-semibold">Human review required</h2>
                {caseState.human_checkpoints.filter((cp) => cp.status === "open").map((cp) => (
                  <ReviewCheckpoint key={cp.checkpoint_id} checkpoint={cp} busy={loading} resolve={resolveCheckpoint} />
                ))}
              </section>
            )}

            {summary && (
              <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-5" aria-labelledby="household-heading">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 id="household-heading" className="text-lg font-semibold">Household financial breakdown</h2>
                  <a className="rounded bg-slate-900 px-3 py-2 text-sm text-white"
                     href={`${API_BASE}/api/cases${casePath}/report/pdf`}>Download case report PDF</a>
                </div>
                <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                  {financialFields.map(([key, field]) => (
                    <div key={key} className="rounded border border-slate-200 p-3">
                      <dt className="text-sm text-slate-600">{field}</dt>
                      <dd className="font-semibold">{formatINR(summary.household[key])}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            )}

            {summary?.claims.map((claim) => (
              <section key={claim.claim_id} className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-lg font-semibold capitalize">{claim.patient} · {label(claim.kind)}</h2>
                  <span className="rounded bg-slate-100 px-2 py-1 text-sm capitalize">{label(claim.status)}</span>
                </div>
                {claim.payer_order.primary && claim.payer_order.secondary && (
                  <p className="text-sm">Primary: {claim.payer_order.primary.insurer} · Secondary: {claim.payer_order.secondary.insurer}</p>
                )}
                <p className="text-sm">Eligible expenses: {formatINR(claim.eligible_paise)}</p>
                {claim.missing_fields?.length ? <p className="text-sm">Missing: {claim.missing_fields.map(label).join(", ")}</p> : null}
                <CostFlowView title={`${claim.patient} cost flow`} calculation={claim} workflowStatus={caseState.status} />
                {claim.primary && claim.secondary && (
                  <p className="text-sm">Deductibles applied: {formatINR(claim.primary.deductible_applied_paise)} primary, {formatINR(claim.secondary.deductible_applied_paise)} secondary. Copays applied: {formatINR(claim.primary.copay_paise)} primary, {formatINR(claim.secondary.copay_paise)} secondary.</p>
                )}
              </section>
            ))}

            {caseState.preauth?.length > 0 && (
              <section className="bg-white p-5 rounded-lg border border-slate-200 space-y-3">
                <h2 className="text-lg font-semibold">Pre-Authorization Letter Drafts</h2>
                <div className="grid md:grid-cols-2 gap-4">
                  {caseState.preauth.map((pa) => (
                    <div key={pa.insurer} className="p-4 bg-slate-50 rounded border border-slate-200 space-y-2 text-sm">
                      <div className="flex justify-between font-medium">
                        <span>
                          {pa.insurer} ({pa.coverage_designation})
                        </span>
                        <span className="uppercase text-xs text-slate-600">
                          Mock status: {label(pa.status)}
                        </span>
                      </div>
                      <p className="text-slate-700 text-xs">{pa.letter_summary}</p>
                      <div className="text-xs text-amber-700">
                        Missing fields: {(pa.missing_fields || []).join(", ")}
                      </div>
                      <ul aria-label="Pre-authorization requirements" className="text-xs text-slate-700">
                        {Object.entries(pa.requirements_by_cpt).map(([cpt, required]) => (
                          <li key={cpt}>CPT {cpt}: {required === null ? "Undetermined" : required ? "Required" : "Not required"}</li>
                        ))}
                      </ul>
                      {(pa.request_id || Object.values(pa.requirements_by_cpt).includes(true)) && (
                        <button disabled={loading} onClick={() => updateAuthorization(pa.insurer, Boolean(pa.request_id))}
                          className="mr-2 rounded border border-slate-400 px-3 py-1 text-xs">
                          {pa.request_id ? "Check mock status" : "Submit mock request"}
                        </button>
                      )}
                      <button
                        disabled={loading}
                        onClick={() => fetchLetter(pa.insurer)}
                        className="mt-2 px-3 py-1 bg-slate-800 text-white text-xs rounded hover:bg-slate-700"
                      >
                        View Draft Letter
                      </button>
                      <a
                        href={`${API_BASE}/api/cases/${caseState.case_id}/letters/${encodeURIComponent(pa.insurer)}/pdf`}
                        className="mt-2 ml-2 inline-block px-3 py-1 border border-slate-300 text-xs rounded hover:bg-white"
                      >
                        Download {pa.insurer} PDF
                      </a>
                    </div>
                  ))}
                </div>
                {letterModal && (
                  <div className="mt-4 p-4 bg-slate-900 text-slate-100 rounded text-xs font-mono whitespace-pre-wrap">
                    <div className="flex justify-between items-center mb-2">
                      <span className="font-bold">{letterModal.insurer} Pre-Auth Draft</span>
                      <button
                        onClick={() => setLetterModal(null)}
                        className="text-slate-400 hover:text-white"
                      >
                        Close
                      </button>
                    </div>
                    {letterModal.content}
                  </div>
                )}
              </section>
            )}

            {caseState.status === "completed" && (
              <section className="bg-white p-5 rounded-lg border border-slate-200 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold">Patient Audio Briefing</h2>
                  <button
                    onClick={fetchAudioTranscript}
                    disabled={loading}
                    className="px-3 py-1.5 bg-slate-900 text-white text-xs font-medium rounded hover:bg-slate-800"
                  >
                    Generate Patient Briefing
                  </button>
                </div>
                {audioBriefing && (
                  <div className="space-y-3">
                    <p role="status" className="text-xs text-slate-600">
                      {audioBriefing.transcript_available ? "Transcript available." : "Transcript unavailable."}{" "}
                      {audioBriefing.audio_available
                        ? `Audio available (${audioBriefing.audio_mime_type}).`
                        : `Audio unavailable. ${audioBriefing.audio_reason || "No approved provider is configured."}`}
                    </p>
                    <p className="text-sm text-slate-700 bg-slate-50 p-3 rounded border border-slate-200">
                      {audioBriefing.transcript}
                    </p>
                    {audioBriefing.audio_available && audioBriefing.audio_data && audioBriefing.audio_mime_type && (
                      <audio
                        controls
                        preload="none"
                        aria-label="Patient audio briefing"
                        src={`data:${audioBriefing.audio_mime_type};base64,${audioBriefing.audio_data}`}
                      />
                    )}
                  </div>
                )}
              </section>
            )}

            {caseState.audit?.length > 0 && (
              <section className="bg-white p-5 rounded-lg border border-slate-200 space-y-2">
                <h2 className="text-lg font-semibold">Agent Audit Trail</h2>
                <ul className="break-words text-xs font-mono space-y-1 text-slate-600">
                  {caseState.audit.map((ev, i) => (
                    <li key={i}>
                      <time dateTime={ev.ts}>{new Date(ev.ts).toLocaleTimeString()}</time> · {label(ev.node)} · {label(ev.event_type)} · {ev.details}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        )}
      </div>
    </main>
  );
}
