import test from "node:test";
import assert from "node:assert/strict";
import { login, normalizeProfile, profile, studyTimes } from "./mbz-session.js";

test("登录时发送学院要求的两个字段，读取资料时仅使用令牌", async t => {
  const mobile = "13800000000";
  const password = "example-only";
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    requests.push({ url, ...options });
    const data = requests.length === 1 ? { token: "example-token" }
      : { userInfo: { nickname: "学员甲", mobile, avatar: "https://cdn.example.com/student.jpg", password: "omit" } };
    return Response.json({ code: 20000, data });
  });
  const user = normalizeProfile(await profile(await login(mobile, password)));
  assert.deepEqual(user, {
    name: "学员甲", studentId: mobile, avatar: "https://cdn.example.com/student.jpg",
    maskedPhone: "138****0000", registeredAt: "", memberId: "",
  });
  assert.equal(requests[0].url, "https://www.mbz-edu.cn/educenter/member/login");
  assert.equal(requests[0].method, "POST");
  assert.deepEqual(JSON.parse(requests[0].body), { mobile, password });
  assert.equal(requests[1].url, "https://www.mbz-edu.cn/educenter/member/getMemberInfo");
  assert.equal(requests[1].method, "GET");
  assert.equal(requests[1].headers.token, "example-token");
  assert.equal(requests[1].body, undefined);
});

test("学院 ID 与学习查询标识分开，学习时长区分零与缺失", async t => {
  const user = normalizeProfile({ mobile: "13800000000", id: "1234567890123456789", gmtCreate: "2026-09-01 12:34:56" });
  assert.equal(user.memberId, "1234567890123456789");
  assert.equal(user.registeredAt, "2026-09-01");
  assert.equal(user.studentId, "13800000000");
  const fetchStudy = t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, "https://www.mbz-edu.cn/educenter/member/getUcenterInfo");
    assert.equal(options.headers.token, "test-session");
    return Response.json({ code: 20000, data: { userInfo: { dayStudyTime: 0, weekStudyTime: "3721", monthStudyTime: null } } });
  });
  assert.deepEqual(await studyTimes("test-session"), [0, 3721, null]);
  fetchStudy.mock.mockImplementation(() => Response.json({ code: 20000, data: {} }));
  await assert.rejects(studyTimes("test-session"), /暂无学习时长/);
});

test("头像兼容学院相对路径和备用字段，无有效地址时保留默认头像", () => {
  assert.equal(normalizeProfile({ headImg: "/images/class.png" }).avatar, "https://www.mbz-edu.cn/images/class.png");
  assert.equal(normalizeProfile({ avatar: " ", avatarUrl: "//cdn.example.com/me.png" }).avatar, "https://cdn.example.com/me.png");
  for (const avatar of [null, 123, "", "javascript:foo()", "data:text/plain,x", "https://["]) {
    assert.equal(normalizeProfile({ avatar }).avatar, "");
  }
});

test("HTTP 200 仍需验证业务码和登录令牌，失效令牌不能读取资料", async t => {
  const request = t.mock.method(globalThis, "fetch", async () =>
    Response.json({ code: 20002, message: "内部异常 SQL 1146" }));
  await assert.rejects(login("example", "example"), { message: "未能登录，请检查账号和密码或稍后重试。" });
  request.mock.mockImplementation(() => Response.json({ code: 20000, data: {} }));
  await assert.rejects(login("example", "example"), { message: "未能登录，请稍后重试。" });
  request.mock.mockImplementation(() => Response.json({ code: 20003, message: "请重新登录" }));
  await assert.rejects(profile("expired"), { unauthorized: true });
});
