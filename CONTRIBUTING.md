# 协作规范

## 分支

- `main`：可发布版本，只接受来自 `develop` 的合并
- `develop`：集成分支
- `feature/<context>-<简述>`：新功能
- `fix/<简述>`：缺陷修复
- `chore/<简述>`：配置、依赖、文档

## Commit

采用 Conventional Commits：

```
feat(sales): 添加线索导入接口
fix(practice): 修复答题超时统计
docs: 更新 README
```

正文说明动机与影响，不写无信息量的 `update`。

## PR

1. 从 `develop` 切出分支，一个 PR 只做一件事。
2. 提交前运行 `pytest` 与 `lint-imports`。
3. PR 描述包含：变更内容、验证方式、关联 issue。
4. 至少一人 review 通过后合并；合并后删除源分支。
