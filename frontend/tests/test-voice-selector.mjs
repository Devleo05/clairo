import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const browser = await chromium.launch({
  channel: process.env.DUCO_BROWSER_CHANNEL || "msedge",
  ignoreDefaultArgs: ["--mute-audio"],
});
const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
page.setDefaultTimeout(25000);
const errors = [];
page.on("pageerror", error => errors.push(error.message));
await page.addInitScript(() => {
  if (!localStorage.getItem("duco-briefing-voice")) {
    localStorage.setItem("duco-briefing-voice", "windows:uninstalled-voice");
  }
  window.Audio = new Proxy(window.Audio, {
    construct(target, args) {
      const clip = Reflect.construct(target, args);
      window.lastVoicePreview = clip;
      return clip;
    },
  });
});

async function playAndDownload(whilePlaying) {
  await page.locator("audio").evaluate(audio => {
    const context = new AudioContext();
    const analyser = context.createAnalyser();
    context.createMediaElementSource(audio).connect(analyser);
    analyser.connect(context.destination);
    window.briefingSignal = { context, analyser };
    document.addEventListener("click", () => void context.resume(), { once: true });
  });
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await page.waitForFunction(() => {
    const { context, analyser } = window.briefingSignal;
    const samples = new Float32Array(analyser.fftSize);
    analyser.getFloatTimeDomainData(samples);
    return context.state === "running" && document.querySelector("audio").currentTime > 0
      && samples.some(sample => Math.abs(sample) > 0.01);
  });
  await whilePlaying?.();
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Download briefing audio" }).click(),
  ]);
  assert.match(download.suggestedFilename(), /\.wav$/);
  assert.equal(await download.failure(), null);
}

async function generate() {
  const [response] = await Promise.all([
    page.waitForResponse(result => new URL(result.url()).pathname.endsWith("/audio")),
    page.getByRole("button", { name: "Generate Patient Briefing" }).click(),
  ]);
  assert.ok(response.ok());
  return response.json();
}

async function preview() {
  const [response] = await Promise.all([
    page.waitForResponse(result => new URL(result.url()).pathname === "/api/audio/preview"),
    page.getByRole("button", { name: "Preview voice" }).click(),
  ]);
  assert.ok(response.ok());
  await page.getByText("Playing voice preview.", { exact: true }).waitFor();
  await page.waitForFunction(() => window.lastVoicePreview.currentTime > 0);
  assert.ok(await page.evaluate(() => document.querySelector("audio")?.paused ?? true));
  return response.json();
}

try {
  await page.goto(process.env.DUCO_TEST_ORIGIN || "http://localhost:3017");
  await page.getByRole("button", { name: "Run Sen scenario" }).click();
  const picker = page.getByRole("group", { name: "Briefing voice" });
  const male = picker.getByRole("button", { name: "Male voice", exact: true });
  const female = picker.getByRole("button", { name: "Female voice", exact: true });
  const first = await generate();
  assert.equal(first.audio_voice, "Microsoft Mark");
  assert.equal(await male.getAttribute("aria-pressed"), "true");
  assert.equal(await picker.getByRole("button").count(), 2);
  await page.getByText("Transcript", { exact: true }).click();
  assert.equal(first.audio_provider, "Windows Speech");
  assert.equal(first.audio_fallback, false);
  assert.equal(await male.isEnabled(), true);
  assert.equal(await female.isEnabled(), true);
  const activeSentence = page.locator(".transcript [aria-current=true]");
  assert.ok(first.audio_cues.length > 1);
  await playAndDownload(async () => {
    await activeSentence.waitFor();
    const next = first.audio_cues[1];
    await page.locator("audio").evaluate((media, time) => { media.currentTime = time; }, next.start + 0.1);
    await activeSentence.filter({ hasText: next.text }).waitFor();
  });
  const mark = await preview();
  assert.equal(mark.audio_voice_id, first.audio_voice_id);
  await page.getByRole("button", { name: "Stop voice preview" }).click();
  assert.ok(await page.evaluate(() => window.lastVoicePreview.paused));

  await female.click();
  await page.locator("audio").waitFor({ state: "detached" });
  const heera = await preview();
  assert.equal(heera.audio_voice, "Microsoft Heera");
  assert.notEqual(heera.audio_data, mark.audio_data);

  const second = await generate();
  assert.ok(await page.evaluate(() => window.lastVoicePreview.paused));
  assert.equal(second.audio_voice, "Microsoft Heera");
  assert.equal(second.audio_provider, "Windows Speech");
  assert.equal(second.audio_fallback, false);
  assert.equal(second.audio_voice_id, heera.audio_voice_id);
  assert.notEqual(second.audio_data, first.audio_data);
  assert.match(second.transcript, /₹29,400/);
  assert.doesNotMatch(await page.locator(".audio-panel").innerText(), /Microsoft Mark|Microsoft Heera/);
  await playAndDownload();

  await page.reload();
  await page.getByRole("button", { name: "Run Sen scenario" }).click();
  await page.waitForFunction(() => document.querySelector('[aria-label="Female voice"]')?.getAttribute("aria-pressed") === "true");
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  assert.deepEqual(errors, []);
  console.log("PASS stale selection recovery, Mark and Heera preview/playback/download, verified voice metadata, timed transcript and persistence");
} finally {
  await browser.close();
}
