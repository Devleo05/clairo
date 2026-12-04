const assert = require("node:assert/strict");
const fs = require("node:fs");
const Module = require("node:module");
const path = require("node:path");
const ts = require("typescript");

const sourcePath = path.resolve(__dirname, "../src/app/costFlow.ts");
const source = fs.readFileSync(sourcePath, "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText;
const loaded = new Module(sourcePath, module);
loaded.filename = sourcePath;
loaded.paths = Module._nodeModulePaths(path.dirname(sourcePath));
loaded._compile(compiled, sourcePath);
const { buildCostFlow } = loaded.exports;

const aarav = buildCostFlow({
  status: "estimated",
  billed_paise: 45000000,
  primary: { insurer: "Insurer2", payment_paise: 35200000 },
  secondary: { insurer: "Insurer1", payment_paise: 6860000 },
  patient_responsibility_paise: 2940000,
});
assert.deepEqual(aarav.map((stage) => stage.amountPaise), [45000000, 35200000, 6860000, 2940000]);
assert.ok(aarav.every((stage) => stage.status === "estimated"));
assert.match(aarav[1].label, /Insurer2/);

const priya = buildCostFlow({
  status: "cannot_determine",
  billed_paise: 3000000,
  missing_fields: ["icd10", "pt_treatment_coverage"],
});
assert.equal(priya[0].amountPaise, 3000000);
assert.equal(priya[1].amountPaise, null);
assert.equal(priya[2].amountPaise, null);
assert.equal(priya[3].amountPaise, null);
assert.equal(priya[3].status, "cannot_determine");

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

console.log("PASS cost flow mapping preserves API amounts, statuses, and unknown states");
