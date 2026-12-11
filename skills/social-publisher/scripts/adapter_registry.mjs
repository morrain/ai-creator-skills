/**
 * Load Platform Adapter capability manifests and filter targets by content type.
 */

import fs from "node:fs";
import path from "node:path";

/**
 * Load all platform adapters from the adapters directory (excluding directories starting with '_').
 * @param {string} adaptersDir
 * @returns {Map<string, { platform: string, display_name: string, creator_url: string, capabilities: Record<string, any>, adapterDir: string }>}
 */
export function loadAdapterRegistry(adaptersDir) {
  const registry = new Map();
  if (!fs.existsSync(adaptersDir)) {
    return registry;
  }

  for (const entry of fs.readdirSync(adaptersDir, { withFileTypes: true })) {
    if (!entry.isDirectory() || entry.name.startsWith("_")) continue;
    const adapterDir = path.join(adaptersDir, entry.name);
    const manifestPath = path.join(adapterDir, "manifest.json");
    if (!fs.existsSync(manifestPath)) continue;

    const meta = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
    const platformId = meta.platform || entry.name;
    registry.set(platformId, {
      ...meta,
      platform: platformId,
      adapterDir,
    });
  }
  return registry;
}

/**
 * Partition manifest.targets into supported adapters and skipped targets with reasons.
 * @param {{ content_type: string, targets: string[] }} manifest
 * @param {Map<string, any>} registry
 * @returns {{ supported: Array<{ platform: string, adapter: any, capability: any }>, skipped: Array<{ platform: string, reason: string }> }}
 */
export function filterTargetsByCapability(manifest, registry) {
  const supported = [];
  const skipped = [];

  for (const platform of manifest.targets) {
    const adapter = registry.get(platform);
    if (!adapter) {
      skipped.push({ platform, reason: `Unknown platform adapter '${platform}'.` });
      continue;
    }
    const capability = adapter.capabilities?.[manifest.content_type];
    if (!capability) {
      const available = Object.keys(adapter.capabilities || {}).join(", ") || "none";
      skipped.push({
        platform,
        reason: `Platform '${platform}' does not support content_type '${manifest.content_type}' (supports: ${available}).`,
      });
      continue;
    }
    supported.push({ platform, adapter, capability });
  }

  return { supported, skipped };
}

/**
 * Summarize platform capabilities and field constraints for upstream content generators.
 * @param {Map<string, any>} registry
 * @param {string[]} [targets]
 */
export function summarizeCapabilities(registry, targets) {
  const filterSet = Array.isArray(targets) && targets.length > 0 ? new Set(targets) : null;
  const result = {};

  for (const [platform, adapter] of registry.entries()) {
    if (filterSet && !filterSet.has(platform)) continue;
    const capabilities = {};
    for (const [type, cap] of Object.entries(adapter.capabilities || {})) {
      const { entry: _entry, ...constraints } = cap;
      capabilities[type] = constraints;
    }
    result[platform] = {
      display_name: adapter.display_name,
      calibrated: adapter.calibrated ?? true,
      capabilities,
    };
  }
  return result;
}
