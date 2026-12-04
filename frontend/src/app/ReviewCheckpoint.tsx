import { useState } from "react";
import { formatINR, label, type Checkpoint } from "./caseDashboard";

const replacementRequired = new Set([
  "missing_document", "identity_mismatch", "code_description_mismatch", "line_amount_conflict",
]);

export default function ReviewCheckpoint({ checkpoint, busy, resolve }: {
  checkpoint: Checkpoint;
  busy: boolean;
  resolve: (id: string, resolution: Record<string, unknown>) => Promise<void>;
}) {
  const [amount, setAmount] = useState("");
  const evidence = checkpoint.evidence[0] || {};
  const key = evidence.key || "";
  const amountRequired = key === "total_mismatch" || key === "amount_confirmation";
  const candidates = [...new Set([
    ...(evidence.candidate_totals_rupees || []),
    ...(evidence.ocr_amount_conflicts || []).flatMap((conflict) => conflict.candidates.map((reading) => reading.value_rupees)),
  ])];
  const missing = key === "missing_diagnosis" || key === "missing_coverage";
  const cpts = evidence.candidate_codes;
  const validAmount = /^\d+$/.test(amount) && Number.isSafeInteger(Number(amount)) && Number(amount) > 0;
  const heading = `review-${checkpoint.checkpoint_id}`;

  return (
    <section aria-labelledby={heading} className="review-card">
      <h3 id={heading} className="capitalize">{label(key || checkpoint.type)}</h3>
      <p >{checkpoint.question}</p>
      {evidence.source_filename && <p className="source-reference">Source: <span className="mono file-name">{evidence.source_filename}</span></p>}
      {cpts?.length ? <p className="text-sm">CPT codes to verify: <span className="mono">{cpts.join(", ")}</span></p> : null}
      {candidates.length > 0 && (
        <p className="text-sm">OCR candidates: <span className="money">{candidates.map((value) => formatINR(value * 100)).join(", ")}</span></p>
      )}
      {replacementRequired.has(key) ? (
        <p className="muted">Upload the required file above and select Upload to current case. For a replacement, keep the original filename.</p>
      ) : (
        <form className="review-actions" onSubmit={(event) => {
          event.preventDefault();
          if (busy || (amountRequired && !validAmount)) return;
          let resolution: Record<string, unknown> = { confirmed: true };
          if (amountRequired) resolution = { confirmed_total_rupees: Number(amount) };
          if (cpts) resolution = { confirmed_codes: cpts };
          if (missing) resolution = { acknowledge_missing: true };
          void resolve(checkpoint.checkpoint_id, resolution);
        }}>
          {amountRequired && (
            <label className="input-field">
              Verified total in whole rupees
              <input className="mono" inputMode="numeric"
                pattern="[0-9]+" required value={amount} onChange={(event) => setAmount(event.target.value)} disabled={busy} />
            </label>
          )}
          <button disabled={busy || (amountRequired && !validAmount)}
            className="button primary">
            {missing ? "Acknowledge missing information" : amountRequired ? "Confirm total" : cpts ? "Confirm these CPT codes" : "Confirm document evidence"}
          </button>
        </form>
      )}
    </section>
  );
}
