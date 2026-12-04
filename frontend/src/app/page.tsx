"use client";

import { useEffect, useState } from "react";
import { buildCostFlow, type CostFlowStatus } from "./costFlow";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

function formatINR(paise: number | null | undefined): string {
  if (paise === null || paise === undefined) return "Cannot be determined";
  const rupees = Math.round(paise / 100);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(rupees);
}

interface CaseState {
  case_id: string;
  status: string;
  current_node: string;
  calculations: Array<Record<string, any>>;
  cob_decisions: Array<Record<string, any>>;
  preauth: Array<Record<string, any>>;
  human_checkpoints: Array<Record<string, any>>;
  audit: Array<{ ts: string; node: string; event_type: string; details: string }>;
}

const flowStatusStyle: Record<CostFlowStatus, string> = {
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
  calculation: Record<string, any>;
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
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [simLowConf, setSimLowConf] = useState(false);
  const [simMismatch, setSimMismatch] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [userQuery, setUserQuery] = useState("");
  const [letterModal, setLetterModal] = useState<{ insurer: string; content: string } | null>(null);
  const [audioBriefing, setAudioBriefing] = useState<{
    transcript: string;
    transcript_available: boolean;
    audio_available: boolean;
    audio_mime_type: string | null;
    audio_data: string | null;
    audio_reason: string | null;
  } | null>(null);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/cases/demo/query`)
      .then((response) => {
        if (!response.ok) throw new Error("Could not load the supplied demo request");
        return response.json();
      })
      .then((data) => {
        if (active) setUserQuery((current) => current || data.user_query || "");
      })
      .catch((err) => {
        if (active) setError(err.message || "Could not load the supplied demo request");
      });
    return () => { active = false; };
  }, []);

  async function runScenario() {
    if (!userQuery.trim()) {
      setError("Enter a case request before running the scenario.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const createRes = await fetch(`${API_BASE}/api/cases`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_query: userQuery.trim(),
        }),
      });
      if (!createRes.ok) throw new Error("Failed to create case");
      const { case_id } = await createRes.json();

      if (selectedFiles.length > 0) {
        const formData = new FormData();
        selectedFiles.forEach((file) => formData.append("files", file));
        const uploadRes = await fetch(`${API_BASE}/api/cases/${case_id}/documents`, {
          method: "POST",
          body: formData,
        });
        if (!uploadRes.ok) {
          const details = await uploadRes.json().catch(() => null);
          throw new Error(details?.detail || "Failed to upload documents");
        }
      }

      const params = new URLSearchParams({
        simulate_low_confidence: String(simLowConf),
        simulate_total_mismatch: String(simMismatch),
      });
      const runRes = await fetch(`${API_BASE}/api/cases/${case_id}/run?${params}`, {
        method: "POST",
      });
      if (!runRes.ok) throw new Error("Failed to run case workflow");
      setCaseState(await runRes.json());
    } catch (err: any) {
      setError(err.message || "Unexpected error");
    } finally {
      setLoading(false);
    }
  }

  async function resolveCheckpoint(checkpointId: string) {
    if (!caseState) return;
    setLoading(true);
    try {
      const checkpoint = caseState.human_checkpoints.find((item) => item.checkpoint_id === checkpointId);
      const evidence = checkpoint?.evidence?.[0] || {};
      let resolution: Record<string, unknown> = { confirmed: true };
      if (evidence.key === "candidate_codes") {
        resolution = { confirmed_codes: evidence.candidate_codes || [] };
      } else if (evidence.key === "missing_diagnosis" || evidence.key === "missing_coverage") {
        resolution = { acknowledge_missing: true };
      } else if (evidence.key === "total_mismatch" || evidence.key === "amount_confirmation") {
        const candidates = evidence.candidate_totals_rupees ||
          (evidence.ocr_amount_conflicts || []).flatMap((conflict: Record<string, any>) =>
            (conflict.candidates || []).map((candidate: Record<string, any>) => candidate.value_rupees)
          );
        const uniqueCandidates = [...new Set(candidates)].filter(Number.isInteger);
        const candidateHint = uniqueCandidates.length
          ? ` OCR candidates (verify against the original): ${uniqueCandidates.join(", ")}.`
          : "";
        const entered = window.prompt(
          `Inspect the original document and enter the human-confirmed total in rupees.${candidateHint}`
        );
        if (entered === null) return;
        const amount = Number(entered.replace(/,/g, ""));
        if (!Number.isInteger(amount) || amount <= 0) {
          throw new Error("Enter a positive whole-rupee amount");
        }
        resolution = { confirmed_total_rupees: amount };
      }

      const resolveRes = await fetch(`${API_BASE}/api/cases/${caseState.case_id}/checkpoints/${checkpointId}/resolve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ resolution }),
      });
      if (!resolveRes.ok) throw new Error("Failed to resolve review checkpoint");
      const runRes = await fetch(`${API_BASE}/api/cases/${caseState.case_id}/run`, {
        method: "POST",
      });
      if (!runRes.ok) throw new Error("Failed to resume case workflow");
      setCaseState(await runRes.json());
    } catch (err: any) {
      setError(err.message || "Failed to resolve checkpoint");
    } finally {
      setLoading(false);
    }
  }

  async function fetchLetter(insurer: string) {
    if (!caseState) return;
    const res = await fetch(`${API_BASE}/api/cases/${caseState.case_id}/letters/${insurer}`);
    if (res.ok) {
      const data = await res.json();
      setLetterModal({ insurer: data.insurer, content: data.content });
    }
  }

  async function fetchAudioTranscript() {
    if (!caseState) return;
    const res = await fetch(`${API_BASE}/api/cases/${caseState.case_id}/audio`);
    if (res.ok) {
      setAudioBriefing(await res.json());
    }
  }

  const aaravCalc = caseState?.calculations?.find((c) => c.claim_id === "CLM-AARAV-ACL");
  const priyaCalc = caseState?.calculations?.find((c) => c.claim_id === "CLM-PRIYA-PT");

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
            <label className="flex min-w-72 flex-1 flex-col gap-1 text-xs text-slate-700">
              Case request (editable)
              <textarea
                value={userQuery}
                onChange={(event) => setUserQuery(event.target.value)}
                rows={3}
                className="min-w-72 rounded-md border border-slate-300 bg-white p-2 text-sm"
                aria-label="Case request"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              Upload documents (optional)
              <input
                type="file"
                multiple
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
            <button
              onClick={runScenario}
              disabled={loading}
              className="px-4 py-2 bg-slate-900 text-white text-sm font-medium rounded-md hover:bg-slate-800 disabled:opacity-50"
            >
              {loading ? "Running..." : "Run Sen Scenario"}
            </button>
          </div>
        </header>

        {error && (
          <div className="p-4 bg-red-50 border border-red-200 text-red-800 rounded-md text-sm">
            Error: {error}
          </div>
        )}

        {caseState && (
          <div className="space-y-6">
            <section className="bg-white p-4 rounded-lg border border-slate-200 flex flex-wrap gap-6 text-sm">
              <div>
                <span className="text-slate-500">Case ID:</span>{" "}
                <span className="font-mono">{caseState.case_id}</span>
              </div>
              <div>
                <span className="text-slate-500">Workflow Status:</span>{" "}
                <span className="font-semibold uppercase">{caseState.status}</span>
              </div>
              <div>
                <span className="text-slate-500">Current Node:</span>{" "}
                <span className="font-mono">{caseState.current_node}</span>
              </div>
            </section>

            {caseState.status === "awaiting_human" &&
              caseState.human_checkpoints
                .filter((cp) => cp.status === "open")
                .map((cp) => (
                  <section
                    key={cp.checkpoint_id}
                    className="bg-amber-50 border border-amber-300 p-4 rounded-lg space-y-3"
                  >
                    <h2 className="font-semibold text-amber-900">
                      Human-in-the-Loop Checkpoint ({cp.type})
                    </h2>
                    <p className="text-sm text-amber-800">{cp.question}</p>
                    <button
                      onClick={() => resolveCheckpoint(cp.checkpoint_id)}
                      className="px-3 py-1.5 bg-amber-700 text-white text-xs font-medium rounded hover:bg-amber-800"
                    >
                      Confirm & Resume Workflow
                    </button>
                  </section>
                ))}

            {aaravCalc && (
              <section className="bg-white p-5 rounded-lg border border-slate-200 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold">
                    Aarav Sen — ACL Reconstruction (CLM-AARAV-ACL)
                  </h2>
                  <span className="text-xs px-2 py-1 bg-blue-50 text-blue-700 rounded font-medium">
                    Status: {aaravCalc.status}
                  </span>
                </div>

                <CostFlowView title="Aarav cost flow" calculation={aaravCalc} workflowStatus={caseState.status} />
              </section>
            )}

            {priyaCalc && (
              <section className="bg-white p-5 rounded-lg border border-slate-200 space-y-2">
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold">
                    Priya Sen — Physical Therapy (CLM-PRIYA-PT)
                  </h2>
                  <span className="text-xs px-2 py-1 bg-slate-100 text-slate-700 rounded font-medium">
                    Status: {priyaCalc.status}
                  </span>
                </div>
                <p className="text-sm text-slate-600">
                  Billed: {formatINR(priyaCalc.billed_paise)} — Final OOP cannot be determined.
                  Missing: {(priyaCalc.missing_fields || []).join(", ")}
                </p>
                <CostFlowView title="Priya cost flow" calculation={priyaCalc} workflowStatus={caseState.status} />
              </section>
            )}

            {caseState.preauth?.length > 0 && (
              <section className="bg-white p-5 rounded-lg border border-slate-200 space-y-3">
                <h2 className="text-lg font-semibold">Pre-Authorization Letter Drafts</h2>
                <div className="grid md:grid-cols-2 gap-4">
                  {caseState.preauth.map((pa, idx) => (
                    <div key={idx} className="p-4 bg-slate-50 rounded border border-slate-200 space-y-2 text-sm">
                      <div className="flex justify-between font-medium">
                        <span>
                          {pa.insurer} ({pa.coverage_designation})
                        </span>
                        <span className="uppercase text-xs text-slate-600">
                          Status: {pa.status}
                        </span>
                      </div>
                      <p className="text-slate-700 text-xs">{pa.letter_summary}</p>
                      {pa.mock_submission && (
                        <p className="text-xs text-indigo-700">
                          Mock API submission: {pa.mock_submission.status}
                          {pa.mock_submission.request_id ? ` (${pa.mock_submission.request_id})` : ""}
                        </p>
                      )}
                      <div className="text-xs text-amber-700">
                        Missing fields: {(pa.missing_fields || []).join(", ")}
                      </div>
                      <button
                        onClick={() => fetchLetter(pa.insurer)}
                        className="mt-2 px-3 py-1 bg-slate-800 text-white text-xs rounded hover:bg-slate-700"
                      >
                        View Draft Letter
                      </button>
                      <a
                        href={`${API_BASE}/api/cases/${caseState.case_id}/letters/${encodeURIComponent(pa.insurer)}/pdf`}
                        className="mt-2 ml-2 inline-block px-3 py-1 border border-slate-300 text-xs rounded hover:bg-white"
                      >
                        Download PDF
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
                <ul className="text-xs font-mono space-y-1 text-slate-600">
                  {caseState.audit.map((ev, i) => (
                    <li key={i}>
                      [{ev.node}] ({ev.event_type}) {ev.details}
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
