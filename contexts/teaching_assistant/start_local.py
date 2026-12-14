"""一条命令把助教跑起来：补齐环境 -> 起服务 -> 等预热 -> 缩走服务窗口 -> 开浏览器。

**解决什么问题**
    "别人 clone 完能不能直接跑"取决于四件东西：配置、模型、向量库、业务库。
    以前这四件都要人手工准备，任何一件不到位，表现都是"服务起来了但第一问崩"
    或者"第一问干等两分钟"，且报错指向不到真正原因。现在全部由本脚本补齐。

**为什么模型不下 2.1GB**
    bge-m3 是 1024 维、2.1GB，下载 100 秒、常驻 1.9GB。
    bge-base-zh-v1.5 是 768 维、391MB，下载 25 秒、常驻 0.75GB。
    同一份 1012 块课件、同一套 33 题实测：top1 命中 31 vs 32，差 1 题；
    且那 1 题（A16 召回率/精确率）m3 自己也答错，属语料重叠，不是模型能力差。
    撞词题 B1 是 768 的明确退步（ops 反超 0.023），这条记在 TEST-QUESTIONS.md 里。

**为什么必须用 ModelScope 下模型**
    本机实测同一条网：hf-mirror 0.15~0.27MB/s（391MB 卡死 9 分钟只到 67MB），
    ModelScope 17~21MB/s（391MB 用 25 秒）。这不是模型问题，是下载源问题。

**代价**
    首次要联网下 391MB 模型；之后每问 1.7~3.5 秒（服务窗口关掉之前模型常驻）。
    向量库快照只有 768 维那一份，课件改了要重新生成（脚本比对**课件内容指纹**并提示，
    不比 mtime——clone 后 mtime 全变，比时间戳会在每台新机器上误报一次）。

用法：
    python contexts/teaching_assistant/start_local.py
    python ... --port 8001 --sid stu_2 --no-browser
    python ... --keep-console        # 预热完不缩窗口，方便盯日志
    python ... --refresh-vectors     # 课件改过，重建向量库（慢，约 4 分钟）
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
import zipfile
from dataclasses import dataclass
from pathlib import Path


def _make_console_safe() -> None:
    """控制台编码兜底：英文 Windows（cp1252）打中文会 UnicodeEncodeError 直接崩。

    崩在这里最坑：traceback 全是编码栈，用户看不出是"启动器打了一句中文"。
    只在当前编码装不下中文时才换 utf-8；中文 Windows（cp936）保持原编码，
    否则好好的中文会变成乱码。
    """
    for stream in (sys.stdout, sys.stderr):
        encoding = getattr(stream, "encoding", None) or ""
        try:
            "中文".encode(encoding or "ascii")
        except (UnicodeEncodeError, LookupError):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")


_make_console_safe()

REPO_ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent

MODEL_NAME = "BAAI/bge-base-zh-v1.5"
MODEL_REPO = "https://modelscope.cn/models/BAAI/bge-base-zh-v1.5/resolve/master"
# 少一个文件都可能加载不出正确向量：缺 1_Pooling 会静默退化成 mean pooling，不报错但召回变差
MODEL_FILES = (
    "config.json",
    "config_sentence_transformers.json",
    "modules.json",
    "sentence_bert_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
    "pytorch_model.bin",
    "1_Pooling/config.json",
)
WEIGHT_FILE = "pytorch_model.bin"
WEIGHT_MIN_BYTES = 300 * 1024 * 1024  # 391MB 的权重，小于这个数说明没下完

SNAPSHOT = HERE / "snapshot" / "teaching_vectors_d768.zip"
SNAPSHOT_MARK = ".snapshot_d768.ok"
SNAPSHOT_META = "snapshot-meta.json"  # zip 内的一份清单，记着"这份库是按哪份课件建的"

# 首次补齐的空间预算。实测落盘：venv 1340MB（含依赖，其中 torch 518MB、
# scipy 116MB、transformers 97MB）+ 模型 391MB ≈ 1.7GB；另外 pip 还要先下载
# 约 400MB 的 wheel 到缓存。留了余量，因为 pip 解包时峰值会比最终占用来得高。
NEED_DEPS_MB = 1900
NEED_MODEL_MB = 500
DEFAULT_ENV = HERE / "config" / "default.env"
PIP_MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"
# 起服务真正 import 到的包，缺任何一个都是启动后崩，所以列全，不只列显眼的
REQUIRED_MODULES = (
    "fastapi",
    "uvicorn",
    "pydantic_settings",
    "sqlalchemy",
    "alembic",
    "sentence_transformers",
    "pymilvus",
    "torch",
    "openai",
)
PY_MIN = (3, 10)
PY_MAX = (3, 13)


def _get_json(url: str, timeout: float = 5.0) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 - 固定本机地址
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, json.JSONDecodeError):
        return None


# ---------------------------------------------------------------- 补齐四件东西


def install_root() -> Path:
    """模型放项目外：391MB 进 git 会超 GitHub 单文件限制，也会把工作区搞脏。

    `AI_ASSISTANT_HOME` 同时决定这里和 `.cmd` 里 venv 的位置——C 盘紧张时
    只改一个变量就能把 1.7GB 整体搬走，不用改代码也不用改两个地方。
    """
    override = os.environ.get("AI_ASSISTANT_HOME")
    if override:
        return Path(override).expanduser().resolve()
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "ai-assistant" if local else Path.home() / ".ai-assistant"


def model_dir(model: str = MODEL_NAME) -> Path:
    return install_root() / "models" / model.rsplit("/", 1)[-1]


def model_is_cached(folder: Path | None = None) -> bool:
    """权重完整才算缓存，决定要不要下、能不能开离线。

    只看目录存在是不够的：下载中断会留下一个半截的 .bin，加载时报的错
    完全看不出是下载问题（"size mismatch"），所以按体积卡一道。
    """
    folder = folder or model_dir()
    weight = folder / WEIGHT_FILE
    if not weight.is_file() or weight.stat().st_size < WEIGHT_MIN_BYTES:
        return False
    return (folder / "modules.json").is_file() and (folder / "1_Pooling" / "config.json").is_file()


def _download(url: str, dest: Path, label: str, retries: int = 3) -> None:
    """单文件下载：断点续传 + 重试。

    为什么必须续传：391MB 在 2MB/s 的网下要 3 分钟，中途任何一次抖动都会让整份
    权重从头再下。对方的网速不由我们决定，这条不能省。
    （ModelScope 认 Range，实测 206 正常；不认的服务端会退回从头写。）
    """
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, retries + 1):
        have = tmp.stat().st_size if tmp.is_file() else 0
        total = 0
        done = have
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
            with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - 固定源地址
                if have and getattr(resp, "status", 200) != 206:  # 服务端不认续传，只能从头写
                    have, done = 0, 0
                total = have + int(resp.headers.get("Content-Length") or 0)
                last = -5.0
                with tmp.open("ab" if have else "wb") as fh:
                    while True:
                        chunk = resp.read(1 << 20)
                        if not chunk:
                            break
                        fh.write(chunk)
                        done += len(chunk)
                        if total and done / total * 100 - last >= 5:
                            last = done / total * 100
                            print(f"\r  下载 {label} {done // 1048576}/{total // 1048576}MB "
                                  f"({done / total * 100:.0f}%)", end="", flush=True)
        except (urllib.error.URLError, OSError) as exc:
            # 416 = 请求的起点已到文件尾，只可能是 .part 上次刚好下完却没来得及改名。
            # 那是下完了，不是失败，直接收下。
            if isinstance(exc, urllib.error.HTTPError) and exc.code == 416 and tmp.is_file() and tmp.stat().st_size > 0:
                tmp.replace(dest)
                return
            if attempt >= retries:
                raise
            print(f"\r  {label} 第 {attempt} 次中断（{exc}），3 秒后接着下…" + " " * 10)
            time.sleep(3)
            continue
        if total and done < total:
            if attempt >= retries:
                raise urllib.error.URLError(f"{label} 只下到 {done}/{total} 字节")
            print(f"\r  {label} 未下完（{done}/{total}），接着下…" + " " * 10)
            continue
        tmp.replace(dest)
        return


def ensure_model(force: bool = False, folder: Path | None = None) -> str:
    folder = folder or model_dir()
    if model_is_cached(folder) and not force:
        return "cached"
    print(f"首次使用要下载 {MODEL_NAME}（391MB，约 25 秒），只下一次")
    folder.mkdir(parents=True, exist_ok=True)
    began = time.time()
    try:
        for name in MODEL_FILES:
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_file() and target.stat().st_size > 0:
                continue
            _download(f"{MODEL_REPO}/{name}", target, name)
    except (urllib.error.URLError, OSError) as exc:
        print(f"\n下载失败：{exc}")
        print("检查网络后重跑，已下好的文件不会重下；离线机器可把 "
              f"{folder} 整个拷过去，再用 --model-dir 指过去。")
        return "failed"
    print(f"\r模型就绪，用时 {time.time() - began:.0f} 秒" + " " * 24)
    return "downloaded"


def ensure_env(force: bool = False) -> str:
    """没有 .env 就从随仓库分发的默认配置复制一份。已存在的一律不动。"""
    target = REPO_ROOT / ".env"
    if target.is_file() and not force:
        return "exists"
    if not DEFAULT_ENV.is_file():
        print(f"缺少默认配置：{DEFAULT_ENV}")
        return "missing"
    shutil.copyfile(DEFAULT_ENV, target)
    print("已生成 .env（来自 config/default.env）；请填上 DEEPSEEK_API_KEY，.env 不要提交")
    return "created"


def read_env_file(path: Path) -> dict[str, str]:
    """够用的 .env 解析：只认 KEY=VALUE，忽略注释和空行，去掉包裹引号。

    不用 python-dotenv：这个函数要在依赖装好之前就能跑（裸解释器也要能读配置）。
    """
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        key, _, raw = text.partition("=")
        values[key.strip()] = raw.strip().strip('"').strip("'")
    return values


def env_blockers(env_path: Path) -> list[str]:
    """能让服务"起来了但一问就废"的硬缺口，缺了就拒绝启动。

    为什么这里选择拒启而不是警告：缺 key 时页面能打开，用户会以为一切正常，
    直到问出第一句才撞到 401——那时他已经在演示或截屏了。宁可现在停住，
    也不要把故障推到问答那一刻。
    """
    values = read_env_file(env_path)
    if not values:
        return [f"{env_path.name} 读不出内容（文件为空或格式不对）"]
    if not values.get("DEEPSEEK_API_KEY"):
        return ["DEEPSEEK_API_KEY 是空的：填上 key 再启动"]
    return []


def env_warnings(env_path: Path, forced_model: Path) -> list[str]:
    """不阻断、但要说出来的配置差异。

    为什么必须提醒：.env 存在时 ensure_env 一律不覆盖（那是用户的文件），于是
    "旧 .env 写着 bge-m3" 会静默通过，实际却用 768——排查时极误导。
    """
    values = read_env_file(env_path)
    notes: list[str] = []
    declared = values.get("EMBEDDING_MODEL", "")
    if declared and declared != str(forced_model) and declared != MODEL_NAME:
        notes.append(f".env 写的是 {declared}，实际用 {forced_model}"
                     "（强制对齐向量库快照的维度，改 .env 不生效）")
    return notes


def _has_d768(db: Path) -> bool:
    return (db / "collections" / "teaching_assistant_chunks_d768").is_dir()


def docs_fingerprint() -> str:
    """课件内容指纹（相对路径 + 字节），只认内容，不看 mtime。

    为什么不用 mtime：`git clone` 会把每个文件的 mtime 改成 checkout 那一刻，
    于是"课件比快照新"的判断在新机器上必然误报一次，用户以为得重建 4 分钟。
    内容 hash 在 clone 前后完全一致，只对真改过的课件报警。
    """
    docs = REPO_ROOT / "data" / "docs"
    if not docs.is_dir():
        return ""
    digest = hashlib.sha256()
    for path in sorted(docs.rglob("*.md")):
        try:
            digest.update(path.relative_to(docs).as_posix().encode("utf-8"))
            digest.update(b"\0")
            digest.update(path.read_bytes())
        except OSError:  # 单个文件读不到不该让整次启动失败
            continue
    return digest.hexdigest()[:16]


def read_snapshot_mark(db_path: Path) -> dict[str, str]:
    """标记文件读成 dict。旧版本只写了一个文件名，兼容成 {'snapshot': 名字}。"""
    try:
        raw = (db_path / SNAPSHOT_MARK).read_text(encoding="utf-8").strip()
    except OSError:
        return {}
    if not raw:
        return {}
    if raw.startswith("{"):
        try:
            loaded = json.loads(raw)
        except ValueError:
            return {}
        return loaded if isinstance(loaded, dict) else {}
    return {"snapshot": raw}


def write_snapshot_mark(db_path: Path, source: str) -> None:
    """记下"哪个快照、多大"已解压完整。比体积是为了 pull 到新快照时能自动换库。"""
    db_path.mkdir(parents=True, exist_ok=True)
    payload = {"snapshot": source, "size": _snapshot_size()}
    (db_path / SNAPSHOT_MARK).write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )


def snapshot_docs_hash() -> str:
    """快照打包时记下的课件指纹——这才是权威基准。

    为什么要写进 zip 而不是"解压那一刻现算"：如果拿到的是"旧快照 + 已经被别人
    改过的课件"，现算会把改过的课件当成基准，之后永远检测不出不一致。
    基准必须跟着快照走。读不到（旧包、zip 被删）就返回空串，表示无法判断。
    """
    try:
        with zipfile.ZipFile(SNAPSHOT) as zf:
            raw = zf.read(SNAPSHOT_META)
    except (KeyError, OSError, zipfile.BadZipFile):
        return ""
    try:
        return str(json.loads(raw.decode("utf-8")).get("docs") or "")
    except (ValueError, AttributeError):
        return ""


def snapshot_ready(db_path: Path) -> bool:
    """标记文件 + 集合目录都在，且这份库对应的是**当前这个**快照。

    只查目录会在"解压到一半断电"时留下一个空壳，之后每次启动都判定"已就绪"，
    服务却起不来，且永远不自愈。
    还要比快照体积：组员 pull 到新快照（重建过向量库）后，标记仍在，不比这一项
    就永远用旧库，只会在检索结果对不上时才被察觉。
    """
    mark = read_snapshot_mark(db_path)
    if not mark or not _has_d768(db_path):
        return False
    if mark.get("snapshot") == "rebuilt":
        return True  # 用户自己 --refresh-vectors 建的库，不能被仓库里的快照覆盖
    recorded = mark.get("size")
    if recorded is None:
        return True  # 旧标记没有体积，不自作主张重解压
    current = _snapshot_size()
    return current == 0 or int(recorded) == current


def _snapshot_size() -> int:
    try:
        return SNAPSHOT.stat().st_size
    except OSError:
        return 0


def ensure_vectors(db_path: Path) -> str:
    """向量库快照：没有就解压，有就留着。

    为什么打包成 zip 而不是直接给 milvus.db：.gitignore 里有 `*.db`，
    数据库文件进不了仓库；zip 可以，7.5MB 也不算大。
    """
    if not snapshot_ready(db_path):
        if not SNAPSHOT.is_file():
            print(f"缺少向量库快照：{SNAPSHOT}")
            return "missing"
        db_path.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(SNAPSHOT) as zf:
                zf.extractall(db_path)
        except (zipfile.BadZipFile, OSError) as exc:
            print(f"解压向量库失败：{exc}")
            print(f"服务若正在跑，先关掉那个窗口（Milvus Lite 独占这个文件）再重试；"
                  f"仍然不行就删掉 {db_path} 重来。")
            return "failed"
        write_snapshot_mark(db_path, SNAPSHOT.name)
        print(f"向量库已就绪（{SNAPSHOT.name}，1012 块）")
        return "restored"
    recorded = snapshot_docs_hash()
    current = docs_fingerprint()
    if recorded and current and recorded != current:
        print("课件内容和向量库快照对不上（快照是按更早的课件建的）；"
              "要重建就加 --refresh-vectors（约 4 分钟）")
    return "exists"


def rebuild_vectors(db_path: Path, folder: Path | None = None) -> str:
    """真重建：重新切块 + 重新编码。

    以前 `--refresh-vectors` 只是把同一份旧快照再解压一遍——听起来像重建，
    实际什么也没算，课件改过之后仍然检索旧内容。这里改成真跑 ingest。
    """
    print("重建向量库：1012 块重新切 + 重新编码，CPU 上约 4 分钟…")
    proc = subprocess.run(
        [sys.executable, "-m", "contexts.teaching_assistant.infrastructure.ingest"],
        cwd=str(REPO_ROOT), env=child_env(folder=folder), check=False,
    )
    if proc.returncode != 0:
        print("重建失败，看上面的报错。旧向量库没被删，服务仍可以用旧库起。")
        return "failed"
    db_path.mkdir(parents=True, exist_ok=True)
    write_snapshot_mark(db_path, "rebuilt")
    print("重建完成。要让别人也用上新库，得重打包快照并提交：")
    print("  见 README『向量库随仓库分发』一节的打包命令")
    return "rebuilt"


def resolve_database_path(env_path: Path) -> Path | None:
    """业务库实际落在哪个文件：DATABASE_URL 可能是 sqlite 相对/绝对路径，或别的后端。

    和 MILVUS_URI 同一个道理：写死 repo/ai_assistant.db 时，用户在 .env 里换了位置，
    alembic 会把表建到 .env 指定的地方，启动器却去查 repo 那个文件，于是每次都白跑一遍迁移。
    """
    raw = (os.environ.get("DATABASE_URL")
           or read_env_file(env_path).get("DATABASE_URL")
           or "")
    if not raw.startswith("sqlite"):
        return None  # MySQL 等：判断不了"库在不在"，交给 alembic 自己（幂等）
    tail = raw.split("///", 1)[-1] if "///" in raw else raw.split("//", 1)[-1]
    tail = tail.split("?", 1)[0]
    if not tail or tail == ":memory:":
        return None
    path = Path(tail)
    return path if path.is_absolute() else (REPO_ROOT / path).resolve()


def ensure_business_db(env_path: Path) -> str:
    """业务库（会话/练习记录）用 alembic 建，属于常规迁移，不手工写 DDL。"""
    target = resolve_database_path(env_path)
    if target is not None and target.is_file():
        return "exists"
    print("初始化业务数据库（alembic upgrade head）…")
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(REPO_ROOT), capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        print("迁移失败：\n" + (proc.stderr or proc.stdout)[-800:])
        return "failed"
    return "created"


def missing_modules() -> list[str]:
    return [name for name in REQUIRED_MODULES if importlib.util.find_spec(name) is None]


# ---------------------------------------------------------------- 起服务与等待


def child_env(base: dict | None = None, folder: Path | None = None) -> dict:
    """服务进程的环境：模型指到本地目录、已缓存就关联网检查（实测省约 3 秒）。"""
    folder = folder or model_dir()
    env = dict(base or os.environ)
    env["EMBEDDING_MODEL"] = str(folder)  # 不 setdefault：要压过 .env，否则维度和快照对不上
    local_db = resolve_milvus_uri(REPO_ROOT / ".env")
    if local_db is not None:  # None = 远程 Milvus，交给 .env 自己
        env.setdefault("MILVUS_URI", str(local_db))
    if model_is_cached(folder):
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
    return env


def resolve_milvus_uri(env_path: Path) -> Path | None:
    """向量库到底在哪：环境变量 > .env > 默认 ./milvus.db，相对路径按仓库根解析。

    快照要解压到"服务真正会打开的那个目录"。以前写死 repo/milvus.db，用户在
    .env 里换了路径，快照就会解到别处，服务照样找不到集合。
    """
    raw = (os.environ.get("MILVUS_URI")
           or read_env_file(env_path).get("MILVUS_URI")
           or "./milvus.db")
    if raw.startswith(("http://", "https://", "tcp://")):
        return None  # 远程 Milvus，不该往本地解压快照
    path = Path(raw)
    return path if path.is_absolute() else (REPO_ROOT / path).resolve()


def service_alive(base_url: str) -> bool:
    return (_get_json(f"{base_url}/api/v1/health", timeout=3) or {}).get("code") == 0


def port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """端口上有没有人在听。健康检查不通但端口被占，说明占的是别的程序。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def free_space_mb(path: Path) -> float | None:
    """离这个路径最近的、已存在的目录还剩多少空间。

    首次运行时 install_root 还不存在，所以要往上找父目录——不然只会得到
    FileNotFoundError，反而看不出是磁盘问题。
    """
    target = path
    while not target.exists() and target != target.parent:
        target = target.parent
    try:
        return shutil.disk_usage(target).free / 1048576
    except OSError:
        return None


