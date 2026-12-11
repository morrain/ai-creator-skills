import { describe, it } from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { loadAdapterRegistry } from "../scripts/adapter_registry.mjs";
import { runPublishWorkflow, resolvePlatformPayload } from "../scripts/publish_runner.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ADAPTERS_DIR = path.resolve(__dirname, "../adapters");

function buildVideoManifest(overrides = {}) {
  return {
    content_type: "video",
    media: {
      video_path: "/tmp/final_9x16.mp4",
      cover_path: "/tmp/cover_9x16.png",
    },
    common: {
      title: "AI 算力新周期",
      description: "深度拆解产业链数据。",
      tags: ["#AI", "#算力"],
    },
    targets: ["wechat_channels", "douyin", "xiaohongshu", "youtube"],
    ...overrides,
  };
}

describe("runPublishWorkflow", () => {
  it("rejects invalid manifest before invoking any adapter", async () => {
    let called = false;
    const registry = loadAdapterRegistry(ADAPTERS_DIR);
    const result = await runPublishWorkflow({
      manifest: { content_type: "video", media: {}, common: { title: "" }, targets: [] },
      registry,
      adapterExecutor: {
        stage: async () => {
          called = true;
          return { status: "ready" };
        },
        commit: async () => ({ status: "published" }),
      },
    });

    assert.equal(result.status, "invalid_manifest");
    assert.equal(called, false);
    assert.ok(result.errors.length > 0);
  });

  it("stages all supported platforms, isolates blocked ones, and only commits human-approved targets", async () => {
    const registry = loadAdapterRegistry(ADAPTERS_DIR);
    const stagedOrder = [];
    const committedPlatforms = [];

    const adapterExecutor = {
      stage: async ({ platform, payload }) => {
        stagedOrder.push(platform);
        if (platform === "douyin") {
          return {
            status: "blocked",
            code: "LOGIN_REQUIRED",
            reason: "抖音登录态已过期，请扫码登录后重试",
            screenshotPath: "/tmp/douyin_blocked.png",
          };
        }
        return {
          status: "ready",
          screenshotPath: `/tmp/${platform}_ready.png`,
          summary: { title: payload.title },
        };
      },
      commit: async ({ platform }) => {
        committedPlatforms.push(platform);
        return { status: "published", url: `https://example.com/${platform}/123` };
      },
    };

    const stagedResult = await runPublishWorkflow({
      manifest: buildVideoManifest({
        targets: ["wechat_channels", "douyin", "xiaohongshu", "unknown_site"],
        overrides: {
          xiaohongshu: { title: "小红书定制标题" },
        },
      }),
      registry,
      adapterExecutor,
      autoPublish: false,
    });

    assert.equal(stagedResult.status, "awaiting_confirmation");
    assert.deepEqual(stagedOrder, ["wechat_channels", "douyin", "xiaohongshu"]);
    assert.deepEqual(
      stagedResult.ready.map((r) => r.platform),
      ["wechat_channels", "xiaohongshu"]
    );
    assert.equal(stagedResult.ready[1].summary.title, "小红书定制标题");
    assert.deepEqual(
      stagedResult.blocked.map((b) => b.platform),
      ["douyin"]
    );
    assert.deepEqual(
      stagedResult.skipped.map((s) => s.platform),
      ["unknown_site"]
    );
    assert.deepEqual(committedPlatforms, []);

    const finalResult = await stagedResult.commit(["xiaohongshu"]);
    assert.equal(finalResult.status, "completed");
    assert.deepEqual(committedPlatforms, ["xiaohongshu"]);
    assert.deepEqual(
      finalResult.published.map((p) => p.platform),
      ["xiaohongshu"]
    );
  });

  it("immediately commits all ready platforms when autoPublish is true", async () => {
    const registry = loadAdapterRegistry(ADAPTERS_DIR);
    const committedPlatforms = [];

    const result = await runPublishWorkflow({
      manifest: buildVideoManifest({ targets: ["wechat_channels", "youtube"] }),
      registry,
      autoPublish: true,
      adapterExecutor: {
        stage: async ({ platform }) => ({
          status: "ready",
          screenshotPath: `/tmp/${platform}_ready.png`,
          summary: {},
        }),
        commit: async ({ platform }) => {
          committedPlatforms.push(platform);
          return { status: "published" };
        },
      },
    });

    assert.equal(result.status, "completed");
    assert.deepEqual(committedPlatforms, ["wechat_channels", "youtube"]);
    assert.equal(result.published.length, 2);
  });

  it("defaults is_ai_generated and is_original to true and allows per-platform overrides including collection", () => {
    const manifest = buildVideoManifest({
      common: { title: "AI 算力", description: "测试" },
      overrides: {
        youtube: { collection: "AI硬件周报", is_original: false },
      },
    });
    const wxPayload = resolvePlatformPayload(manifest, "wechat_channels");
    assert.equal(wxPayload.is_ai_generated, true);
    assert.equal(wxPayload.is_original, true);
    assert.equal(wxPayload.collection, undefined);

    const ytPayload = resolvePlatformPayload(manifest, "youtube");
    assert.equal(ytPayload.is_ai_generated, true);
    assert.equal(ytPayload.is_original, false);
    assert.equal(ytPayload.collection, "AI硬件周报");
  });
});
