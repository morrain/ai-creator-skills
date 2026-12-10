#!/usr/bin/env node
/**
 * Download a Google Flow media asset (video or image) via an open Chrome DevTools
 * debug endpoint (default http://127.0.0.1:9222) without polluting LLM context.
 *
 * Strategy:
 *   1. Upgrade Flow image thumbnail suffixes (=s512-rw) to =s0 for full resolution.
 *   2. Fast-path: try in-page fetch() inside an existing flow.google.com tab (works for images).
 *   3. CORS fallback: open a temporary same-origin tab (for googlevideo.com videos) and close it.
 *
 * Zero third-party dependencies (Node 22+ built-in WebSocket & fetch).
 */

import fs from "node:fs";
import path from "node:path";

function parseArgs(argv) {
  const args = { port: "9222", timeoutMs: 45000 };
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k === "--url" && argv[i + 1]) args.url = argv[++i];
    else if (k === "--out" && argv[i + 1]) args.out = argv[++i];
    else if (k === "--port" && argv[i + 1]) args.port = argv[++i];
    else if (k === "--timeout" && argv[i + 1]) args.timeoutMs = Number(argv[++i]);
    else if (k === "--help" || k === "-h") args.help = true;
  }
  return args;
}

function normalizeFlowUrl(url) {
  // Upgrade thumbnail query suffix like =s512-rw to =s0 full resolution
  return url.replace(/=s\d+-rw(?:$|[?#])/, (m) => m.replace(/=s\d+-rw/, "=s0"));
}

async function connectCdp(wsUrl, timeoutMs) {
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error("WebSocket connect timeout")), 8000);
    ws.onopen = () => { clearTimeout(t); resolve(); };
    ws.onerror = (err) => { clearTimeout(t); reject(err); };
  });

  let msgId = 0;
  const cdp = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const id = ++msgId;
      const t = setTimeout(() => {
        ws.removeEventListener("message", onMsg);
        reject(new Error(`CDP timeout on ${method}`));
      }, timeoutMs);
      const onMsg = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.id === id) {
          clearTimeout(t);
          ws.removeEventListener("message", onMsg);
          if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
          else resolve(msg.result);
        }
      };
      ws.addEventListener("message", onMsg);
      ws.send(JSON.stringify({ id, method, params }));
    });

  return { ws, cdp };
}

function buildFetchExpression(urlExpr) {
  return `(async () => {
    try {
      const resp = await fetch(${urlExpr});
      if (!resp.ok) return JSON.stringify({ error: "HTTP " + resp.status });
      const buf = await resp.arrayBuffer();
      const bytes = new Uint8Array(buf);
      const chunkSize = 0x8000;
      let binary = "";
      for (let i = 0; i < bytes.length; i += chunkSize) {
        binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunkSize));
      }
      return JSON.stringify({
        status: resp.status,
        contentType: resp.headers.get("content-type") || "",
        bytes: bytes.length,
        base64: btoa(binary)
      });
    } catch (e) {
      return JSON.stringify({ error: e && e.message ? e.message : String(e) });
    }
  })()`;
}

async function tryExistingFlowTab(baseUrl, targetUrl, timeoutMs) {
  const listRes = await fetch(`${baseUrl}/json/list`);
  if (!listRes.ok) return null;
  const tabs = await listRes.json();
  const flowTab = tabs.find((t) => t.type === "page" && t.url && t.url.includes("flow.google.com"));
  if (!flowTab || !flowTab.webSocketDebuggerUrl) return null;

  const { ws, cdp } = await connectCdp(flowTab.webSocketDebuggerUrl, timeoutMs);
  try {
    const evalRes = await cdp("Runtime.evaluate", {
      expression: buildFetchExpression(JSON.stringify(targetUrl)),
      awaitPromise: true,
      returnByValue: true,
    });
    const rawVal = evalRes?.result?.value;
    if (!rawVal) return null;
    const payload = JSON.parse(rawVal);
    if (payload.error || !payload.base64) return null;
    return { payload, finalOrigin: "https://flow.google.com", mode: "existing-flow-tab" };
  } catch {
    return null;
  } finally {
    try { ws.close(); } catch {}
  }
}

async function fetchViaSameOriginTab(baseUrl, targetUrl, timeoutMs) {
  let res = await fetch(`${baseUrl}/json/new?about:blank`, { method: "PUT" });
  if (!res.ok) res = await fetch(`${baseUrl}/json/new?about:blank`);
  if (!res.ok) throw new Error(`Failed to open Chrome tab via ${baseUrl}: HTTP ${res.status}`);
  const tab = await res.json();

  const { ws, cdp } = await connectCdp(tab.webSocketDebuggerUrl, timeoutMs);
  try {
    await cdp("Page.enable");
    await cdp("Page.navigate", { url: targetUrl });

    const start = Date.now();
    let currentHref = "about:blank";
    while (Date.now() - start < 10000) {
      await new Promise((r) => setTimeout(r, 600));
      try {
        const resNav = await cdp("Runtime.evaluate", { expression: "location.href", returnByValue: true });
        currentHref = resNav?.result?.value || currentHref;
        if (currentHref !== "about:blank" && currentHref !== targetUrl) break;
        if (currentHref === targetUrl && Date.now() - start > 3000) break;
      } catch {
        // Ignore transient navigation context destruction during redirect
      }
    }

    if (currentHref.includes("accounts.google.com")) {
      throw new Error("Redirected to accounts.google.com — Google login session expired in Chrome.");
    }

    const evalRes = await cdp("Runtime.evaluate", {
      expression: buildFetchExpression("location.href"),
      awaitPromise: true,
      returnByValue: true,
    });
    const rawVal = evalRes?.result?.value;
    if (!rawVal) throw new Error("Empty evaluation result from Chrome tab");
    const payload = JSON.parse(rawVal);
    if (payload.error) throw new Error(`In-tab fetch failed: ${payload.error}`);
    return { payload, finalOrigin: new URL(currentHref).origin, mode: "same-origin-tab" };
  } finally {
    try { ws.close(); } catch {}
    try { await fetch(`${baseUrl}/json/close/${tab.id}`); } catch {}
  }
}

async function main() {
  const args = parseArgs(process.argv);
  if (args.help || !args.url || !args.out) {
    console.log("Usage: node fetch_flow_media.mjs --url <flow_media_url> --out <output_path> [--port 9222] [--timeout 45000]");
    process.exit(args.help ? 0 : 1);
  }

  const baseUrl = `http://127.0.0.1:${args.port}`;
  const targetUrl = normalizeFlowUrl(args.url);

  let result = await tryExistingFlowTab(baseUrl, targetUrl, args.timeoutMs);
  if (!result) {
    result = await fetchViaSameOriginTab(baseUrl, targetUrl, args.timeoutMs);
  }

  const outPath = path.resolve(args.out);
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  const buffer = Buffer.from(result.payload.base64, "base64");
  fs.writeFileSync(outPath, buffer);

  console.log(JSON.stringify({
    ok: true,
    mode: result.mode,
    out: outPath,
    bytes: buffer.length,
    contentType: result.payload.contentType,
    finalOrigin: result.finalOrigin,
  }, null, 2));
}

main().catch((err) => {
  console.error(`Error: ${err.message}`);
  process.exit(1);
});
