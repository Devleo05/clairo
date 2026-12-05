import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { createServer } from "node:net";
import { delimiter, join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const windows = process.platform === "win32";
const frontend = join(root, "frontend");
const python = join(root, "backend", "venv", ...(windows ? ["Scripts", "python.exe"] : ["bin", "python"]));
const next = join(frontend, "node_modules", "next", "dist", "bin", "next");
const host = "127.0.0.1";
const children = new Map();
const env = { ...process.env };
const pathKey = Object.keys(env).find(key => key.toUpperCase() === "PATH") ?? "PATH";
let stopping = false;

function port(name, fallback) {
  const value = Number(env[name] ?? fallback);
  if (!Number.isInteger(value) || value < 1 || value > 65535) {
    throw new Error(`${name} must be a port between 1 and 65535.`);
  }
  return value;
}

function checkPort(number) {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once("error", error => reject(new Error(error.code === "EADDRINUSE"
      ? `Port ${number} is in use. Stop its service or set BACKEND_PORT and FRONTEND_PORT to free ports.`
      : `Cannot bind ${host}:${number}: ${error.message}`)));
    server.listen(number, host, () => server.close(resolve));
  });
}

function checkDependencies() {
  if (!existsSync(python)) {
    throw new Error("Backend virtual environment missing. Create backend/venv using the README setup commands.");
  }
  if (!existsSync(next)) {
    throw new Error("Frontend dependencies missing. Run npm --prefix frontend ci.");
  }
  const imports = spawnSync(python, ["-c", "import uvicorn, backend.main"], {
    cwd: root, env, encoding: "utf8", windowsHide: true, timeout: 15000,
  });
  if (imports.status !== 0) {
    throw new Error(`Backend import failed. Install backend/requirements.txt in backend/venv.\n${imports.stderr?.trim() || imports.error?.message || ""}`);
  }
  const languages = (binary = "tesseract") => spawnSync(binary, ["--list-langs"], {
    env, encoding: "utf8", windowsHide: true, timeout: 10000,
  });
  let ocr = languages();
  if (ocr.error?.code === "ENOENT" && windows) {
    const local = process.env.LOCALAPPDATA;
    const folders = [process.env.ProgramFiles, process.env["ProgramFiles(x86)"], local && join(local, "Programs")]
      .filter(Boolean).map(folder => join(folder, "Tesseract-OCR"));
    const folder = folders.find(candidate => existsSync(join(candidate, "tesseract.exe")));
    if (folder) {
      env[pathKey] = [folder, env[pathKey]].filter(Boolean).join(delimiter);
      ocr = languages(join(folder, "tesseract.exe"));
    }
  }
  if (ocr.status !== 0) throw new Error("Tesseract could not run. Install it and add its directory to PATH.");
  if (!ocr.stdout.split(/\r?\n/).some(line => line.trim() === "eng")) {
    throw new Error("Tesseract English data (eng) is missing. Install the English language pack.");
  }
}

function start(name, command, args, cwd) {
  const child = spawn(command, args, { cwd, env, stdio: "inherit", detached: !windows, windowsHide: true });
  if (child.pid) children.set(child.pid, child);
  child.once("error", error => void stop(1, `${name} could not start: ${error.message}`));
  child.once("exit", (code, signal) => {
    void stop(1, `${name} exited (${signal ?? code}). See its output above.`);
  });
}

function signalGroup(pid, signal) {
  try {
    process.kill(-pid, signal);
  } catch (error) {
    if (error.code !== "ESRCH") throw error;
    return false;
  }
  return true;
}

async function stop(code, message) {
  if (stopping) return;
  stopping = true;
  process.exitCode = code;
  if (message) console.error(message);
  if (children.size === 0) return;
  console.log("Stopping DuCO-Agent…");
  if (windows) {
    for (const [pid, child] of children) {
      if (child.exitCode !== null || child.signalCode !== null) continue;
      const result = spawnSync("taskkill.exe", ["/PID", String(pid), "/T", "/F"], { windowsHide: true });
      if (result.status !== 0) child.kill();
    }
  } else {
    const groups = [...children.keys()].filter(pid => signalGroup(pid, "SIGTERM"));
    for (let attempt = 0; attempt < 20 && groups.some(pid => signalGroup(pid, 0)); attempt++) {
      await delay(100);
    }
    for (const pid of groups) signalGroup(pid, "SIGKILL");
  }
  console.log("DuCO-Agent stopped.");
}

async function waitFor(url, accepts) {
  const deadline = Date.now() + 90_000;
  while (!stopping && Date.now() < deadline) {
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(10_000) });
      if (await accepts(response)) return;
    } catch {
      // Connection and request timeouts are expected while a service starts.
    }
    await delay(250);
  }
  if (!stopping) throw new Error(`Startup timed out waiting for ${url}.`);
}

process.on("SIGINT", () => void stop(130));
process.on("SIGTERM", () => void stop(143));

try {
  const apiPort = port("BACKEND_PORT", 8017);
  const dashboardPort = port("FRONTEND_PORT", 3017);
  if (apiPort === dashboardPort) throw new Error("BACKEND_PORT and FRONTEND_PORT must be different.");
  const api = `http://${host}:${apiPort}`;
  const dashboard = `http://localhost:${dashboardPort}`;
  env.NEXT_PUBLIC_API_BASE = api;
  env.DUCO_LOCAL_LAUNCHER = "1";
  env.DUCO_DASHBOARD_ORIGINS = `${dashboard},http://${host}:${dashboardPort}`;
  if (!env.DUCO_TTS) {
    const macosSpeech =
      process.platform === "darwin" &&
      existsSync("/usr/bin/say") &&
      existsSync("/usr/bin/afconvert");
    env.DUCO_TTS = windows ? "windows" : macosSpeech ? "macos" : "";
  }
  await Promise.all([checkPort(apiPort), checkPort(dashboardPort)]);
  checkDependencies();
  if (!stopping) {
    start("Backend", python, ["-m", "uvicorn", "backend.main:app", "--host", host, "--port", String(apiPort)], root);
    await waitFor(`${api}/health`, async response => response.ok && (await response.json()).status === "ok");
  }
  if (!stopping) {
    start("Frontend", process.execPath, [next, "dev", "--hostname", host, "--port", String(dashboardPort)], frontend);
    await waitFor(`http://${host}:${dashboardPort}/`, async response => {
      await response.body?.cancel();
      return response.ok;
    });
  }
  if (!stopping) console.log(`\nDuCO-Agent ready\nDashboard: ${dashboard}\nAPI:       ${api}\nPress Ctrl+C to stop both services.`);
} catch (error) {
  await stop(1, error.message);
}
