import assert from "node:assert/strict";
import { mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const origin = process.env.DUCO_TEST_ORIGIN || "http://localhost:3000";
const fixtures = fileURLToPath(new URL("../../mock_data/inputs/", import.meta.url));
const artifactDir = process.env.DUCO_ARTIFACT_DIR || await mkdtemp(join(tmpdir(), "duco-browser-"));
const names = ["aarav_mri_report.pdf", "surgeon_estimate.jpg", "priya_pt_invoice.png", "user_query.txt"];
const browser = await chromium.launch(process.env.DUCO_BROWSER_PATH
  ? { executablePath: process.env.DUCO_BROWSER_PATH }
  : { channel: process.env.DUCO_BROWSER_CHANNEL || "msedge" });
const page = await browser.newPage({ acceptDownloads: true, viewport: { width: 1365, height: 900 } });
page.setDefaultTimeout(20000);
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));

async function captureDownload(label, filename) {
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: label }).click(),
  ]);
  assert.match(download.suggestedFilename(), /\.pdf$/);
  await download.saveAs(join(artifactDir, filename));
  assert.equal(await download.failure(), null);
}

try {
  await page.goto(origin);
  const picker = page.getByLabel("Case files");
  await picker.setInputFiles({
    name: "user_query.txt", mimeType: "text/plain", buffer: Buffer.from([255]),
  });
  await page.getByRole("button", { name: "Run uploaded case" }).click();
  await page.locator("main").getByRole("alert").filter({ hasText: "UTF-8" }).waitFor();

  // Submit three files first, then repair the same case using the missing input.
  await picker.setInputFiles(names.filter((name) => name !== "aarav_mri_report.pdf").map((name) => join(fixtures, name)));
  await page.getByRole("button", { name: "Run uploaded case" }).click();
  await page.getByRole("heading", { name: "Human review required" }).waitFor();
  await page.getByText("Upload the required mri_report document", { exact: false }).waitFor();
  assert.equal(await page.getByRole("link", { name: "Download case report PDF" }).count(), 0);
  await picker.setInputFiles(join(fixtures, names[0]));
  await page.getByRole("button", { name: "Upload to current case" }).click();
  const processed = page.getByRole("list", { name: "Processed inputs" });
  await processed.getByText(names[0], { exact: false }).waitFor();
  for (const name of names) assert.match(await processed.innerText(), new RegExp(name.replace(".", "\\.")));
  await page.getByText("Request: surgery, physical therapy, payer order, patient cost, preauth").waitFor();

  const estimateReview = page.getByRole("region", { name: /^(amount confirmation|total mismatch)$/i })
    .filter({ hasText: "surgeon_estimate.jpg" });
  await estimateReview.getByLabel("Verified total in whole rupees").fill("2450000");
  await estimateReview.getByRole("button", { name: "Confirm total" }).click();
  await page.locator("main").getByRole("alert").filter({ hasText: "checkpoint evidence" }).waitFor();

  for (const [file, amount] of [["surgeon_estimate.jpg", "450000"], ["priya_pt_invoice.png", "30000"]]) {
    const review = page.getByRole("region", { name: /^(amount confirmation|total mismatch)$/i }).filter({ hasText: file });
    await review.getByLabel("Verified total in whole rupees").fill(amount);
    await review.getByRole("button", { name: "Confirm total" }).click();
    await review.waitFor({ state: "hidden" });
  }
  for (const buttonName of ["Confirm document evidence", "Confirm these CPT codes", "Acknowledge missing information"]) {
    const button = page.getByRole("button", { name: buttonName }).first();
    while (await button.count()) {
      const headingId = await button.evaluate((node) => node.closest("section").getAttribute("aria-labelledby"));
      await button.click();
      await page.locator(`[aria-labelledby="${headingId}"]`).waitFor({ state: "hidden" });
    }
  }

  const household = page.getByRole("region", { name: "Household financial breakdown" });
  await household.waitFor();
  assert.match(await household.innerText(), /₹4,80,000/);
  assert.match(await household.innerText(), /Patient responsibility\s+Cannot be determined/);
  const surgery = page.getByRole("region", { name: "Aarav Sen cost flow" });
  const tableToggle = surgery.getByText("View values as a table");
  await tableToggle.focus();
  await page.keyboard.press("Enter");
  assert.match(await surgery.getByRole("table").innerText(), /₹29,400/);
  assert.match(await surgery.getByRole("table").innerText(), /₹3,52,000/);
  assert.match(await surgery.getByRole("table").innerText(), /₹68,600/);
  assert.match(await page.getByRole("region", { name: "Priya Sen cost flow" }).innerText(), /Cannot be determined/);
  assert.match(await page.locator("main").innerText(), /Insurer2 eligibility CPT 29888 attempt 1: HTTP 200/);

  await page.screenshot({ path: join(artifactDir, "desktop-dashboard.png") });
  await captureDownload("Download case report PDF", "case-report.pdf");
  await captureDownload("Download Insurer1 PDF", "insurer1.pdf");
  await captureDownload("Download Insurer2 PDF", "insurer2.pdf");
  await page.getByRole("button", { name: "Submit mock request" }).first().click();
  await page.getByText("Mock status: pending").waitFor();
  await page.getByRole("button", { name: "Check mock status" }).click();
  await page.getByText("Mock status: pending").waitFor();

  await page.setViewportSize({ width: 390, height: 844 });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  await page.screenshot({ path: join(artifactDir, "mobile-dashboard.png"), fullPage: true });

  await picker.setInputFiles([]);
  await page.getByLabel("Simulated insurer response").selectOption("timeout");
  await page.getByRole("button", { name: "Run Sen scenario" }).click();
  await page.getByRole("button", { name: "Retry insurer lookup" }).waitFor();
  assert.equal(await page.getByRole("link", { name: "Download case report PDF" }).count(), 0);
  await page.getByRole("button", { name: "Retry insurer lookup" }).click();
  await household.waitFor();
  assert.deepEqual(errors, []);
  console.log(`PASS dashboard intake, review, reports, mock authorization, mobile layout, and blocked recovery (${artifactDir})`);
} finally {
  await browser.close();
}
