"""打包快照的取舍：只取 768 集合、跳过锁文件、写入课件指纹。

这三条错了都不会在打包时报错，只会在别人机器上表现为"体积翻倍""解压后起不来"
或"课件换了却一直用旧库"，所以逐条锁住。
"""

import json
import zipfile

from contexts.teaching_assistant import make_snapshot, start_local


def _fake_db(tmp_path):
    """造一个同时有 d768 / d1024 两套集合的库目录，外加锁文件。"""
    db = tmp_path / "milvus.db"
    for name in ("teaching_assistant_chunks_d768", "teaching_assistant_chunks_rag_d768",
                 "teaching_assistant_chunks_d1024"):
        folder = db / "collections" / name
        (folder / "partitions").mkdir(parents=True)
        (folder / "manifest.json").write_text("{}", encoding="utf-8")
        (folder / "partitions" / "data.parquet").write_bytes(b"x")
        (folder / "LOCK").write_text("locked", encoding="utf-8")
    (db / "databases" / "default").mkdir(parents=True)
    return db


def test_collect_keeps_only_768_and_skips_lock(tmp_path):
    db = _fake_db(tmp_path)

    picked = make_snapshot.collect(db)
    names = [rel for _, rel in picked]

    assert all("_d768" in rel or rel.startswith("databases/") for rel in names)
    assert not any(rel.endswith("LOCK") for rel in names)


def test_build_writes_meta_with_docs_fingerprint(tmp_path, monkeypatch):
    """没有这份清单，启动器就判不出"课件换过没有"，只能靠人记住。"""
    db = _fake_db(tmp_path)
    docs = tmp_path / "data" / "docs"
    docs.mkdir(parents=True)
    (docs / "a.md").write_text("课件", encoding="utf-8")
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)
    out = tmp_path / "snap.zip"

    assert make_snapshot.build(db, out) == 0
    with zipfile.ZipFile(out) as archive:
        meta = json.loads(archive.read(start_local.SNAPSHOT_META).decode("utf-8"))
        names = archive.namelist()

    assert meta["docs"] == start_local.docs_fingerprint()
    assert sorted(meta["collections"]) == [
        "teaching_assistant_chunks_d768",
        "teaching_assistant_chunks_rag_d768",
    ]
    assert not any("d1024" in name for name in names)


def test_build_refuses_empty_db(tmp_path):
    """库里没有 768 集合时不能生成一个空包，否则组员拿到的是"解压成功但检索为空"。"""
    empty = tmp_path / "milvus.db"
    (empty / "collections").mkdir(parents=True)

    assert make_snapshot.build(empty, tmp_path / "snap.zip") == 1
    assert not (tmp_path / "snap.zip").exists()


def test_check_flags_foreign_collections_and_missing_meta(tmp_path, monkeypatch):
    """校验要能指出具体问题，而不是只说"不通过"。"""
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("collections/teaching_assistant_chunks_d1024/manifest.json", "{}")
        archive.writestr("collections/teaching_assistant_chunks_d768/LOCK", "x")

    assert make_snapshot.check(bad) == 2
