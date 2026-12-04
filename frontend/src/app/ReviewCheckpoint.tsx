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
    <section aria-labelledby={heading} className="space-y-3 rounded-lg border border-amber-300 bg-amber-50 p-4">
      <h3 id={heading} className="font-semibold capitalize text-amber-950">{label(key || checkpoint.type)}</h3>
      <p className="text-sm text-amber-950">{checkpoint.question}</p>
      {evidence.source_filename && <p className="break-all text-sm">Source: {evidence.source_filename}</p>}
      {cpts?.length ? <p className="text-sm">CPT codes to verify: {cpts.join(", ")}</p> : null}
      {candidates.length > 0 && (
        <p className="text-sm">OCR candidates: {candidates.map((value) => formatINR(value * 100)).join(", ")}</p>
      )}
      {replacementRequired.has(key) ? (
        <p className="text-sm">Upload the required file above and select Upload to current case. For a replacement, keep the original filename.</p>
      ) : (
        <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => {
          event.preventDefault();
          if (busy || (amountRequired && !validAmount)) return;
          let resolution: Record<string, unknown> = { confirmed: true };
          if (amountRequired) resolution = { confirmed_total_rupees: Number(amount) };
          if (cpts) resolution = { confirmed_codes: cpts };
          if (missing) resolution = { acknowledge_missing: true };
          void resolve(checkpoint.checkpoint_id, resolution);
        }}>
          {amountRequired && (
            <label className="grid gap-1 text-sm">
              Verified total in whole rupees
              <input className="w-full rounded border border-amber-500 bg-white px-2 py-1" inputMode="numeric"
                pattern="[0-9]+" required value={amount} onChange={(event) => setAmount(event.target.value)} disabled={busy} />
            </label>
          )}
          <button disabled={busy || (amountRequired && !validAmount)}
            className="rounded bg-amber-900 px-3 py-2 text-sm text-white disabled:opacity-50">
            {missing ? "Acknowledge missing information" : amountRequired ? "Confirm total" : cpts ? "Confirm these CPT codes" : "Confirm document evidence"}
          </button>
        </form>
      )}
    </section>
  );
}
