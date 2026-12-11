#!/usr/bin/env node
/**
 * Unified CLI entrypoint for social-publisher:
 * assemble/load manifest -> validate -> connect Chrome CDP -> stage -> confirm -> commit.
 */

import fs from "node:fs";
import path from "node:path";
import readline from "node:readline/promises";
import { fileURLToPath } from "node:url";
import { assembleManifestFromDir } from "./assemble_manifest.mjs";
import { validateManifest } from "./validate_manifest.mjs";
import { loadAdapterRegistry, summarizeCapabilities, filterTargetsByCapability } from "./adapter_registry.mjs";
import { connectCdpBrowser, createCdpAdapterExecutor, resolveCdpUrl } from "./cdp_session.mjs";
import { runPublishWorkflow } from "./publish_runner.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_ADAPTERS_DIR = path.resolve(__dirname, "../adapters");

function parsePathMappingValue(raw, target) {
  const trimmed = raw.trim();
  if (trimmed.startsWith("{")) {
    const parsed = JSON.parse(trimmed);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error("--path-mapping JSON must be an object.");
    }
    Object.assign(target, parsed);
    return;
  }
  const eqIdx = trimmed.indexOf("=");
  if (eqIdx <= 0 || eqIdx === trimmed.length - 1) {
    throw new Error(`Invalid --path-mapping value '${raw}'. Expected 'src=dst' or JSON object.`);
  }
  target[trimmed.slice(0, eqIdx)] = trimmed.slice(eqIdx + 1);
}

/**
 * Parse CLI arguments into structured options.
 * @param {string[]} argv
 */
export function parseCliArgs(argv) {
  const opts = {
    dir: undefined,
    manifest: undefined,
    targets: undefined,
    account: undefined,
    cdpPort: undefined,
    autoPublish: false,
    stageOnly: false,
    commitOnly: false,
    capabilities: false,
    screenshotDir: undefined,
    pathMapping: {},
    help: false,
  };

  const nextVal = (i, flag) => {
    if (i + 1 >= argv.length) throw new Error(`Missing value for ${flag}`);
    return argv[i + 1];
  };

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--help" || arg === "-h") {
      opts.help = true;
    } else if (arg === "--dir") {
      opts.dir = nextVal(i++, arg);
    } else if (arg === "--manifest") {
      opts.manifest = nextVal(i++, arg);
    } else if (arg === "--targets") {
      opts.targets = nextVal(i++, arg)
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
    } else if (arg === "--account") {
      opts.account = nextVal(i++, arg);
    } else if (arg === "--cdp-port") {
      const port = Number(nextVal(i++, arg));
      if (!Number.isInteger(port) || port <= 0) throw new Error(`Invalid --cdp-port: ${argv[i]}`);
      opts.cdpPort = port;
    } else if (arg === "--auto-publish") {
      opts.autoPublish = true;
    } else if (arg === "--stage-only") {
      opts.stageOnly = true;
    } else if (arg === "--commit") {
      opts.commitOnly = true;
    } else if (arg === "--capabilities") {
      opts.capabilities = true;
    } else if (arg === "--screenshot-dir") {
      opts.screenshotDir = nextVal(i++, arg);
    } else if (arg === "--path-mapping") {
      parsePathMappingValue(nextVal(i++, arg), opts.pathMapping);
    } else {
      throw new Error(`Unknown argument: ${arg}`);
    }
  }

  return opts;
}

function loadOrAssembleManifest(opts) {
  if (opts.manifest) {
    const absPath = path.resolve(opts.manifest);
    const parsed = JSON.parse(fs.readFileSync(absPath, "utf8"));
    return { ok: true, manifest: parsed, baseDir: path.dirname(absPath), source: "manifest" };
  }
  if (opts.dir) {
    const res = assembleManifestFromDir(opts.dir, {
      targets: opts.targets,
      account: opts.account,
    });
    if (!res.ok) return res;
    return { ok: true, manifest: res.manifest, baseDir: path.resolve(opts.dir), source: res.source };
  }
  return { ok: false, errors: ["Either --dir <workflow-dir> or --manifest <publish_manifest.json> is required."] };
}

async function defaultPromptConfirm(readyPlatforms) {
  if (!process.stdin.isTTY) return "n";
  const rl = readline.createInterface({ input: process.stdin, output: process.stderr });
  try {
    const answer = await rl.question(
      `Ready platforms: [${readyPlatforms.join(", ")}]. Confirm publish? (all / comma-separated / n): `
    );
    return answer.trim();
  } finally {
    rl.close();
  }
}

/**
 * Execute the full publish CLI pipeline with injectable browser/prompt dependencies for testing.
 */
