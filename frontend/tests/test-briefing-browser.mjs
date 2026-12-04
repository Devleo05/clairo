import assert from "node:assert/strict";
import { writeFile } from "node:fs/promises";
import { join } from "node:path";
import { chromium } from "playwright-core";

const origin = process.env.DUCO_TEST_ORIGIN || "http://localhost:3000";
const channel = process.env.DUCO_BROWSER_CHANNEL || "msedge";
const fallback = process.env.DUCO_EXPECT_AUDIO === "0";
const browser = await chromium.launch({
  ...(process.env.DUCO_BROWSER_PATH ? { executablePath: process.env.DUCO_BROWSER_PATH } : { channel }),
  ignoreDefaultArgs: ["--mute-audio"],
});
const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
page.setDefaultTimeout(25000);
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));

async function generateBriefing() {
  const [response] = await Promise.all([
    page.waitForResponse((response) => new URL(response.url()).pathname.endsWith("/audio")),
    page.getByRole("button", { name: "Generate Patient Briefing" }).click(),
  ]);
  assert.equal(response.status(), 200);
  assert.equal(response.headers()["cache-control"], "no-store");
  return response.json();
}

try {
  await page.goto(origin);
  await page.getByRole("button", { name: "Run Sen scenario" }).click();
  const briefing = await generateBriefing();
  assert.match(briefing.transcript, /₹3,52,000.*₹68,600.*₹29,400/);
  assert.match(briefing.transcript, /Priya's out-of-pocket cost cannot be determined/);
  assert.match(briefing.transcript, /Household out-of-pocket cost cannot be determined/);
  const transcript = page.locator(".transcript p");
  assert.equal(await transcript.isVisible(), false);
  await page.getByText("Transcript", { exact: true }).click();
  await transcript.waitFor();
  assert.equal((await transcript.innerText()).replace(/\s+/g, " "), briefing.transcript);

  const buttons = page.getByRole("group", { name: "Briefing playback" });
  if (fallback) {
    assert.equal(briefing.audio_available, false);
    assert.equal(briefing.audio_data, null);
    assert.equal(await buttons.count(), 0);
    console.log(`PASS ${channel} displays the transcript when synthesis is disabled`);
  } else {
    assert.equal(briefing.audio_available, true);
    assert.equal(briefing.audio_mime_type, "audio/wav");
    assert.ok(briefing.audio_provider && briefing.audio_voice_id && briefing.audio_voice);
    assert.doesNotMatch(await page.locator(".audio-panel").innerText(), /Microsoft Mark|Microsoft Heera/);
    if (briefing.audio_fallback) {
      assert.ok(briefing.audio_fallback_reason);
      await page.getByText(/Offline fallback/).waitFor();
    }
    const decoded = Buffer.from(briefing.audio_data, "base64");
    if (process.env.DUCO_AUDIO_ARTIFACT_DIR) {
      await writeFile(join(process.env.DUCO_AUDIO_ARTIFACT_DIR, `${channel}-briefing.wav`), decoded);
    }
    assert.equal(decoded.subarray(0, 4).toString(), "RIFF");
    assert.equal(decoded.subarray(8, 12).toString(), "WAVE");
    const audio = page.locator('audio[aria-label="Patient audio briefing"]');
    await audio.waitFor({ state: "attached" });

    // Route browser playback through an analyser to the real output destination.
    // This measures emitted PCM in addition to observing media play state/time.
    await page.evaluate(() => {
      const media = document.querySelector('audio[aria-label="Patient audio briefing"]');
      const context = new AudioContext();
      const analyser = context.createAnalyser();
      context.createMediaElementSource(media).connect(analyser);
      analyser.connect(context.destination);
      window.briefingQA = { context, analyser };
      document.addEventListener("click", () => void context.resume(), { once: true });
    });
    await buttons.getByRole("button", { name: "Play", exact: true }).click();
    await page.waitForFunction(() => {
      const { context, analyser } = window.briefingQA;
      const buffer = new Float32Array(analyser.fftSize);
      analyser.getFloatTimeDomainData(buffer);
      const peak = buffer.reduce((max, sample) => Math.max(max, Math.abs(sample)), 0);
      const media = document.querySelector("audio");
      return context.state === "running" && media.currentTime > 1.2 && !media.muted && media.volume > 0 && peak > 0.01;
    });
    const played = await audio.evaluate((media) => media.currentTime);
    assert.ok(played > 1.2);
    assert.ok(await audio.evaluate((media) => media.duration) > 10);

    await buttons.getByRole("button", { name: "Pause" }).click();
    await page.waitForFunction(() => document.querySelector("audio").paused);
    assert.ok(await audio.evaluate((media) => media.currentTime) >= played);
    const seek = page.getByRole("slider", { name: "Seek briefing" });
    await seek.focus();
    await page.keyboard.press("Home");
    await page.waitForFunction(() => document.querySelector("audio").currentTime < 0.1);
    const options = page.getByRole("group", { name: "Briefing volume and download" });
    await options.getByRole("button", {name:"Mute", exact:true}).click();
    await page.waitForFunction(() => document.querySelector("audio").muted);
    await options.getByRole("button", {name:"Unmute", exact:true}).click();
    await page.waitForFunction(() => !document.querySelector("audio").muted);
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      options.getByRole("link", { name: "Download briefing audio" }).click(),
    ]);
    assert.equal(download.suggestedFilename(), "duco-patient-briefing.wav");
    assert.equal(await download.failure(), null);
    assert.equal(await buttons.getByRole("button", { name: "Stop", exact: true }).count(), 0);
    await seek.focus();
    await page.keyboard.press("End");
    assert.ok(await audio.evaluate((media) => media.currentTime) > 10);
    await buttons.getByRole("button", { name: "Replay" }).click();
    await page.waitForFunction(() => {
      const media = document.querySelector("audio");
      return !media.paused && media.currentTime > 0 && media.currentTime < 1;
    });

    // Updating authorization must remove the old clip even when it was playing.
    await page.getByRole("button", { name: "Submit mock request" }).first().click();
    await page.getByText("Mock status: pending").waitFor();
    await audio.waitFor({ state: "detached" });
    const updated = await generateBriefing();
    assert.match(updated.transcript, /Insurer2: pending/);
    assert.notEqual(updated.audio_data, briefing.audio_data);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    console.log(`PASS ${channel} played non-silent synthesized WAV and verified pause, seek, replay, and invalidation`);
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
