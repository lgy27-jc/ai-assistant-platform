# exam_paper_generation · 出题生产者

实现 `contexts.self_practice.domain.ports.QuestionGenerationPort`，只有
`domain + infrastructure` 两层、不暴露 REST API。

## 结构

```
contexts/exam_paper_generation/
├── domain/
│   ├── markdown.py        # Markdown 清洗、内容长度、代码块提取、摘要融合、超长切分
│   ├── question_plan.py   # 题量映射（练习 10~15/3~5/1/1；考试 20/5/1/1）
│   ├── code_blank.py      # 确定性挖空 ___(N)___（tokenize 优先，正则兜底）
│   └── prompts.py         # 选择/论述/场景 Prompt（含 OCR 纠错与 JSON 约束）
└── infrastructure/
    ├── adapter.py         # QuestionGenerationAdapter
    └── schemas.py         # LLM JSON 输出 schema
```

依赖：只允许 `shared` + `contexts.self_practice.domain.ports`。

## 出题流程

1. `clean_markdown` 清洗课件残留（项目符号、箭头、图片引用、私有区字符）；
2. `content_length` + `has_code_block` 决定题量；
3. 概念类题型去掉代码块后调 LLM（选择/论述/场景）；
4. 代码填空从原代码块**确定性挖空**，答案取原文标识符，不编造；
5. 单题型失败只丢弃该题型；全部失败抛 `LLMUnavailableError`；
6. `Question.points` 一律填 0，由 self_practice 统一赋 100 分制。

## 题量映射

| 场景 | 不定项 | 论述 | 代码 | 场景 |
|---|---|---|---|---|
| 练习 <1500 字 | 10 | 3 | 1（有 ≥15 行代码块） | 1 |
| 练习 1500–4000 字 | 12 | 4 | 同上 | 1 |
| 练习 >4000 字 | 15 | 5 | 同上 | 1 |
| 章节考试 | 20 | 5 | 1（有代码块时） | 1 |

## 失败语义

| 场景 | 行为 |
|---|---|
| `courseDocument` 为空 | `ContentMissingError`（40410） |
| 章节摘要全空 | `BadRequestError`（40000「该章节暂无可考内容」） |
| 某题型 LLM 输出非 JSON | `chat_json` 重试一次；仍失败丢弃该题型 |
| 全部题型无题 | `LLMUnavailableError`（503） |
| 无 ≥15 行代码块 | 代码题静默跳过（不提示） |

## 测试

```powershell
python -m pytest tests/exam_paper_generation -q
python -m ruff check contexts/exam_paper_generation tests/exam_paper_generation
```
