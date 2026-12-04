import assert from "node:assert/strict";
import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const origin = process.env.DUCO_TEST_ORIGIN || "http://localhost:3000";
const fixtures = fileURLToPath(new URL("../../mock_data/inputs/", import.meta.url));
const artifactDir = process.env.DUCO_ARTIFACT_DIR || await mkdtemp(join(tmpdir(), "duco-browser-"));
const names = ["aarav_mri_report.pdf", "surgeon_estimate.jpg", "priya_pt_invoice.png", "user_query.txt"];
const verifySpeech = process.env.DUCO_VERIFY_BROWSER_AUDIO === "1";
const theme = process.env.DUCO_BROWSER_THEME;
if (theme) assert.ok(["light", "dark"].includes(theme));
const browser = await chromium.launch({
  ...(process.env.DUCO_BROWSER_PATH
    ? { executablePath: process.env.DUCO_BROWSER_PATH }
    : { channel: process.env.DUCO_BROWSER_CHANNEL || "msedge" }),
  ...(verifySpeech ? { ignoreDefaultArgs: ["--mute-audio"] } : {}),
});
const page = await browser.newPage({ acceptDownloads: true, viewport: { width: 1365, height: 900 }, colorScheme: theme || "light" });
page.setDefaultTimeout(20000);
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));

async function checkViewport() {
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
}