def space_problem(need_mb: float) -> str | None:
    """磁盘不够时提前拦住。

    不拦的后果：venv 建到一半失败、pip 装到一半失败、391MB 模型下到一半失败，
    三种报错都长得像"网络问题"或"权限问题"，没人会先想到磁盘。
    """
    root = install_root()
    free = free_space_mb(root)
    if free is None or free >= need_mb:
        return None
    return (f"{root} 所在磁盘只剩 {free:.0f}MB，这次要装约 {need_mb:.0f}MB"
            "（装完落盘约 1.7GB：虚拟环境含依赖 1.3GB + 模型 0.4GB；"
            "pip 解包时峰值比最终占用高，所以按 2.4GB 卡）。\n"
            "  换一块空间够的盘：set AI_ASSISTANT_HOME=D:\\ai-assistant 再重启")


def version_problem() -> str | None:
    """解释器版本闸门。太新比太旧更常见：PATH 上默认的往往是刚装的最新版。"""
    current = sys.version_info[:2]
    if current < PY_MIN:
        return f"需要 Python 3.10 及以上，当前 {sys.version.split()[0]}"
    if current > PY_MAX:
        return (f"当前 Python {sys.version.split()[0]} 太新，torch 还没有对应轮子。"
                f"装 3.12（推荐）或 3.13，然后用它重跑")
    return None


