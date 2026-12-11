/**
 * Multi-platform staging scheduler and confirmation state machine for social-publisher.
 */

import { validateManifest } from "./validate_manifest.mjs";
import { filterTargetsByCapability } from "./adapter_registry.mjs";

/**
 * Merge common metadata, media assets, and platform-specific overrides into a single payload.
 * @param {any} manifest
 * @param {string} platform
 */
export function resolvePlatformPayload(manifest, platform, defaultPathMapping) {
  const override = manifest.overrides?.[platform] || {};
  return {
    content_type: manifest.content_type,
    account: manifest.account || "default",
    title: override.title ?? manifest.common.title,
    description: override.description ?? manifest.common.description ?? "",
    tags: override.tags ?? manifest.common.tags ?? [],
    visibility: override.visibility ?? manifest.common.visibility ?? "public",
    is_ai_generated: override.is_ai_generated ?? manifest.common.is_ai_generated ?? true,
    is_original: override.is_original ?? manifest.common.is_original ?? true,
    collection: override.collection ?? manifest.common.collection,
    video_path: manifest.media.video_path,
    images: manifest.media.images,
    cover_path: override.cover_path ?? manifest.media.cover_path,
    path_mapping: override.path_mapping ?? manifest.path_mapping ?? defaultPathMapping,
  };
}

/**
 * Execute Multi-Tab Staging Confirmation workflow across target platforms.
 * @param {{
 *   manifest: any,
 *   registry: Map<string, any>,
 *   adapterExecutor: {
 *     stage: (ctx: { platform: string, payload: any, adapter: any, capability: any }) => Promise<any>,
 *     commit: (ctx: { platform: string, staged: any, adapter: any, capability: any }) => Promise<any>
 *   },
 *   autoPublish?: boolean,
 *   pathMapping?: Record<string, string>
 * }} options
 */
export async function runPublishWorkflow({
  manifest,
  registry,
  adapterExecutor,
  autoPublish = false,
  pathMapping,
}) {
  const validation = validateManifest(manifest);
  if (!validation.valid) {
    return {
      status: "invalid_manifest",
      errors: validation.errors,
      ready: [],
      blocked: [],
      skipped: [],
    };
  }

  const { supported, skipped } = filterTargetsByCapability(manifest, registry);
  const ready = [];
  const blocked = [];

  for (const target of supported) {
    const payload = resolvePlatformPayload(manifest, target.platform, pathMapping);
    try {
      const outcome = await adapterExecutor.stage({
        platform: target.platform,
        payload,
        adapter: target.adapter,
        capability: target.capability,
      });

      if (outcome?.status === "ready") {
        ready.push({
          platform: target.platform,
          adapter: target.adapter,
          capability: target.capability,
          screenshotPath: outcome.screenshotPath,
          summary: outcome.summary ?? { title: payload.title },
          tabHandle: outcome.tabHandle,
        });
      } else {
        blocked.push({
          platform: target.platform,
          code: outcome?.code || "STAGE_BLOCKED",
          reason: outcome?.reason || "Platform staging paused or blocked.",
          summary: outcome?.summary,
          screenshotPath: outcome?.screenshotPath,
          tabHandle: outcome?.tabHandle,
        });
        if (outcome?.code === "STAGE_INCOMPLETE") {
          break;
        }
      }
    } catch (err) {
      blocked.push({
        platform: target.platform,
        code: "ADAPTER_ERROR",
        reason: err instanceof Error ? err.message : String(err),
      });
    }
  }

  const commit = async (selectedPlatforms) => {
    const allowAll = !selectedPlatforms || selectedPlatforms === "all";
    const selectedSet = allowAll ? null : new Set(selectedPlatforms);
    const toCommit = ready.filter((item) => allowAll || selectedSet.has(item.platform));

    const published = [];
    const failed = [];

    for (const item of toCommit) {
      try {
        const res = await adapterExecutor.commit({
          platform: item.platform,
          staged: item,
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
      status: "completed",
      published,
      failed,
      blocked,
      skipped,
    };
  };

  if (autoPublish) {
    return commit("all");
  }

  return {
    status: "awaiting_confirmation",
    ready,
    blocked,
    skipped,
    commit,
  };
}
