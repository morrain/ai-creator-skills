import { describe, it, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { assembleManifestFromDir } from "../scripts/assemble_manifest.mjs";
import { validateManifest } from "../scripts/validate_manifest.mjs";

describe("assembleManifestFromDir", () => {
  let tmpDir;

  beforeEach(() => {
    tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "sp-assemble-"));
  });

  afterEach(() => {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  });

  it("assembles a valid video manifest from workflow-daily-short-video artifacts", () => {
    fs.writeFileSync(path.join(tmpDir, "final_9x16.mp4"), "fake-mp4");
    fs.mkdirSync(path.join(tmpDir, "cover"));
    fs.writeFileSync(path.join(tmpDir, "cover", "cover_9x16.png"), "fake-png");
    fs.writeFileSync(
      path.join(tmpDir, "02_script_and_copy.json"),
      JSON.stringify({
        topic: "算力根本没见顶",
        publish_copy: {
          wechat_channels: { title: "视频号标题", desc: "视频号描述", tags: ["#AI"] },
          douyin: { title: "抖音标题", desc: "抖音描述", tags: ["#算力"] },
          xiaohongshu: { title: "小红书标题", desc: "小红书描述", tags: ["#科技"] },
          youtube_shorts: { title: "YT Title", desc: "YT Desc", tags: ["#AI"] },
        },
      })
    );

    const res = assembleManifestFromDir(tmpDir);
    assert.equal(res.ok, true);
    assert.equal(res.manifest.content_type, "video");
    assert.equal(res.manifest.media.video_path, path.join(tmpDir, "final_9x16.mp4"));
    assert.equal(res.manifest.media.cover_path, path.join(tmpDir, "cover", "cover_9x16.png"));
    assert.deepEqual(res.manifest.targets, ["wechat_channels", "douyin", "xiaohongshu", "youtube"]);
    assert.equal(res.manifest.overrides.youtube.title, "YT Title");
    assert.equal(validateManifest(res.manifest).valid, true);
  });

  it("assembles a valid image_text manifest from workflow-poster artifacts", () => {
    fs.mkdirSync(path.join(tmpDir, "assets"));
    fs.writeFileSync(path.join(tmpDir, "assets", "poster_1.png"), "p1");
    fs.writeFileSync(path.join(tmpDir, "assets", "poster_2.png"), "p2");
    fs.writeFileSync(
      path.join(tmpDir, "poster_post.md"),
      "一张图看懂大模型推理成本\n\n今年推理价格下降了十倍。\n#AI #大模型"
    );

    const res = assembleManifestFromDir(tmpDir);
    assert.equal(res.ok, true);
    assert.equal(res.manifest.content_type, "image_text");
    assert.deepEqual(res.manifest.media.images, [
      path.join(tmpDir, "assets", "poster_1.png"),
      path.join(tmpDir, "assets", "poster_2.png"),
    ]);
    assert.equal(res.manifest.common.title, "一张图看懂大模型推理成本");
    assert.deepEqual(res.manifest.common.tags, ["#AI", "#大模型"]);
    assert.equal(validateManifest(res.manifest).valid, true);
  });

  it("returns clear missing-file errors instead of a broken manifest when artifacts are incomplete", () => {
    fs.writeFileSync(
      path.join(tmpDir, "02_script_and_copy.json"),
      JSON.stringify({ topic: "缺视频", publish_copy: {} })
    );

    const res = assembleManifestFromDir(tmpDir);
    assert.equal(res.ok, false);
    assert.ok(res.errors.some((e) => e.includes("final_9x16.mp4")));
  });
});
