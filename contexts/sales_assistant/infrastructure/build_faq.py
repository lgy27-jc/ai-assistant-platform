"""离线构建并校验候选 FAQ 集合，发布时人工更新 FAQ_COLLECTION。"""

import argparse

from contexts.sales_assistant.infrastructure.faq import load_faq
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.vectorstore import build_collection, collection_exists, search_similar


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
        [f"{entry.question}\n{entry.answer}" for entry in entries],
        settings=settings,
        metadatas=[entry.model_dump() for entry in entries],
    )
    for question, keyword in (("如何报名入学？", "报名"), ("可以试听吗？", "试听")):
        found = search_similar(
            candidate,
            question,
            settings=settings,
            top_k=settings.retrieval_top_k,
            score_threshold=settings.faq_score_threshold,
        )
        if not any(keyword in row.get("metadata", {}).get("question", "") for row in found):
            raise ValueError(f"候选集合未通过检索校验（{keyword}）。当前已发布集合仍可使用。")
    return name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True, help="候选集合名，如 sales_faq_20261211")
    args = parser.parse_args()
    name = build_candidate(args.candidate, get_settings())
    print(f"候选集合 {name} 通过校验。发布时将 FAQ_COLLECTION 指向 {args.candidate}。")


if __name__ == "__main__":
    main()
