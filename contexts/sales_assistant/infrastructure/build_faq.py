"""离线构建并校验候选 FAQ 集合，发布时人工更新 FAQ_COLLECTION。"""

import argparse

from contexts.sales_assistant.infrastructure.faq import DenseFaq, load_faq
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.vectorstore import build_collection, collection_exists


def build_candidate(candidate: str, settings: Settings) -> str:
    if (
        not candidate.isascii()
        or not candidate.isidentifier()
        or candidate == settings.faq_collection
    ):
        raise ValueError("请用新的 ASCII 集合名，避免改写当前 FAQ 集合")
    if collection_exists(candidate, settings=settings):
        raise ValueError("候选集合已存在，请使用新的版本名")
    entries = load_faq()
    name = build_collection(
        candidate,
        # 用问题匹配游客的短问句，避免长回答稀释语义。完整原文随 metadata 返回。
        [entry.question for entry in entries],
        settings=settings,
        metadatas=[entry.model_dump() for entry in entries],
    )
    # 用线上适配器验证首条结果及版本，始终保持原发布配置不变。
    check = DenseFaq(settings.model_copy(update={"faq_collection": candidate}))
    for question, keyword in (
        ("如何报名入学？", "报名流程"),
        ("可以试听吗？", "试听"),
        ("包就业吗？", "包就业"),
        ("是否可自学？", "自学"),
        ("零基础应该学什么？", "零基础"),
    ):
        found = check.search(question)
        if not found or keyword not in found[0].question or found[0] not in entries:
            raise ValueError(f"候选集合未通过检索校验（{keyword}）。当前已发布集合仍可使用。")
    return name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True, help="候选集合名，如 sales_faq_20261211")
    args = parser.parse_args()
    name = build_candidate(args.candidate, get_settings())
    print(
        f"候选集合 {name} 通过校验。发布时设置 SALES_FAQ_MODE=dense 和 FAQ_COLLECTION={args.candidate}，重启服务。"
    )


if __name__ == "__main__":
    main()
