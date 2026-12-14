"""向量检索适配器：把 shared.vectorstore 的返回映射成领域对象。

业务侧只认 `ChunkRetrieverPort`，因此这里可以随时替换为
「向量 + 关键词混合检索」，不影响用例与路由。

**多课程**：一门课一个集合（见 `catalog.py`），这里逐个查询、合并、按分数排序再截断。
集合列表在装配时定好（`catalog.collection_bases`），不在检索时一个个试——试一个
不存在的集合同样要付一次查询向量化的钱。

合并**不是纯按分数取**：主课明确时给它保底名额，理由与代价见 `PRIMARY_COURSE_MARGIN`。

集合的 load 由 shared 统一负责：`shared.vectorstore.search_similar` 内部
`_ensure_loaded` 会在集合存在时先 `load_collection`，并按 `(milvus_uri, collection)`
在进程内只 load 一次。本适配器不再自己 load —— 多层各写一份不仅重复，
还会让同一进程对同一集合 load 两次。
"""

import math
from collections.abc import Sequence

from shared.infrastructure.config import Settings
from shared.infrastructure.vectorstore import search_similar

from ..domain.models import Chunk, RetrievedChunk

# ---- 课程级配额（合并阶段的取舍规则）----
#
# 要解决的问题：全局按分数取 top_k 时，主课条目会被**别的课**挤掉。典型是
# 「Python 的封装」——主课命中 0.618 排第 1，但第 2~5 名全是 dl 的 Anaconda
# 安装步骤（0.577 / 0.554 / 0.554）和 agent 的「2.2 安装依赖」（0.562）。
# 答案对，但「依据 5 处」里有 4 处是另一门课，学生点开一眼就看出不相干。
#
# 为什么用「主课保底名额」而不是「跨课一刀切掉」：切掉会连「本来就需要两门课
# 才能答」的题一起砍（问容器化，Docker 与 k8s 分属两门课）。
#
# 为什么必须带「主课置信」判定：主课判错时保底名额会把错的那门课塞得更满。
# 「集合怎么去重」就是这种题：ops 的「9.4 操作 set 集合数据」0.583 压过
# python 自己的「4. 集合 set」0.537，再给 ops 保底 3 个名额，等于把答案彻底
# 挤出候选。所以只在主课明显领先时才启用配额，否则原样返回。
#
# 1.06 的定值依据（12-14，22 题实扫，bge-base-zh 768）：主课领先幅度
#   最低的好题 = 「Python 的封装」0.618/0.577 = +7.4%；
#   最高的脏题 = 「集合怎么去重」0.583/0.551 = +5.5%。
# 两者之间只有 2 个百分点，取中点 6%。这不是最优值，是**分不开时的分界值**：
# 调高 → 越来越像「什么都不做」，调低 → 开始把「集合怎么去重」判成 ops 的题。
PRIMARY_COURSE_MARGIN = 1.06
PRIMARY_QUOTA_RATIO = 0.6


def _select_by_course(
    hits: Sequence[tuple[str, dict[str, object]]], top_k: int
) -> list[dict[str, object]]:
    """合并多门课的命中：主课明确时给它保底名额，否则纯按分数取。

    `hits` 是 `(课程键, 命中)`，课程键只用来分组，不参与打分。

    **代价（明写，不藏）**：主课明确时，其他课程即使分数更高也可能被挤到
    top_k 之外——这正是想要的效果，但它同时意味着「一门课只擦边答得上、
    另一门课答得更全」的题会偏向主课那门。实测 22 题里只影响 1 题。
    """
    if not hits:
        return []
    ordered = sorted(
        hits, key=lambda item: float(item[1].get("score") or 0.0), reverse=True
    )

    best_by_course: dict[str, float] = {}
    for course, hit in ordered:
        score = float(hit.get("score") or 0.0)
        # 不能写成 `score > best_by_course.get(course, 0.0)`：fake 向量与余弦负值
        # 都会让首条命中进不了字典（0 > 0 为假），后面 ranked[0] 直接越界。
        if course not in best_by_course or score > best_by_course[course]:
            best_by_course[course] = score

    ranked = sorted(best_by_course.items(), key=lambda item: item[1], reverse=True)
    primary, best = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0.0
    # runner_up 为 0 表示只有一门课有命中，配额自然没有副作用
    confident = best > 0 and (
        runner_up <= 0 or best >= runner_up * PRIMARY_COURSE_MARGIN
    )
    if not confident:
        return [hit for _, hit in ordered[:top_k]]

    quota = max(1, math.ceil(top_k * PRIMARY_QUOTA_RATIO))
    own = [hit for course, hit in ordered if course == primary][:quota]
    picked = list(own)
    for _, hit in ordered:
        if len(picked) >= top_k:
            break
        if any(hit is chosen for chosen in own):
            continue
        picked.append(hit)
    picked.sort(key=lambda hit: float(hit.get("score") or 0.0), reverse=True)
    return picked[:top_k]


class VectorChunkRetriever:
    """基于 Milvus（开发态 Lite）的多课程课件切片检索。"""

    def __init__(
        self, *, collections: Sequence[str], settings: Settings | None = None
    ) -> None:
        self._collections = tuple(collections)
        self._settings = settings

    def search(
        self, query: str, *, top_k: int, score_threshold: float
    ) -> list[RetrievedChunk]:
        tagged: list[tuple[str, dict[str, object]]] = []
        seen: set[str] = set()
        for base in self._collections:
            for hit in search_similar(
                base,
                query,
                settings=self._settings,
                top_k=top_k,
                score_threshold=score_threshold,
            ):
                text = str(hit.get("text") or "")
                # 同一份课件可能出现在两个课程目录，去重按正文，避免同一条重复占位
                if not text or text in seen:
                    continue
                seen.add(text)
                tagged.append((base, hit))

        results: list[RetrievedChunk] = []
        for hit in _select_by_course(tagged, top_k):
            metadata = hit.get("metadata") or {}
            results.append(
                RetrievedChunk(
                    chunk=Chunk(
                        text=str(hit.get("text") or ""),
                        chapter_id=str(metadata.get("chapterId") or ""),
                        chapter_title=str(metadata.get("chapterTitle") or ""),
                        heading_path=str(metadata.get("headingPath") or ""),
                    ),
                    score=float(hit.get("score") or 0.0),
                )
            )
        return results
