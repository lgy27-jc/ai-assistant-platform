# 协作规范

## 分支

- `main`：可发布版本，只接受来自 `develop` 的合并
- `develop`：集成分支（每日可跑通）
- `feature/<context>-<简述>`：新功能，例如 `feature/practice-daily-quota`
- `fix/<简述>`、`chore/<简述>`

## Commit

Conventional Commits：

```
feat(practice): 增加每日出题限额
fix(teaching): 修复溯源字段未落库
docs(contract): 补充分页约定
```

正文写清动机与影响；一个 commit 只做一件事。

## 提交前（必须）

```powershell
.\scripts\check.cmd
```

= `pytest` + `lint-imports` + `ruff`。任何一项红都不提 PR。
没有装齐工具时脚本会给出安装提示，但 `pytest` 必须绿。

## PR 检查单

- [ ] 只改自己领域 / 测试 / README（未改 `shared`、`api`、`composition`、模型、契约）
- [ ] 新增接口符合 `docs/api-contract.md`（信封、分页、时间、身份、错误码）
- [ ] 路由未自带 `/api` 前缀，静态路由在 `{id}` 之前
- [ ] domain 不 import FastAPI/SQLAlchemy/其他上下文
- [ ] 有对应测试，且用 `tests/conftest.py` 的 fixture（不连 dev 库、不调真实 LLM）
- [ ] 更新领域 README（接口 / 分层 / 测试命令）
- [ ] 若改了契约：已获得组长同意并同步依赖方

## Review 检查单（reviewer）

1. 依赖方向是否合规（`lint-imports` 是否仍 4 kept）；
2. 是否手写响应字典、是否把异常文本暴露给前端；
3. 是否在路由里写业务逻辑 / 直接 commit；
4. LLM 输出是否有 JSON 校验 + 降级；
5. 空数据、限额、重复提交、外部失败是否处理；
6. 时间是否带时区、分页是否统一。

## 公共层与契约

- `shared/`、`api/`、`composition/`、`shared/infrastructure/db/models/` 由组长维护；
- 发现能力缺口：提 issue（场景 + 期望签名 + 影响领域），不要直接改；
- 契约（`docs/api-contract.md`、`docs/port-contract.md`、`contexts/self_practice/domain/ports.py`）
  变更需组长同意，并在 PR 描述里 @ 依赖方（尤其 `GradingPort` 的志豪/仕麒）。

## 完成定义（DoD）

- 接口可在 `/docs` 里调通，返回统一信封；
- 单元/接口测试通过，覆盖率不低于所在目录既有水平；
- 错误路径有测试（至少：参数错、无数据、外部失败）；
- README 更新；
- `pytest` + `lint-imports` 全绿。