def _torch_version_file() -> Path | None:
    """定位 torch/version.py，不 import torch。

    import torch 要 2.0 秒（实测），而这里只想知道一个字符串字段。
    启动器本来就慢，这 2 秒纯属白等——find_spec 只查路径，不执行包。
    """
    try:
        spec = importlib.util.find_spec("torch")
    except (ImportError, ValueError):
        return None
    if spec is None or not spec.origin:
        return None
    return Path(spec.origin).parent / "version.py"


def torch_is_cuda() -> bool:
    """装成 CUDA 版的 torch 是 2.5GB 而不是 121MB，这直接决定对方首次下载多久。

    CPU 版在 version.py 里写 `cuda = None`，CUDA 版写 `cuda = '12.1'`。
    """
    version_file = _torch_version_file()
    if version_file is None:
        return False
    try:
        text = version_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    for line in text.splitlines():
        if line.strip().startswith("cuda"):
            value = line.partition("=")[2].strip().strip("'\"")
            return value not in ("", "None")
    return False


def torch_disk_mb() -> float | None:
    """torch 包实际占多少磁盘。拿不到就返回 None，提示里退回"约 2.5GB"。"""
    version_file = _torch_version_file()
    if version_file is None:
        return None
    total = 0
    try:
        for path in version_file.parent.rglob("*"):
            if path.is_file():
                total += path.stat().st_size
    except OSError:
        return None
    return round(total / 1048576, 1)


