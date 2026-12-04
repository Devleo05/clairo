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
  window.Audio = new Proxy(window.Audio, {
    construct(target, args) {
      const clip = Reflect.construct(target, args);
      window.lastVoicePreview = clip;
      return clip;
    },
  });
});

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
  const select = page.getByLabel("Briefing voice");
  const first = await generate();
  assert.equal(first.audio_voice, "Microsoft Heera");
  assert.equal(first.audio_provider, "Windows Speech");
  assert.equal(first.audio_fallback, false);
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await page.waitForFunction(() => document.querySelector("audio").currentTime > 0);
  const heera = await preview();
  assert.equal(heera.audio_voice_id, first.audio_voice_id);
  await page.getByRole("button", { name: "Stop voice preview" }).click();
  assert.ok(await page.evaluate(() => window.lastVoicePreview.paused));

  const raviId = await select.locator("option").filter({ hasText: "Microsoft Ravi" }).getAttribute("value");
  await select.selectOption(raviId);
  await page.locator("audio").waitFor({ state: "detached" });
  const ravi = await preview();
  assert.equal("windows:" + ravi.audio_voice_id, raviId);
  assert.notEqual(ravi.audio_data, heera.audio_data);

  // Generating a briefing while the sample plays must stop it first.
  const second = await generate();
  assert.ok(await page.evaluate(() => window.lastVoicePreview.paused));
  assert.equal(second.audio_voice, "Microsoft Ravi");
  assert.equal(second.audio_voice_id, ravi.audio_voice_id);
  assert.notEqual(second.audio_data, first.audio_data);
  assert.match(second.transcript, /₹29,400/);
  await page.getByText(/Voice: Microsoft Ravi/).waitFor();

  await page.reload();
  await page.getByRole("button", { name: "Run Sen scenario" }).click();
  await page.waitForFunction(expected => [...document.querySelectorAll("select")]
    .some(item => item.value === expected), raviId);
  assert.equal(await select.inputValue(), raviId);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  assert.deepEqual(errors, []);
  console.log("PASS installed Heera/Ravi previews and briefings, playback exclusion, voice metadata, and persisted selection");
} finally {
  await browser.close();
}