async function checkTheme() {
  const html = page.locator("html");
  assert.equal(await html.getAttribute("data-theme"), theme);
  const latticeAnimation = () => page.locator(".ambient-grid").evaluate(
    (element) => getComputedStyle(element, "::before").animationName);
  assert.equal(await latticeAnimation(), "lattice-scroll");
  const timing = await page.locator(".ambient-grid").evaluate(element => {
    const style = getComputedStyle(element, "::before");
    const keyframes = element.getAnimations({ subtree: true })[0].effect.getKeyframes();
    return [style.animationDuration, style.animationTimingFunction, style.animationIterationCount,
      keyframes.map(frame => {
        const offset = new DOMMatrix(frame.transform);
        return [offset.m41, offset.m42];
      })];
  });
  assert.deepEqual(timing, ["36s", "linear", "infinite", [[0, 0], [24, 0]]]);
  const toggle = page.getByRole("switch", { name: "Dark mode" });
  const other = theme === "dark" ? "light" : "dark";
  const clickOrigin = await toggle.boundingBox();
  await toggle.focus();
  await page.keyboard.press("Enter");
  await page.waitForFunction((expected) => document.documentElement.dataset.theme === expected, other);
  const motion = await page.evaluate(() => {
    const root = document.documentElement;
    return {
      available: Boolean(document.startViewTransition),
      active: root.classList.contains("theme-changing"),
      animation: getComputedStyle(root, "::view-transition-new(root)").animationName,
      x: parseFloat(root.style.getPropertyValue("--reveal-x")),
      y: parseFloat(root.style.getPropertyValue("--reveal-y")),
    };
  });
  if (motion.available) {
    assert.equal(motion.active, true);
    assert.equal(motion.animation, "theme-reveal");
    assert.ok(Math.abs(motion.x - clickOrigin.x - clickOrigin.width / 2) < 2);
    assert.ok(Math.abs(motion.y - clickOrigin.y - clickOrigin.height / 2) < 2);
    await page.keyboard.press("Enter");
    await page.waitForFunction(() => !document.documentElement.classList.contains("theme-changing"));
    assert.equal(await html.getAttribute("data-theme"), other);
  }
  await page.reload();
  assert.equal(await html.getAttribute("data-theme"), other);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await toggle.focus();
  await page.keyboard.press("Space");
  await page.waitForFunction((expected) => document.documentElement.dataset.theme === expected, theme);
  assert.ok(!(await html.getAttribute("class"))?.includes("theme-changing"));
  assert.equal(await latticeAnimation(), "none");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  assert.equal(await toggle.getAttribute("aria-checked"), String(theme === "dark"));
}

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
  if (theme) await checkTheme();
  await page.evaluate(() => document.fonts.ready);
  await checkViewport();
  if (theme) await page.screenshot({ path: join(artifactDir, "intake-dashboard.png") });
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
  await checkViewport();
  await page.getByText("Upload the required mri_report document", { exact: false }).waitFor();
  assert.equal(await page.getByRole("link", { name: "Download case report PDF" }).count(), 0);
  await picker.setInputFiles(join(fixtures, names[0]));
  await page.getByRole("button", { name: "Upload to current case" }).click();
  const processed = page.getByRole("list", { name: "Processed inputs" });
  await processed.getByText(names[0], { exact: false }).waitFor();
  for (const name of names) assert.match(await processed.innerText(), new RegExp(name.replace(".", "\\.")));
  await page.getByText("Request: surgery, physical therapy, payer order, patient cost, preauth").waitFor();

  await processed.getByText("aarav_mri_report.pdf").click();
  await processed.getByText("Medial meniscus tear", { exact: false }).waitFor();
  if (theme) {
    await page.getByRole("heading", { name: "Human review required" }).evaluate((element) =>
      window.scrollTo(0, element.getBoundingClientRect().top + scrollY - 36));
    await page.screenshot({ path: join(artifactDir, "review-dashboard.png") });
  }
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

  await processed.getByText("Human verified", { exact: true }).first().waitFor();
  assert.equal(await processed.getByText("Review open", { exact: true }).count(), 0);
  const estimateEvidence = processed.getByRole("listitem").filter({ hasText: "surgeon_estimate.jpg" });
  await estimateEvidence.getByText(/Extraction: needs review/i).waitFor();
  await estimateEvidence.getByText("Human verified", { exact: true }).waitFor();
  await estimateEvidence.getByText("surgeon_estimate.jpg", { exact: true }).click();
  await estimateEvidence.getByText(/Human-confirmed total: ₹4,50,000/).waitFor();
  const household = page.getByRole("region", { name: "Household financial breakdown" });
  await household.waitFor();
  assert.match(await household.innerText(), /₹4,80,000/);
  assert.match(await household.innerText(), /Patient responsibility\s+Cannot be determined/);
  const surgery = page.getByRole("region", { name: "Aarav Sen cost flow" });
  const tableToggle = surgery.getByText("View values as a table");
  await tableToggle.focus();
  await page.keyboard.press("Enter");
  assert.match(await surgery.getByRole("table").innerText(), /₹4,50,000/);
  assert.match(await surgery.getByRole("table").innerText(), /₹29,400/);
  assert.match(await surgery.getByRole("table").innerText(), /₹3,52,000/);
  assert.match(await surgery.getByRole("table").innerText(), /₹68,600/);
  const pt = await page.getByRole("region", { name: "Priya Sen cost flow" }).innerText();
  assert.match(pt, /₹30,000/);
  assert.match(pt, /Cannot be determined/);
  assert.match(await page.locator("main").innerText(), /Insurer2 eligibility CPT 29888 attempt 1: HTTP 200/);

  await checkViewport();
  await household.evaluate((element) => window.scrollTo(0, element.getBoundingClientRect().top + scrollY - 24));
  await page.screenshot({ path: join(artifactDir, "desktop-dashboard.png") });
  if (theme === "light") {
    await page.getByRole("switch", { name: "Dark mode", exact: true }).evaluate((button) => button.click());
    await page.waitForFunction(() => document.documentElement.dataset.theme === "dark"
      && !document.documentElement.classList.contains("theme-changing"));
    await page.screenshot({ path: join(artifactDir, "dark-dashboard.png") });
  }
  await captureDownload("Download case report PDF", "case-report.pdf");
  await captureDownload("Download Insurer1 PDF", "insurer1.pdf");
  await captureDownload("Download Insurer2 PDF", "insurer2.pdf");
  await page.getByRole("button", { name: "Submit mock request" }).first().click();
  await page.getByText("Mock status: pending").waitFor();
  await page.getByRole("button", { name: "Check mock status" }).click();
  await page.getByText("Mock status: pending").waitFor();

  if (verifySpeech) {
    const [response] = await Promise.all([
      page.waitForResponse((result) => new URL(result.url()).pathname.endsWith("/audio")),
      page.getByRole("button", { name: "Generate Patient Briefing" }).click(),
    ]);
    const briefing = await response.json();
    assert.equal(briefing.audio_available, true);
    assert.match(briefing.transcript, /₹3,52,000.*₹68,600.*₹29,400.*₹30,000.*₹4,80,000/);
    assert.match(briefing.transcript, /Insurer2: pending/);
    const speech = Buffer.from(briefing.audio_data, "base64");
    assert.equal(speech.subarray(8, 12).toString(), "WAVE");
    await writeFile(join(artifactDir, "case-briefing.wav"), speech);
    await page.locator("audio").waitFor({ state: "attached" });
    await page.evaluate(() => {
      const audio = document.querySelector("audio");
      const context = new AudioContext();
      const analyser = context.createAnalyser();
      context.createMediaElementSource(audio).connect(analyser);
      analyser.connect(context.destination);
      window.caseSpeechQA = { context, analyser };
      document.addEventListener("click", () => void context.resume(), { once: true });
    });
    await page.getByRole("button", { name: "Play", exact: true }).click();
    await page.waitForFunction(() => {
      const { context, analyser } = window.caseSpeechQA;
      const samples = new Float32Array(analyser.fftSize);
      analyser.getFloatTimeDomainData(samples);
      const audio = document.querySelector("audio");
      return context.state === "running" && !audio.muted && audio.currentTime > 1.2
        && samples.some((value) => Math.abs(value) > 0.01);
    });
    await page.getByRole("button", { name: "Pause", exact: true }).click();
    await page.getByText("Transcript", { exact: true }).click();
    await page.getByRole("heading", { name: "Patient Audio Briefing" }).evaluate((element) =>
      window.scrollTo(0, element.getBoundingClientRect().top + scrollY - 36));
    if (theme) await page.screenshot({ path: join(artifactDir, "audio-dashboard.png") });
    const [audioDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("link", { name: "Download briefing audio" }).click(),
    ]);
    assert.match(audioDownload.suggestedFilename(), /[.]wav$/);
    assert.equal(await audioDownload.failure(), null);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await checkViewport();
  await page.screenshot({ path: join(artifactDir, "mobile-dashboard.png"), fullPage: true });

  await picker.setInputFiles([]);
  await page.getByText("Demo controls", { exact: true }).click();
  await page.getByLabel("Simulated insurer response").selectOption("timeout");
  await page.getByRole("button", { name: "Run Sen scenario" }).click();
  await page.getByRole("button", { name: "Retry insurer lookup" }).waitFor();
  await checkViewport();
  assert.equal(await page.getByRole("link", { name: "Download case report PDF" }).count(), 0);
  await page.getByRole("button", { name: "Retry insurer lookup" }).click();
  await household.waitFor();
  assert.deepEqual(errors, []);
  console.log(`PASS ${theme || "default"} dashboard intake, review, reports, mock authorization, mobile layout, and blocked recovery (${artifactDir})`);
} finally {
  await browser.close();
}