def torch_cuda_note() -> str | None:
    """CUDA 版 torch 在 CPU 机器上能正常跑，只是白占磁盘。

    为什么不阻断：正确性没问题，硬拦会把"其实能用"的人挡在门外，还要求他先修环境再启动。
    该防的是"悄悄多下 2.3GB"，所以这里报出**实际体积**和一条能直接复制的替换命令。
    """
    if not torch_is_cuda():
        return None
    size = torch_disk_mb()
    head = f"torch 是 CUDA 版（占 {size:.0f}MB）" if size else "torch 是 CUDA 版（约 2.5GB）"
    return (f"{head}，CPU 机器用不到这部分。功能不受影响，不拦你启动；\n"
            "  想换回 CPU 版（约 121MB）：\n"
            "    pip uninstall -y torch\n"
            "    pip install torch --index-url https://download.pytorch.org/whl/cpu")


def launch_service(python: str, port: int, folder: Path | None = None) -> subprocess.Popen | None:
    """新开一个控制台窗口跑 uvicorn，让用户能看到预热日志。"""
    cmd = [
        python, "-m", "uvicorn", "api.main:app",
        "--host", "127.0.0.1", "--port", str(port),
    ]
    kwargs: dict = {"cwd": str(REPO_ROOT), "env": child_env(folder=folder)}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x10)
    try:
        return subprocess.Popen(cmd, **kwargs)
    except OSError as exc:
        print(f"起服务失败：{exc}")
        return None