export async function executePublishCli(argv, deps = {}) {
  let opts;
  try {
    opts = parseCliArgs(argv);
  } catch (err) {
    return { exitCode: 1, error: err instanceof Error ? err.message : String(err) };
  }

  if (opts.help) {
    return {
      exitCode: 0,
      helpText:
        "Usage: node publish_cli.mjs (--dir <dir> | --manifest <file> | --capabilities) [--targets p1,p2] " +
        "[--account name] [--cdp-port 9222] [--path-mapping src=dst] [--stage-only | --commit | --auto-publish]",
    };
  }

  const adaptersDir = deps.adaptersDir || DEFAULT_ADAPTERS_DIR;
  const registry = loadAdapterRegistry(adaptersDir);

  if (opts.capabilities) {
    return {
      exitCode: 0,
      capabilities: summarizeCapabilities(registry, opts.targets),
    };
  }

  const loaded = loadOrAssembleManifest(opts);
  if (!loaded.ok) {
    return { exitCode: 1, error: loaded.errors.join("; "), errors: loaded.errors };
  }

  const manifest = {
    ...loaded.manifest,
    ...(opts.account ? { account: opts.account } : {}),
    ...(opts.targets?.length ? { targets: opts.targets } : {}),
  };

  const validation = validateManifest(manifest);
  if (!validation.valid) {
    const errors = validation.errors.map((e) => `${e.field}: ${e.message}`);
    return { exitCode: 1, error: errors.join("; "), errors };
  }

  const cdpUrl = opts.cdpPort
    ? `http://127.0.0.1:${opts.cdpPort}`
    : resolveCdpUrl(manifest.account || "default");
  const screenshotDir = opts.screenshotDir
    ? path.resolve(opts.screenshotDir)
    : path.join(loaded.baseDir, "publish_screenshots");

  const connectBrowserFn = deps.connectBrowserFn || connectCdpBrowser;
  const createExecutorFn = deps.createExecutorFn || createCdpAdapterExecutor;
  const promptFn = deps.promptFn || defaultPromptConfirm;

  const { context } = await connectBrowserFn({ cdpUrl });
  const adapterExecutor = createExecutorFn({ context, screenshotDir });

  if (opts.commitOnly) {
    const { supported, skipped } = filterTargetsByCapability(manifest, registry);
    const published = [];
    const failed = [];
    for (const item of supported) {
      try {
        const tab = typeof adapterExecutor.findOpenTab === "function"
          ? await adapterExecutor.findOpenTab(item.adapter)
          : null;
        if (!tab) {
          failed.push({
            platform: item.platform,
            reason: `No open staged tab found for '${item.platform}'. Run --stage-only first.`,
          });
          continue;
        }
        const res = await adapterExecutor.commit({
          platform: item.platform,
          staged: { tabHandle: tab },
          adapter: item.adapter,
          capability: item.capability,
        });
        published.push({ platform: item.platform, ...res });
      } catch (err) {
        failed.push({
          platform: item.platform,
          reason: err instanceof Error ? err.message : String(err),
        });
      }
    }
    return {
      exitCode: failed.length > 0 && published.length === 0 ? 1 : 0,
      workflow: { status: "completed", published, failed, blocked: [], skipped },
      screenshotDir,
    };
  }

  const pathMapping = Object.keys(opts.pathMapping).length > 0 ? opts.pathMapping : undefined;

  const workflow = await runPublishWorkflow({
    manifest,
    registry,
    adapterExecutor,
    autoPublish: opts.autoPublish,
    pathMapping,
  });

  if (opts.autoPublish || opts.stageOnly || workflow.status !== "awaiting_confirmation") {
    return { exitCode: 0, workflow, screenshotDir };
  }

  if (workflow.ready.length === 0) {
    return { exitCode: 0, workflow, screenshotDir };
  }

  const answer = (await promptFn(workflow.ready.map((r) => r.platform))) || "";
  const normalized = answer.trim().toLowerCase();
  if (!normalized || normalized === "n" || normalized === "no") {
    return { exitCode: 0, workflow, screenshotDir };
  }

  const selected =
    normalized === "all" || normalized === "y" || normalized === "yes"
      ? "all"
      : answer
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);

  const committed = await workflow.commit(selected);
  return { exitCode: 0, workflow: committed, screenshotDir };
}

function summarizeResult(res) {
  if (res.helpText) {
    console.log(res.helpText);
    return;
  }
  if (res.capabilities) {
    console.log(JSON.stringify(res.capabilities, null, 2));
    return;
  }
  if (res.error) {
    console.error(JSON.stringify({ ok: false, error: res.error, errors: res.errors }, null, 2));
    return;
  }
  const wf = res.workflow;
  const sanitize = (items = []) =>
    items.map(({ tabHandle: _tab, adapter: _adp, capability: _cap, ...rest }) => rest);
  console.log(
    JSON.stringify(
      {
        ok: true,
        status: wf.status,
        screenshotDir: res.screenshotDir,
        ready: sanitize(wf.ready),
        published: wf.published,
        failed: wf.failed,
        blocked: sanitize(wf.blocked),
        skipped: wf.skipped,
      },
      null,
      2
    )
  );
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  executePublishCli(process.argv.slice(2))
    .then((res) => {
      summarizeResult(res);
      process.exit(res.exitCode);
    })
    .catch((err) => {
      console.error(JSON.stringify({ ok: false, error: err instanceof Error ? err.message : String(err) }, null, 2));
      process.exit(1);
    });
}
