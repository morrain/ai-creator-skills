import { describe, it } from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { loadAdapterRegistry, filterTargetsByCapability, summarizeCapabilities } from "../scripts/adapter_registry.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ADAPTERS_DIR = path.resolve(__dirname, "../adapters");

describe("adapterRegistry", () => {
  it("loads the four MVP platform adapters and excludes _template", () => {
    const registry = loadAdapterRegistry(ADAPTERS_DIR);
    assert.ok(registry.has("wechat_channels"));
    assert.ok(registry.has("douyin"));
    assert.ok(registry.has("xiaohongshu"));
    assert.ok(registry.has("youtube"));
    assert.equal(registry.has("_template"), false);
  });

  it("filters targets by content_type capability and reports skipped platforms with reasons", () => {
    const registry = loadAdapterRegistry(ADAPTERS_DIR);
    const { supported, skipped } = filterTargetsByCapability(
      {
        content_type: "image_text",
        targets: ["wechat_channels", "douyin", "xiaohongshu", "youtube", "bilibili"],
      },
      registry
    );

    assert.deepEqual(
      supported.map((s) => s.platform),
      ["douyin", "xiaohongshu"]
    );
    assert.deepEqual(
      skipped.map((s) => s.platform),
      ["wechat_channels", "youtube", "bilibili"]
    );
    assert.ok(skipped.every((s) => typeof s.reason === "string" && s.reason.length > 0));
  });

  it("summarizes platform capabilities and constraints for upstream workflows", () => {
    const registry = loadAdapterRegistry(ADAPTERS_DIR);
    const summary = summarizeCapabilities(registry, ["wechat_channels", "douyin"]);
    assert.deepEqual(Object.keys(summary).sort(), ["douyin", "wechat_channels"]);
    assert.equal(summary.wechat_channels.capabilities.video.max_title_length, 16);
    assert.equal(summary.douyin.capabilities.video.max_tags, 5);
    assert.equal(summary.douyin.capabilities.image_text.max_images, 35);
  });
});
