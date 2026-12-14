"""把当前向量库里 768 维那套集合打包成随仓库分发的快照。

**为什么要有这个脚本**
    重建向量库之后要重打包给组员用，而手写 `zip -qr` 有三个坑，每个都只在别人
    机器上才暴露：
      1. 会把 m3 的 d1024 集合一起打进去（体积翻倍，别人白下）；
      2. 会打上 `LOCK`（Milvus 运行时的锁文件，别人解压后可能起不来）；
      3. 不会写 `snapshot-meta.json`（启动器就判不出"课件换过没有"）。
    所以打包这件事不应该靠记命令。

用法（在仓库根执行，先确保服务已停——Milvus Lite 关闭时才把数据落盘完整）：

    python contexts/teaching_assistant/make_snapshot.py
    python contexts/teaching_assistant/make_snapshot.py --check    # 只校验现有快照

打包完记得把新 zip 提交，否则组员拉到的还是旧库。
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from contexts.teaching_assistant import start_local as sl  # noqa: E402 - 要复用它的常量与指纹

# 只认 768 维那套集合：仓库里可能同时躺着 m3 的 d1024（切回旧模型时留下的）。
DIM_TAG = "_d768"
KEEP_TOP = ("collections", "databases")
SKIP_NAMES = {"LOCK"}


def collect(db_path: Path) -> list[tuple[Path, str]]:
    """返回 (源文件, 打进 zip 的相对路径)。只收 768 集合与 databases 元信息。"""
    picked: list[tuple[Path, str]] = []
    for path in sorted(db_path.rglob("*")):
        if not path.is_file() or path.name in SKIP_NAMES:
            continue
        relative = path.relative_to(db_path)
        if relative.parts[0] not in KEEP_TOP:
            continue
        if relative.parts[0] == "collections":
            if len(relative.parts) < 2 or DIM_TAG not in relative.parts[1]:
                continue
        picked.append((path, relative.as_posix()))
    return picked


def build(db_path: Path, target: Path) -> int:
    files = collect(db_path)
    if not files:
        print(f"{db_path} 里没有 *{DIM_TAG} 集合，先跑一次 ingest 或解压快照")
        return 1
    collections = sorted({rel.split("/")[1] for _, rel in files if rel.startswith("collections/")})
    print(f"待打包：{len(files)} 个文件 / {len(collections)} 个集合")
    for name in collections:
        print(f"  {name}")

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".building")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for source, relative in files:
            archive.write(source, relative)
        meta = {"docs": sl.docs_fingerprint(), "collections": collections}
        archive.writestr(sl.SNAPSHOT_META, json.dumps(meta, ensure_ascii=False))
    tmp.replace(target)

    size_mb = target.stat().st_size / 1048576
    print(f"\n已写入 {target}（{size_mb:.2f}MB）")
    print(f"课件指纹 {sl.docs_fingerprint()}（启动器靠它判断课件是否换过）")
    print("提交这个 zip，组员 pull 后启动器会按体积变化自动换库。")
    return 0


def check(target: Path) -> int:
    """只校验现有快照：维度是否纯净、有没有锁文件、课件指纹是否还对得上。"""
    if not target.is_file():
        print(f"快照不存在：{target}")
        return 1
    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()
        try:
            meta = json.loads(archive.read(sl.SNAPSHOT_META).decode("utf-8"))
        except KeyError:
            meta = None

    foreign = sorted({n.split("/")[1] for n in names
                      if n.startswith("collections/") and DIM_TAG not in n.split("/")[1]})
    locks = [n for n in names if n.rsplit("/", 1)[-1] in SKIP_NAMES]
    collections = sorted({n.split("/")[1] for n in names if n.startswith("collections/")})

    print(f"{target.name}: {len(names)} 条目 / {len(collections)} 集合 / "
          f"{target.stat().st_size / 1048576:.2f}MB")
    problems = 0
    if foreign:
        print(f"  [问题] 混进了非 {DIM_TAG} 集合：{', '.join(foreign)}")
        problems += 1
    if locks:
        print(f"  [问题] 含锁文件 {len(locks)} 个（别人解压后可能起不来）")
        problems += 1
    if meta is None:
        print("  [问题] 没有 snapshot-meta.json，启动器判不出课件是否换过")
        problems += 1
    elif meta.get("docs") != sl.docs_fingerprint():
        print(f"  [注意] 快照记的课件指纹 {meta.get('docs')} ≠ 当前 {sl.docs_fingerprint()}")
        print("         说明课件改过而快照没重打包——要么重建，要么确认只是注释改动")
        problems += 1
    if not problems:
        print("  校验通过：维度纯净、无锁文件、课件指纹一致")
    return 0 if problems == 0 else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="打包 / 校验随仓库分发的向量库快照")
    parser.add_argument("--db", default=str(sl.REPO_ROOT / "milvus.db"), help="向量库目录")
    parser.add_argument("--out", default=str(sl.SNAPSHOT), help="输出的 zip 路径")
    parser.add_argument("--check", action="store_true", help="只校验现有快照，不重新打包")
    args = parser.parse_args(argv)

    target = Path(args.out)
    if args.check:
        return check(target)
    return build(Path(args.db), target)


if __name__ == "__main__":
    raise SystemExit(main())
