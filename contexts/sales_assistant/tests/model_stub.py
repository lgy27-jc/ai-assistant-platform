"""可重复的模型替身，检验工具链与业务约束。"""

import json

from shared.infrastructure.llm.fake import FakeLLMAdapter


def planning_model() -> FakeLLMAdapter:
    def respond(prompt, **_):
        request, _ = json.JSONDecoder().raw_decode(prompt)
        if request["phase"] == "recommendation":
            course = request["choices"][0]
            excerpt = course["intro"].split("。", 1)[0]
            if "。" in course["intro"]:
                excerpt += "。"
            return json.dumps(
                {"courseId": course["courseId"], "excerpt": excerpt}, ensure_ascii=False
            )
        output = _decide(request) if request["phase"] == "decision" else _answer(request)
        return json.dumps(output, ensure_ascii=False)

    return FakeLLMAdapter(responder=respond)


def _decide(req):
    message = req["question"]
    tools = {item["tool"] for item in req["observations"]}
    if req["contact_present"] and "capture_lead" not in tools:
        return {"action": "capture_lead"}
    if ("人工" in message or "联系我们" in message) and "human" not in tools:
        return {"action": "human"}
    if req["observations"]:
        if "faq" in tools and ("试听" in message or "怎么申请" in message) and "human" not in tools:
            return {"action": "human"}
        return {"action": "respond"}
    if "请假信" in message:
        return {"action": "out_of_scope"}
    if "2 天能看完吗" in message or "多久能学完" in message or "每天能学" in message:
        plan = {"action": "duration", "duration_mode": "study_days"}
        if "JavaSE 第一部分" in message:
            plan["course"] = "JavaSE 第一部分"
        if "30 分钟" in message:
            plan["daily_minutes"] = 30
        return plan
    if "多少分钟" in message:
        return {"action": "duration", "duration_mode": "course_time", "course": "JavaSE 第一部分"}
    if "包就业" in message:
        return {"action": "employment"}
    if "简历" in message or "模拟面试" in message:
        return {"action": "faq", "query": "就业指导 简历修改 模拟面试"}
    if "不留" in message:
        return {"action": "respond", "declined_contact": True}
    if message == "全部课程":
        return {"action": "list_courses", "scope": "all"}
    if message in {"有什么课程?", "有哪些课?", "请问,你们都有哪些课?", "课程有哪些", "我想学编程"}:
        return {"action": "list_courses"}
    if message in {"这门课主要讲什么?", "课程内容"}:
        return {"action": "course_detail"}
    if message.startswith("查课 "):
        return {"action": "course_detail", "course": message[3:]}
    if message.isdigit() and len(message) > 4:
        return {"action": "course_detail", "course": message}
    if req["selected_option"] or message.isdigit() or "实战课程" in message:
        choice = {"action": "choose"}
        if message.isdigit():
            choice["number"] = int(message)
        elif not req["selected_option"]:
            choice["query"] = message
        return choice
    if message == "Java基础":
        return {"action": "catalog", "job": message}
    if "后端工程师" in message:
        return {"action": "catalog", "job": "be_python"}
    if message == "后端开发":
        return {"action": "catalog", "direction": message}
    if message in {"想学编程", "你好"}:
        return {"action": "catalog"}
    if "试听" in message or "怎么申请" in message:
        return {"action": "faq", "query": "可以试听吗", "intent": "enrollment_faq"}
    if "退款" in message:
        return {"action": "faq", "query": "全额退款政策"}
    return {"action": "clarify"}


def _answer(req):
    observations = req["observations"]
    statuses = {item["status"] for item in observations}
    answer = "小聪可以帮您看看。"
    if req["final_action"] == "out_of_scope":
        answer = "小聪可以帮您了解课程和报名。您想了解哪个学习方向呢？"
    elif "ready_to_commit" in statuses:
        answer = ""
    elif "daily_time_required" in statuses:
        answer = "您每天大概能安排多长时间学习呢？"
    elif "course_required" in statuses:
        answer = "您想了解哪门课程呢？"
    elif "no_option_table" in statuses:
        answer = "现在还没有可以选的项目。您想先看看课程方向吗？"
    elif "selection_expired" in statuses or "invalid_option" in statuses:
        answer = "没有找到这个选项，您可以重新选择。"
    elif "no_evidence" in statuses:
        answer = "这项信息小聪暂时没查到。"
    elif req["question"] == "你好":
        answer = "你好！我是小聪～您想先了解哪个方向？"
    for item in observations:
        if item.get("estimated_days"):
            answer = f"按课程课时估算需要 {item['estimated_days']} 天，不含额外练习。"
        elif item.get("course_minutes") and item["status"] == "found":
            answer = f"这门课共 {item['course_minutes']} 分钟。"
        if item["tool"] in {"faq", "employment"} and item.get("entries"):
            first = item["entries"][0]["answer"]
            answer = f"小聪帮您查到啦。{first}"
        if item["tool"] == "course_detail" and item.get("course"):
            answer = item["course"].get("description") or "暂时没有查到这门课的简介。"
    return {"answer": answer, "invited_contact": req["can_invite_contact"]}