@dataclass(frozen=True)
class WarmUpResult:
    """预热轮询的最终结果。

    为什么不只返回状态字符串：`failed` 也需要知道**为什么**失败，才能把
    "Open local milvus failed" 翻成"向量库被另一个实例占着"。状态之外的
    两个时间也分开记——`elapsed` 是服务进程自己算的预热耗时（复用别人起的
    实例时那是它**上次**的数），`polled` 是本次真等了几秒。
    """

    status: str  # done / failed / timeout
    elapsed: float | None = None
    error: str | None = None
    polled: float = 0.0


# 向量库被占用的报错标志。milvus-lite 是单进程独占的文件数据库，第二个实例
# 拿到的是文件锁失败，pymilvus 原样抛出 `ConnectionConfigException:
# (code=1, message=Open local milvus failed...)`，普通用户读不出这层意思。
_VECTOR_LOCK_HINTS = (
    "open local milvus",
    "connectionconfigexception",
    "failed to open database",
)


def warmup_advice(error: str) -> str:
    """把预热错误翻成"现在该做什么"；翻不出来就返回空串，不猜。

    只翻译有确证的一类（向量库抢锁，12-14 实测：8021 在跑时起 8022，预热
    6.8 秒后 failed、第一问 500）。其余错误照原样打印，编造建议比不给更糟。
    """
    low = (error or "").lower()
    if not any(hint in low for hint in _VECTOR_LOCK_HINTS):
        return ""
    return (
        "  原因：向量库被另一个进程占着。milvus.db 是单进程独占的文件数据库，"
        "两个实例不能共用一份。\n"
        "  影响：不是变慢——第一问会直接报错。\n"
        "  只想用一个：关掉任务栏里旧的 python 服务窗口，再启动一次。\n"
        "  要同时跑两个：启动前把 MILVUS_URI 指到另一份库（例如 ./milvus_8022.db），"
        "会重新解压一次快照，约 100 秒。"
    )


