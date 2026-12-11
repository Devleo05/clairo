import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";

const source = readFileSync(new URL("../src/app/costFlow.ts", import.meta.url), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 },
}).outputText;
const { buildAssumptionScenarioRows, buildCostFlow, buildSankeyData } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
);

const aaravCalc = {
  status: "estimated",
  billed_paise: 45000000,
  primary: { insurer: "Insurer2", payment_paise: 35200000 },
  secondary: { insurer: "Insurer1", payment_paise: 9800000 },
  patient_responsibility_paise: 0,
};
const aarav = buildCostFlow(aaravCalc);
assert.deepEqual(aarav.map((stage) => stage.amountPaise), [45000000, 35200000, 9800000, 0]);
assert.ok(aarav.every((stage) => stage.status === "estimated"));
assert.match(aarav[1].label, /Insurer2/);
assert.match(aarav[2].label, /Insurer1/);

const priyaCalc = {
  status: "estimated",
  billed_paise: 3000000,
  primary: { insurer: "Insurer1", payment_paise: 2100000 },
  secondary: { insurer: "Insurer2", payment_paise: 900000 },
  patient_responsibility_paise: 0,
};
const priya = buildCostFlow(priyaCalc);
assert.deepEqual(priya.map((stage) => stage.amountPaise), [3000000, 2100000, 900000, 0]);
assert.ok(priya.every((stage) => stage.status === "estimated"));

const householdCalc = {
  status: "estimated",
  billed_paise: 48000000,
  primary: { insurer: "Primary plans", payment_paise: 37300000 },
  secondary: { insurer: "Secondary plans", payment_paise: 10700000 },
  patient_responsibility_paise: 0,
};
const household = buildCostFlow(householdCalc);
assert.deepEqual(household.map((stage) => stage.amountPaise), [48000000, 37300000, 10700000, 0]);
assert.equal(
  household[1].amountPaise + household[2].amountPaise + household[3].amountPaise,
  household[0].amountPaise,
);

// Sankey proportional geometry & reconciliation assertions
const householdSankey = buildSankeyData(householdCalc, "completed");
assert.equal(householdSankey.determined, true);
assert.equal(householdSankey.source.amountPaise, 48000000);
assert.equal(householdSankey.targets.length, 3);
assert.equal(householdSankey.links.length, 3);
assert.ok(Math.abs(householdSankey.links[0].share - 37300000 / 48000000) < 1e-6);
assert.ok(Math.abs(householdSankey.links[1].share - 10700000 / 48000000) < 1e-6);
assert.equal(householdSankey.links[2].share, 0);
assert.ok(
  Math.abs(
    householdSankey.links[0].share + householdSankey.links[1].share + householdSankey.links[2].share - 1,
  ) < 1e-6,
);
assert.ok(householdSankey.links.every((link) => link.path.startsWith("M ") && link.path.includes(" C ") && link.path.endsWith(" Z")));
assert.ok(householdSankey.targets[0].height > householdSankey.targets[1].height);
assert.ok(householdSankey.targets[1].height > householdSankey.targets[2].height);

const priyaSankey = buildSankeyData(priyaCalc, "completed");
assert.equal(priyaSankey.determined, true);
assert.ok(Math.abs(priyaSankey.links[0].share - 0.7) < 1e-6);
assert.ok(Math.abs(priyaSankey.links[1].share - 0.3) < 1e-6);
assert.equal(priyaSankey.links[2].share, 0);

const undeterminedPriya = buildCostFlow({
  status: "cannot_determine",
  billed_paise: 3000000,
  missing_fields: ["primary_coverage:97110"],
});
assert.equal(undeterminedPriya[0].amountPaise, 3000000);
assert.equal(undeterminedPriya[1].amountPaise, null);
assert.equal(undeterminedPriya[2].amountPaise, null);
assert.equal(undeterminedPriya[3].amountPaise, null);
assert.equal(undeterminedPriya[3].status, "cannot_determine");

const undeterminedSankey = buildSankeyData({
  status: "cannot_determine",
  billed_paise: 3000000,
});
assert.equal(undeterminedSankey.determined, false);
assert.ok(undeterminedSankey.links.every((link) => link.share === 0));

const pending = buildCostFlow({ status: "estimated", billed_paise: 45000000 }, "awaiting_human");
assert.equal(pending[0].status, "pending");
assert.equal(pending[1].amountPaise, null);

const confirmed = buildCostFlow({
  status: "confirmed",
  billed_paise: 10000,
  primary: { payment_paise: 7000 },
  secondary: { payment_paise: 1000 },
  patient_responsibility_paise: 2000,
});
assert.ok(confirmed.every((stage) => stage.status === "confirmed"));

// Older or default API payloads without assumption_scenarios must return an empty list safely.
assert.deepEqual(buildAssumptionScenarioRows(null), []);
assert.deepEqual(buildAssumptionScenarioRows(undefined), []);
assert.deepEqual(buildAssumptionScenarioRows({ status: "estimated_with_assumptions" }), []);

const assumptionRows = buildAssumptionScenarioRows({
  status: "estimated_with_assumptions",
  selected_deductible_model: "family_shared",
  assumptions: ["Illustrative assumption only."],
  scenarios: {
    family_shared: {
      deductible_model: "family_shared",
      label: "Family-shared deductible rollover (Plan B deductible satisfied by Aarav's surgery)",
      priya_pt: {
        primary: { insurer: "Insurer1", payment_paise: 2100000 },
        secondary: { insurer: "Insurer2", payment_paise: 720000 },
        patient_responsibility_paise: 180000,
      },
      household: {
        patient_responsibility_paise: 3120000,
        status: "estimated_with_assumptions",
      },
    },
    per_member: {
      deductible_model: "per_member",
      label: "Per-member deductible (Plan B deductible not shared with Aarav)",
      priya_pt: {
        primary: { insurer: "Insurer1", payment_paise: 2100000 },
        secondary: { insurer: "Insurer2", payment_paise: 0 },
        patient_responsibility_paise: 900000,
      },
      household: {
        patient_responsibility_paise: 3840000,
        status: "estimated_with_assumptions",
      },
    },
  },
});

assert.deepEqual(assumptionRows.map((row) => row.key), ["per_member", "family_shared"]);
assert.deepEqual(
  [
    assumptionRows[0].primaryPaymentPaise,
    assumptionRows[0].secondaryPaymentPaise,
    assumptionRows[0].priyaOopPaise,
    assumptionRows[0].householdOopPaise,
  ],
  [2100000, 0, 900000, 3840000],
);
assert.deepEqual(
  [
    assumptionRows[1].primaryPaymentPaise,
    assumptionRows[1].secondaryPaymentPaise,
    assumptionRows[1].priyaOopPaise,
    assumptionRows[1].householdOopPaise,
  ],
  [2100000, 720000, 180000, 3120000],
);
assert.ok(assumptionRows.every((row) => row.status === "estimated_with_assumptions"));

console.log("PASS cost flow mapping preserves API amounts, statuses, and unknown states");
