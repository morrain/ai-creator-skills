#!/usr/bin/env node
/**
 * Download a Google Flow media asset (video or image) via an open Chrome DevTools
 * debug endpoint (default http://127.0.0.1:9222) by opening a temporary same-origin
 * tab, bypassing flow.google.com cross-origin CORS restrictions without polluting
 * LLM context. Zero third-party dependencies (Node 22+ built-in WebSocket & fetch).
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

async function openBlankTab(baseUrl) {
  let res = await fetch(`${baseUrl}/json/new?about:blank`, { method: "PUT" });
  if (!res.ok) {
    res = await fetch(`${baseUrl}/json/new?about:blank`);
  }
  if (!res.ok) {
    throw new Error(`Failed to open Chrome tab via ${baseUrl}: HTTP ${res.status}`);
  }
  return res.json();
}

async function main() {
  const args = parseArgs(process.argv);
  if (args.help || !args.url || !args.out) {
    console.log("Usage: node fetch_flow_media.mjs --url <flow_media_url> --out <output_path> [--port 9222] [--timeout 45000]");
    process.exit(args.help ? 0 : 1);
  }

  const baseUrl = `http://127.0.0.1:${args.port}`;
  const tab = await openBlankTab(baseUrl);
  let ws;

  try {
    ws = new WebSocket(tab.webSocketDebuggerUrl);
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
        }, args.timeoutMs);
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

    await cdp("Page.enable");
    await cdp("Page.navigate", { url: args.url });

    // Wait for redirect to settle on final media origin (e.g. googlevideo.com / lh3.google.com)
    const start = Date.now();
    let currentHref = "about:blank";
    while (Date.now() - start < 10000) {
      await new Promise((r) => setTimeout(r, 600));
      try {
        const res = await cdp("Runtime.evaluate", {
          expression: "location.href",
          returnByValue: true,
        });
        currentHref = res?.result?.value || currentHref;
        if (currentHref !== "about:blank" && currentHref !== args.url) {
          break;
        }
        if (currentHref === args.url && Date.now() - start > 3000) {
          break;
        }
      } catch {
        // Ignore transient navigation context destruction during redirect
      }
    }

    if (currentHref.includes("accounts.google.com")) {
      throw new Error("Redirected to accounts.google.com — Google login session expired in Chrome.");
    }

    const evalRes = await cdp("Runtime.evaluate", {
      expression: `(async () => {
        const resp = await fetch(location.href);
        if (!resp.ok) {
          return JSON.stringify({ error: "HTTP " + resp.status });
        }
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
      })()`,
      awaitPromise: true,
      returnByValue: true,
    });

    const rawVal = evalRes?.result?.value;
    if (!rawVal) {
      throw new Error("Empty evaluation result from Chrome tab");
    }
    const payload = JSON.parse(rawVal);
    if (payload.error) {
      throw new Error(`In-tab fetch failed: ${payload.error}`);
    }

    const outPath = path.resolve(args.out);
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    const buffer = Buffer.from(payload.base64, "base64");
    fs.writeFileSync(outPath, buffer);

    console.log(JSON.stringify({
      ok: true,
      out: outPath,
      bytes: buffer.length,
      contentType: payload.contentType,
      finalOrigin: new URL(currentHref).origin,
    }, null, 2));
  } finally {
    try { if (ws) ws.close(); } catch {}
    try { await fetch(`${baseUrl}/json/close/${tab.id}`); } catch {}
  }
}

main().catch((err) => {
  console.error(`Error: ${err.message}`);
  process.exit(1);
});