def wait_ready(base_url: str, timeout: float) -> WarmUpResult:
    """轮询 /warmup，直到 done / failed / 超时。

    `/warmup` 在空闲时会顺手触发预热，所以这个函数同时也是"开始预热"的开关。

    **不在这里打印"已就绪"**：同一个 `done` 有两种含义（刚加载完 20 秒 /
    复用一个早就预热好的实例，等了 0.6 秒），只有调用方知道是哪种。
    之前在这里统一打"模型已就绪，用时约 24.3 秒"，复用时会让人以为又等了一遍。
    """
    began = time.time()
    last_print = -1.0
    while time.time() - began < timeout:
        data = _get_json(f"{base_url}/api/v1/teaching/warmup")
        if data and data.get("code") == 0:
            state = data.get("data") or {}
            status = str(state.get("status") or "")
            if status in ("done", "failed"):
                elapsed = state.get("elapsedSeconds")
                return WarmUpResult(
                    status=status,
                    elapsed=float(elapsed) if elapsed is not None else None,
                    error=state.get("error"),
                    polled=round(time.time() - began, 1),
                )
            secs = int(time.time() - began)
            if secs != last_print and secs % 2 == 0:
                last_print = secs
                print(f"\r正在加载课件模型… {secs} 秒", end="", flush=True)
        time.sleep(1)
    return WarmUpResult(status="timeout", polled=round(time.time() - began, 1))


