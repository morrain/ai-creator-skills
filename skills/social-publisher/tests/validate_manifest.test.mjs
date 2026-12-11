import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { validateManifest } from "../scripts/validate_manifest.mjs";

describe("validateManifest", () => {
  it("accepts a valid video publish manifest", () => {
    const result = validateManifest({
      content_type: "video",
      media: {
        video_path: "/tmp/final_9x16.mp4",
        cover_path: "/tmp/cover_9x16.png",
      },
      common: {
        title: "算力狂飙根本没停",
        description: "博通与美光最新财报实锤。",
        tags: ["#AI硬件", "#算力"],
      },
      targets: ["wechat_channels", "douyin"],
    });

    assert.equal(result.valid, true);
    assert.deepEqual(result.errors, []);
  });

  it("accepts a valid image_text publish manifest with overrides", () => {
    const result = validateManifest({
      content_type: "image_text",
      media: {
        images: ["/tmp/p1.png", "/tmp/p2.png"],
      },
      common: {
        title: "一张图看懂 AI 芯片",
      },
      targets: ["xiaohongshu"],
      overrides: {
        xiaohongshu: {
          title: "小红书专属标题",
          tags: ["#科普"],
        },
      },
    });

    assert.equal(result.valid, true);
    assert.deepEqual(result.errors, []);
  });

  it("rejects missing required fields and unsupported content_type", () => {
    const result = validateManifest({
      content_type: "podcast",
      media: {},
      common: { title: "" },
      targets: [],
    });

    assert.equal(result.valid, false);
    const fields = result.errors.map((e) => e.field);
    assert.ok(fields.includes("content_type"));
    assert.ok(fields.includes("common.title"));
    assert.ok(fields.includes("targets"));
  });

  it("rejects video manifest missing video_path and image_text manifest missing images", () => {
    const videoMissing = validateManifest({
      content_type: "video",
      media: { cover_path: "/tmp/cover.png" },
      common: { title: "Title" },
      targets: ["douyin"],
    });
    assert.equal(videoMissing.valid, false);
    assert.ok(videoMissing.errors.some((e) => e.field === "media.video_path"));

    const imagesMissing = validateManifest({
      content_type: "image_text",
      media: { images: [] },
      common: { title: "Title" },
      targets: ["xiaohongshu"],
    });
    assert.equal(imagesMissing.valid, false);
    assert.ok(imagesMissing.errors.some((e) => e.field === "media.images"));
  });
});
