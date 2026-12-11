import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { parseCliArgs, executePublishCli } from "../scripts/publish_cli.mjs";

function createTempShortVideoDir() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sp-cli-video-"));
  fs.writeFileSync(path.join(dir, "final_9x16.mp4"), "fake-mp4");
  fs.writeFileSync(
    path.join(dir, "02_script_and_copy.json"),
    JSON.stringify({
      topic: "测试主题",
      publish_copy: {
        wechat_channels: { title: "视频号短标题", desc: "视频号正文", tags: ["#AI"] },
        douyin: { title: "抖音标题", desc: "抖音正文", tags: ["#AI"] },
      },
    })
  );
  return dir;
}

describe("parseCliArgs", () => {
  it("parses flags, targets, and both JSON and key=value path-mapping formats", () => {
    const parsed = parseCliArgs([
      "--dir",
      "/tmp/out",
      "--targets",
      "wechat_channels,douyin",
      "--account",
      "matrix_b",
      "--cdp-port",
      "9223",
      "--auto-publish",
      "--path-mapping",
      "/root/gdrive=G:\\MyDrive",
      "--path-mapping",
      '{"/data/media":"/mnt/media"}',
    ]);

    assert.equal(parsed.dir, "/tmp/out");
    assert.deepEqual(parsed.targets, ["wechat_channels", "douyin"]);
    assert.equal(parsed.account, "matrix_b");
    assert.equal(parsed.cdpPort, 9223);
    assert.equal(parsed.autoPublish, true);
    assert.deepEqual(parsed.pathMapping, {
      "/root/gdrive": "G:\\MyDrive",
      "/data/media": "/mnt/media",
    });
  });

  it("throws on malformed path-mapping argument", () => {
    assert.throws(
      () => parseCliArgs(["--dir", "/tmp/out", "--path-mapping", "invalid-no-equals"]),
      /path-mapping/i
    );
  });
});

describe("executePublishCli", () => {
  it("assembles directory, forwards pathMapping, and stops at staging in stage-only mode", async () => {
    const dir = createTempShortVideoDir();
    const stagedCalls = [];
    const committedCalls = [];

    try {
      const result = await executePublishCli(
        [
          "--dir",
          dir,
          "--targets",
          "wechat_channels,douyin",
          "--stage-only",
          "--path-mapping",
          `${dir}=G:\\Sync\\2026-12-11`,
        ],
        {
          connectBrowserFn: async () => ({
            browser: { close: async () => {} },
            context: {},
          }),
          createExecutorFn: () => ({
            stage: async ({ platform, payload }) => {
              stagedCalls.push({ platform, pathMapping: payload.path_mapping });
              return {
                status: "ready",
                screenshotPath: path.join(dir, `${platform}_ready.png`),
                summary: { title: payload.title },
              };
            },
            commit: async ({ platform }) => {
              committedCalls.push(platform);
              return { status: "published" };
            },
          }),
        }
      );

      assert.equal(result.exitCode, 0);
      assert.equal(result.workflow.status, "awaiting_confirmation");
      assert.equal(stagedCalls.length, 2);
      assert.deepEqual(stagedCalls[0].pathMapping, { [dir]: "G:\\Sync\\2026-12-11" });
      assert.deepEqual(committedCalls, []);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it("commits only user-selected platforms when interactive promptFn returns subset", async () => {
    const dir = createTempShortVideoDir();
    const committedCalls = [];

    try {
      const result = await executePublishCli(
        ["--dir", dir, "--targets", "wechat_channels,douyin"],
        {
          connectBrowserFn: async () => ({
            browser: { close: async () => {} },
            context: {},
          }),
          createExecutorFn: () => ({
            stage: async ({ platform, payload }) => ({
              status: "ready",
              screenshotPath: path.join(dir, `${platform}_ready.png`),
              summary: { title: payload.title },
            }),
            commit: async ({ platform }) => {
              committedCalls.push(platform);
              return { status: "published" };
            },
          }),
          promptFn: async () => "douyin",
        }
      );

      assert.equal(result.exitCode, 0);
      assert.equal(result.workflow.status, "completed");
      assert.deepEqual(committedCalls, ["douyin"]);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });

  it("returns exitCode 1 when neither --dir nor --manifest is provided", async () => {
    const result = await executePublishCli([], {});
    assert.equal(result.exitCode, 1);
    assert.match(result.error, /--dir|--manifest/);
  });

  it("outputs aggregated platform capabilities without connecting to Chrome when --capabilities is passed", async () => {
    let connected = false;
    const result = await executePublishCli(["--capabilities", "--targets", "wechat_channels,xiaohongshu"], {
      connectBrowserFn: async () => {
        connected = true;
        return { browser: {}, context: {} };
      },
    });
    assert.equal(result.exitCode, 0);
    assert.equal(connected, false);
    assert.equal(result.capabilities.wechat_channels.capabilities.video.max_title_length, 16);
    assert.equal(result.capabilities.xiaohongshu.capabilities.video.max_title_length, 20);
  });

  it("commits staged open tabs when --commit is passed", async () => {
    const dir = createTempShortVideoDir();
    const committedCalls = [];

    try {
      const result = await executePublishCli(
        ["--dir", dir, "--targets", "wechat_channels,douyin", "--commit"],
        {
          connectBrowserFn: async () => ({
            browser: { close: async () => {} },
            context: {},
          }),
          createExecutorFn: () => ({
            findOpenTab: async (adapter) =>
              adapter.platform === "douyin" ? { id: "tab-douyin" } : null,
            commit: async ({ platform, staged }) => {
              committedCalls.push({ platform, tabId: staged.tabHandle.id });
              return { status: "published" };
            },
          }),
        }
      );

      assert.equal(result.exitCode, 0);
      assert.equal(result.workflow.status, "completed");
      assert.deepEqual(committedCalls, [{ platform: "douyin", tabId: "tab-douyin" }]);
      assert.equal(result.workflow.published.length, 1);
      assert.equal(result.workflow.failed.length, 1);
      assert.equal(result.workflow.failed[0].platform, "wechat_channels");
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });
});