def report_warmup(result: WarmUpResult, *, reused: bool) -> None:
    """把预热结果说成人话。四种情况分开，一种都不许混。

    为什么值得单拆一个函数：之前 `done` 和 `failed` 都打印"模型已就绪"，
    12-14 实测里后者接着第一问就 500，用户拿着"已就绪"去问，以为是自己的问题。
    文案的对错在这里和在业务代码里一样重要——它决定了用户下一步做什么。
    """
    clear = " " * 24  # 抹掉进度行：`\r` 只回到行首，不清尾
    if result.status == "done":
        if reused:
            print(f"\r服务已就绪：复用端口上已在跑的实例，本次等了 {result.polled:.0f} 秒"
                  f"（没有重新加载模型）{clear}")
        else:
            took = f"{result.elapsed:.0f} 秒" if result.elapsed is not None else "不到 1 秒"
            print(f"\r模型已就绪，用时约 {took}{clear}")
    elif result.status == "failed":
        print(f"\r预热失败：{result.error or '服务没有给出原因'}{clear}")
        advice = warmup_advice(result.error or "")
        if advice:
            print(advice)
        else:
            print("  页面能打开，第一问会重新加载一次（会较慢）；再失败时页面里会有具体报错。")
    else:
        print(f"\r预热等待超时（{result.polled:.0f} 秒），页面仍可打开，第一问会自己加载{clear}")


