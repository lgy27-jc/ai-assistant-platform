import assert from "node:assert/strict";
import test from "node:test";
import { prewarmTeaching, resetTeachingWarmUp, teachingWarmUpStatus } from "./chat.js";

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

test("登录后立即预热：重复触发只发一次状态请求，完成即放行", async () => {
  resetTeachingWarmUp();
  let calls = 0;
  const api = { warmup: async () => { calls += 1; return { status: "done" }; } };
  prewarmTeaching(api);
  prewarmTeaching(api);
  await sleep(20);
  assert.equal(calls, 1);
  assert.deepEqual(teachingWarmUpStatus(), { started: true, ready: true, seconds: 0 });
});

test("预热进行中先保持等待，下一轮查询完成后放开", async () => {
  resetTeachingWarmUp();
  const replies = [{ status: "running" }, { status: "done" }];
  const api = { warmup: async () => replies.shift() ?? { status: "done" } };
  prewarmTeaching(api);
  await sleep(20);
  assert.equal(teachingWarmUpStatus().ready, false);
  await sleep(1100);
  assert.equal(teachingWarmUpStatus().ready, true);
});

test("预热失败或状态接口不可用时不锁死输入", async () => {
  resetTeachingWarmUp();
  prewarmTeaching({ warmup: async () => ({ status: "failed" }) });
  await sleep(20);
  assert.equal(teachingWarmUpStatus().ready, true);

  resetTeachingWarmUp();
  prewarmTeaching({ warmup: async () => { throw new Error("offline"); } });
  await sleep(20);
  assert.equal(teachingWarmUpStatus().ready, true);
});