def minimize_console(pid: int) -> bool:
    """把子进程的控制台窗口最小化。找不到窗口就返回 False，绝不抛异常。

    为什么按 pid 而不是按标题：标题是解释器路径（`D:\\conda\\envs\\assistant\\python.exe`），
    同时开两个服务就撞名了。实测该窗口的 owner pid 就是子进程 pid，能精准命中。

    为什么要等预热完才最小化：加载那十几秒的进度在窗口里滚，用户想看；加载完就
    没用了，让它自己缩到任务栏，省手动点一次。
    """
    if os.name != "nt":
        return False
    try:
        import ctypes
        import ctypes.wintypes as wt
    except ImportError:
        return False

    user32 = ctypes.windll.user32
    targets: list[int] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def collect(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            targets.append(hwnd)
        return True

    user32.EnumWindows(collect, 0)
    for hwnd in targets:
        user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
    return bool(targets)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="补齐环境、起服务、等预热、开页面")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--sid", default="stu_1")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--keep-console",
        action="store_true",
        help="预热完不最小化服务窗口（默认会自动缩到任务栏，要看日志时加这个）",
    )
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--refresh-vectors", action="store_true", help="课件改过，重建向量库")
    parser.add_argument("--model-dir", default=None, help="离线机器：指向已拷好的模型目录")
    parser.add_argument("--force-model", action="store_true", help="模型不完整时强制重下")
    args = parser.parse_args(argv)

    problem = version_problem()
    if problem:
        print(problem)
        return 1

    lacking = missing_modules()
    need_mb = 0.0
    if lacking:
        need_mb += NEED_DEPS_MB
    if not args.model_dir and not model_is_cached():
        need_mb += NEED_MODEL_MB
    if need_mb:
        blocked = space_problem(need_mb)
        if blocked:
            print(blocked)
            return 1

    if lacking:
        print("缺少依赖：" + ", ".join(lacking))
        print("首次安装约 400MB，2~4 分钟，只进当前解释器，不动系统别的环境")
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", "requirements.txt", "-i", PIP_MIRROR],
            cwd=str(REPO_ROOT), check=False,
        )
        if proc.returncode != 0:
            print("依赖安装失败，看上面的报错；也可以手动重试：")
            print(f"  {sys.executable} -m pip install -r requirements.txt -i {PIP_MIRROR}")
            return 1
        still = missing_modules()
        if still:
            print("装完仍缺：" + ", ".join(still))
            return 1
        print("依赖就绪")

    note = torch_cuda_note()
    if note:
        print(note)

    folder: Path | None = None
    if args.model_dir:
        folder = Path(args.model_dir).expanduser().resolve()
        if not model_is_cached(folder):
            print(f"--model-dir 指向的目录不完整：{folder}")
            print("里面要有 pytorch_model.bin（>300MB）、modules.json、1_Pooling/config.json")
            return 1
        print(f"模型用 {folder}，本次不下载")

    base = f"http://127.0.0.1:{args.port}"
    proc: subprocess.Popen | None = None

    if service_alive(base):
        print(f"端口 {args.port} 上已有服务在跑，直接用它（模型大概率已就绪）")
    else:
        if port_in_use(args.port):
            print(f"端口 {args.port} 上有人在听，但 /health 不通——两种可能，处理方式不同：")
            print(f"  - 别的程序占着：加 --port {args.port + 1} 再跑")
            print("  - 本项目的旧服务卡住了：关掉任务栏里那个 python 窗口，再双击启动")
            return 1
        ensure_env()
        blockers = env_blockers(REPO_ROOT / ".env")
        if blockers:
            print("配置不完整，先别起服务：")
            for item in blockers:
                print(f"  - {item}")
            print(f"改 {REPO_ROOT / '.env'} 后重跑。")
            return 1
        for note in env_warnings(REPO_ROOT / ".env", folder or model_dir()):
            print(f"配置提醒：{note}")
        if ensure_model(force=args.force_model, folder=folder) == "failed":
            return 1
        db_path = resolve_milvus_uri(REPO_ROOT / ".env")
        if db_path is None:
            print("MILVUS_URI 指向远程服务，跳过本地向量库快照")
        elif args.refresh_vectors:
            if rebuild_vectors(db_path, folder) == "failed":
                return 1
        elif ensure_vectors(db_path) in ("missing", "failed"):
            return 1
        if ensure_business_db(REPO_ROOT / ".env") == "failed":
            return 1
        print(f"正在启动服务（端口 {args.port}）…")
        proc = launch_service(args.python, args.port, folder=folder)
        if proc is None:
            return 1
        deadline = time.time() + 120
        while time.time() < deadline and not service_alive(base):
            time.sleep(1)
        if not service_alive(base):
            print("服务 120 秒内没起来，看那个新开的服务窗口里的报错")
            return 1

    reuse = proc is None  # 能走到这里 proc 还是 None，说明端口上本来就有服务在跑
    result = wait_ready(base, args.timeout)
    report_warmup(result, reused=reuse)

    # 只在新起服务、且预热成功时最小化：失败要留着窗口看报错，
    # 复用别人的服务则不能去动人家窗口。
    if proc is not None and result.status == "done" and not args.keep_console:
        if minimize_console(proc.pid):
            print("服务窗口已最小化，要回看日志点任务栏的那个窗口；")
            print("要停服务就关掉它。")

    url = f"{base}/api/v1/teaching/ui?sid={args.sid}"
    if args.no_browser:
        print(f"页面地址：{url}")
    else:
        print(f"打开页面：{url}")
        webbrowser.open(url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
