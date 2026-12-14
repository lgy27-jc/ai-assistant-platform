"""启动脚本的易错决定：离线开关时机、就绪轮询终止、补齐环境时不覆盖别人的文件。

脚本最容易悄悄坏掉的地方不会报错，只会"多等一分钟""该离线时联网"
或者"把用户改过的配置覆盖掉"，所以只锁这几件。
"""

import json
import socket
import zipfile

from contexts.teaching_assistant import start_local


def test_offline_flags_only_when_weights_are_cached(monkeypatch):
    """模型没缓存时绝不能开离线——那会直接加载失败，用户第一次就崩。"""
    monkeypatch.setattr(start_local, "model_is_cached", lambda folder=None: True)
    assert start_local.child_env({"A": "1"})["HF_HUB_OFFLINE"] == "1"

    monkeypatch.setattr(start_local, "model_is_cached", lambda folder=None: False)
    env = start_local.child_env({"A": "1"})
    assert "HF_HUB_OFFLINE" not in env
    assert env["A"] == "1"  # 原有环境变量不能丢


def test_wait_ready_stops_when_warmup_finishes(monkeypatch):
    """预热完成后必须立刻返回，否则页面白等到超时。"""
    calls = iter(
        [
            {"code": 0, "data": {"status": "running", "elapsedSeconds": 1.0}},
            {"code": 0, "data": {"status": "done", "elapsedSeconds": 17.2}},
        ]
    )
    monkeypatch.setattr(start_local, "_get_json", lambda url, timeout=5.0: next(calls))

    assert start_local.wait_ready("http://x", timeout=30).status == "done"


def test_minimize_console_tolerates_missing_window():
    """找不到窗口要安静返回 False：pid 不存在、非 Windows、无权限都不能崩。

    pid=0 匹配不到任何可见顶层窗口，正好当"找不到"的样本。
    真正的窗口最小化只在 Windows 上实测过，见仓库文档的 12-13 记录。
    """
    assert start_local.minimize_console(0) is False


def test_wait_ready_gives_up_on_failed(monkeypatch):
    """预热失败要立刻返回 failed，不能干等到 timeout——那会让用户白等 3 分钟。"""
    calls = iter([{"code": 0, "data": {"status": "failed", "elapsedSeconds": 4.0, "error": "模型文件缺失"}}])

    def fake_get(url, timeout=5.0):
        try:
            return next(calls)
        except StopIteration:
            raise AssertionError("failed 之后不应该继续轮询") from None

    monkeypatch.setattr(start_local, "_get_json", fake_get)

    assert start_local.wait_ready("http://x", timeout=300).status == "failed"


def test_wait_ready_survives_unreachable_service(monkeypatch):
    """服务还没起来时读不到 JSON，不能抛异常，要继续等。"""
    replies = iter([None, None, {"code": 0, "data": {"status": "done", "elapsedSeconds": 9.0}}])
    monkeypatch.setattr(start_local, "_get_json", lambda url, timeout=5.0: next(replies))

    assert start_local.wait_ready("http://x", timeout=10).status == "done"


def test_wait_ready_carries_upstream_error(monkeypatch):
    """失败原因要带出来：只回一个 failed，调用方就没法给建议，用户只能看堆栈。"""
    monkeypatch.setattr(
        start_local,
        "_get_json",
        lambda url, timeout=5.0: {
            "code": 0,
            "data": {
                "status": "failed",
                "elapsedSeconds": 6.8,
                "error": "ConnectionConfigException: (code=1, message=Open local milvus failed)",
            },
        },
    )
    result = start_local.wait_ready("http://x", timeout=30)
    assert result.status == "failed"
    assert "Open local milvus failed" in (result.error or "")
    assert result.elapsed == 6.8


def test_report_failed_never_says_ready(capsys):
    """12-14 实测的坑：failed 也打"模型已就绪"，用户信了，第一问直接 500。"""
    start_local.report_warmup(
        start_local.WarmUpResult(status="failed", error="boom", polled=6.8), reused=False
    )
    out = capsys.readouterr().out
    assert "预热失败" in out
    assert "就绪" not in out


def test_report_vector_lock_gives_actionable_advice(capsys):
    """抢锁必须说清"不是变慢、是会报错"，并给出两条能立刻做的路。"""
    start_local.report_warmup(
        start_local.WarmUpResult(
            status="failed",
            error="ConnectionConfigException: (code=1, message=Open local milvus failed)",
            polled=6.8,
        ),
        reused=False,
    )
    out = capsys.readouterr().out
    assert "另一个进程" in out
    assert "不是变慢" in out
    assert "MILVUS_URI" in out


def test_report_unknown_failure_does_not_invent_advice(capsys):
    """翻不出来的错误不许编建议：猜错的指导比没有更浪费时间。"""
    start_local.report_warmup(
        start_local.WarmUpResult(status="failed", error="KeyError: 'foo'"), reused=False
    )
    out = capsys.readouterr().out
    assert "KeyError" in out
    assert "MILVUS_URI" not in out


def test_report_reuse_does_not_replay_last_warmup_time(capsys):
    """复用已有实例时那个 24.3 秒是它**上次**的，会让人以为又等了一遍。"""
    start_local.report_warmup(
        start_local.WarmUpResult(status="done", elapsed=24.3, polled=0.6), reused=True
    )
    out = capsys.readouterr().out
    assert "复用" in out
    assert "24.3" not in out


def test_report_fresh_start_keeps_warmup_time(capsys):
    """新起的实例才该报预热耗时——那是用户真等的时间。"""
    start_local.report_warmup(
        start_local.WarmUpResult(status="done", elapsed=24.3, polled=24.4), reused=False
    )
    out = capsys.readouterr().out
    assert "模型已就绪" in out
    assert "24" in out


def test_model_is_cached_requires_complete_weight(tmp_path, monkeypatch):
    """半截权重不算缓存。

    下载中断会留下一个不完整的 .bin，此时若判定为"已缓存"，脚本会开离线模式，
    加载时报 "size mismatch"，用户根本看不出是下载没完成。
    """
    monkeypatch.setattr(start_local, "WEIGHT_MIN_BYTES", 10)
    monkeypatch.setattr(
        start_local, "model_dir", lambda model=start_local.MODEL_NAME: tmp_path
    )
    (tmp_path / "pytorch_model.bin").write_bytes(b"x" * 5)
    (tmp_path / "modules.json").write_text("{}", encoding="utf-8")
    (tmp_path / "1_Pooling").mkdir()
    (tmp_path / "1_Pooling" / "config.json").write_text("{}", encoding="utf-8")

    assert start_local.model_is_cached() is False

    (tmp_path / "pytorch_model.bin").write_bytes(b"x" * 20)

    assert start_local.model_is_cached() is True


def test_model_is_cached_needs_pooling_config(tmp_path, monkeypatch):
    """缺 1_Pooling 不报错但召回会变差（静默退化成 mean pooling），所以要拦。"""
    monkeypatch.setattr(start_local, "WEIGHT_MIN_BYTES", 1)
    monkeypatch.setattr(
        start_local, "model_dir", lambda model=start_local.MODEL_NAME: tmp_path
    )
    (tmp_path / "pytorch_model.bin").write_bytes(b"x" * 8)
    (tmp_path / "modules.json").write_text("{}", encoding="utf-8")

    assert start_local.model_is_cached() is False


def test_ensure_env_never_overwrites_local_config(tmp_path, monkeypatch):
    """已存在的 .env 一律不动：里面可能有用户改过的端口、凭据、路径。"""
    env = tmp_path / ".env"
    env.write_text("OLD=1", encoding="utf-8")
    default = tmp_path / "default.env"
    default.write_text("NEW=1", encoding="utf-8")
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(start_local, "DEFAULT_ENV", default)

    assert start_local.ensure_env() == "exists"
    assert env.read_text(encoding="utf-8") == "OLD=1"


def test_ensure_vector_snapshot_restores_once(tmp_path, monkeypatch):
    """快照解压一次就够：第二次必须跳过，否则每次启动都覆盖正在用的库。"""
    snap = tmp_path / "snap.zip"
    with zipfile.ZipFile(snap, "w") as zf:
        zf.writestr("collections/teaching_assistant_chunks_d768/part", "1")
    monkeypatch.setattr(start_local, "SNAPSHOT", snap)
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)
    db = tmp_path / "milvus.db"

    assert start_local.ensure_vectors(db) == "restored"
    assert (db / start_local.SNAPSHOT_MARK).is_file()  # 标记是"完整解压过"的凭据
    assert start_local.ensure_vectors(db) == "exists"


def test_snapshot_ready_requires_marker(tmp_path):
    """只有集合目录、没有标记 → 视为半截解压。

    断电或磁盘满会在解压中途留下空壳，此时若判定"已就绪"，之后每次启动都不再
    解压，服务永远起不来，且没有任何提示能指向这件事。
    """
    db = tmp_path / "milvus.db"
    (db / "collections" / "teaching_assistant_chunks_d768").mkdir(parents=True)

    assert start_local.snapshot_ready(db) is False

    (db / start_local.SNAPSHOT_MARK).write_text("ok", encoding="utf-8")

    assert start_local.snapshot_ready(db) is True


def test_snapshot_ready_reloads_when_snapshot_changed(tmp_path, monkeypatch):
    """组员 pull 到新快照后要自动换库。

    标记还在、集合目录也在，唯一变化是 zip 体积——不比这一项就永远用旧库，
    而"用旧库"的唯一症状是检索结果对不上，很难查到根因。
    """
    db = tmp_path / "milvus.db"
    (db / "collections" / "teaching_assistant_chunks_d768").mkdir(parents=True)
    snap = tmp_path / "snap.zip"
    snap.write_bytes(b"x" * 100)
    monkeypatch.setattr(start_local, "SNAPSHOT", snap)
    start_local.write_snapshot_mark(db, snap.name)

    assert start_local.snapshot_ready(db) is True

    snap.write_bytes(b"x" * 300)  # 新快照，体积变了
    assert start_local.snapshot_ready(db) is False


def test_snapshot_ready_keeps_user_rebuilt_library(tmp_path, monkeypatch):
    """用户自己 --refresh-vectors 建的库不能被仓库快照覆盖，否则白算 4 分钟。"""
    db = tmp_path / "milvus.db"
    (db / "collections" / "teaching_assistant_chunks_d768").mkdir(parents=True)
    snap = tmp_path / "snap.zip"
    snap.write_bytes(b"x" * 100)
    monkeypatch.setattr(start_local, "SNAPSHOT", snap)
    start_local.write_snapshot_mark(db, "rebuilt")

    assert start_local.snapshot_ready(db) is True

    snap.write_bytes(b"x" * 300)  # 仓库快照变了也不换，用户那份是新的
    assert start_local.snapshot_ready(db) is True


def test_version_gate_rejects_too_new(monkeypatch):
    """3.14+ 要拦在前头：torch 没有对应轮子，让它去 pip 装只会得到一屏红字。"""
    monkeypatch.setattr(start_local.sys, "version_info", (3, 14, 0))
    assert "太新" in (start_local.version_problem() or "")


def test_version_gate_accepts_312(monkeypatch):
    monkeypatch.setattr(start_local.sys, "version_info", (3, 12, 4))
    assert start_local.version_problem() is None


def test_version_gate_rejects_too_old(monkeypatch):
    monkeypatch.setattr(start_local.sys, "version_info", (3, 9, 13))
    assert "3.10" in (start_local.version_problem() or "")


def test_env_blockers_stops_on_blank_key(tmp_path):
    """缺 key 要拒启：页面能开就让人以为一切正常，直到问出第一句才 401。"""
    env = tmp_path / ".env"
    env.write_text("DEEPSEEK_API_KEY=\nEMBEDDING_MODEL=BAAI/bge-base-zh-v1.5\n", encoding="utf-8")

    blockers = start_local.env_blockers(env)

    assert any("DEEPSEEK_API_KEY" in item for item in blockers)


def test_env_blockers_passes_with_key(tmp_path):
    env = tmp_path / ".env"
    env.write_text("DEEPSEEK_API_KEY=sk-x\n", encoding="utf-8")

    assert start_local.env_blockers(env) == []


def test_env_blockers_rejects_unreadable_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# 只有注释，没有一行 KEY=VALUE\n", encoding="utf-8")

    assert start_local.env_blockers(env)


def test_shipped_default_env_carries_no_secret():
    """随仓库分发的默认配置不能带真实 key：仓库多人可拉，key 会随 main 一起泄漏。

    真实 key 只放本地 .env（已 gitignore）；缺 key 时 env_blockers 会拒绝启动。
    """
    values = start_local.read_env_file(start_local.DEFAULT_ENV)

    assert values.get("DEEPSEEK_API_KEY", "") == ""


def test_env_warnings_flags_stale_model(tmp_path):
    """已存在的 .env 不会被覆盖，所以要把"写的模型和实际用的不一样"讲出来。"""
    env = tmp_path / ".env"
    env.write_text("DEEPSEEK_API_KEY=sk-x\nEMBEDDING_MODEL=BAAI/bge-m3\n", encoding="utf-8")

    notes = " ".join(start_local.env_warnings(env, tmp_path / "models" / "bge-base-zh-v1.5"))

    assert "bge-m3" in notes


def test_env_warnings_quiet_when_config_matches(tmp_path):
    env = tmp_path / ".env"
    forced = tmp_path / "models" / "bge-base-zh-v1.5"
    env.write_text(
        f"DEEPSEEK_API_KEY=sk-x\nEMBEDDING_MODEL={forced}\n", encoding="utf-8"
    )

    assert start_local.env_warnings(env, forced) == []


def test_resolve_milvus_uri_relative_to_repo(tmp_path, monkeypatch):
    """快照要解到服务真正打开的那个目录：相对路径按仓库根算，不按 cwd。"""
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)
    monkeypatch.delenv("MILVUS_URI", raising=False)
    env = tmp_path / ".env"
    env.write_text("MILVUS_URI=./milvus.db\n", encoding="utf-8")

    assert start_local.resolve_milvus_uri(env) == (tmp_path / "milvus.db").resolve()


def test_resolve_milvus_uri_leaves_remote_alone(tmp_path, monkeypatch):
    """远程 Milvus 不该往本地解压快照。"""
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)
    monkeypatch.delenv("MILVUS_URI", raising=False)
    env = tmp_path / ".env"
    env.write_text("MILVUS_URI=http://10.0.0.5:19530\n", encoding="utf-8")

    assert start_local.resolve_milvus_uri(env) is None


def test_resolve_database_path_relative_to_repo(tmp_path, monkeypatch):
    """业务库位置要和 alembic 一致：写死 repo/ai_assistant.db 时用户改 .env 就白跑迁移。"""
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    env = tmp_path / ".env"
    env.write_text("DATABASE_URL=sqlite:///./ai_assistant.db\n", encoding="utf-8")

    assert start_local.resolve_database_path(env) == (tmp_path / "ai_assistant.db").resolve()


def test_resolve_database_path_ignores_other_backends(tmp_path, monkeypatch):
    """MySQL 之类判断不了"库在不在"，交给 alembic 自己（幂等），不要乱猜路径。"""
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    env = tmp_path / ".env"
    env.write_text("DATABASE_URL=mysql+pymysql://u:p@h/db\n", encoding="utf-8")

    assert start_local.resolve_database_path(env) is None


def test_port_in_use_detects_listener():
    """端口被别的程序占着时要能提前说，而不是干等 120 秒再说"看报错窗口"。"""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        assert start_local.port_in_use(port) is True

    assert start_local.port_in_use(port) is False


def test_download_resumes_from_part_file(tmp_path, monkeypatch):
    """断点续传：已有 .part 时发 Range 头，并追加写，不能从头覆盖。

    391MB 在 2MB/s 的网下要 3 分钟，中途抖一次就整份重下——对方网速不由我们决定。
    """
    dest = tmp_path / "w.bin"
    (tmp_path / "w.bin.part").write_bytes(b"0123456789")
    seen = {}

    class FakeResp:
        status = 206
        headers = {"Content-Length": "5"}

        def __init__(self):
            self.chunks = [b"ABCDE", b""]

        def read(self, n=-1):
            return self.chunks.pop(0) if self.chunks else b""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=60):
        seen["range"] = req.get_header("Range")
        return FakeResp()

    monkeypatch.setattr(start_local.urllib.request, "urlopen", fake_urlopen)

    start_local._download("http://x/w.bin", dest, "w.bin")

    assert seen["range"] == "bytes=10-"
    assert dest.read_bytes() == b"0123456789ABCDE"


def test_missing_modules_reports_only_absent(monkeypatch):
    """依赖检查要能指名道姓，否则用户面对一堆报错不知道缺哪一个。"""
    monkeypatch.setattr(start_local, "REQUIRED_MODULES", ("json", "no_such_pkg_xyz"))

    assert start_local.missing_modules() == ["no_such_pkg_xyz"]


def test_space_problem_warns_when_disk_is_short(tmp_path, monkeypatch):
    """磁盘不足要提前拦，而不是等 pip/下载在第三种报错里失败。"""
    monkeypatch.setenv("AI_ASSISTANT_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(start_local.shutil, "disk_usage",
                        lambda path: type("U", (), {"free": 800 * 1024 * 1024})())

    note = start_local.space_problem(2400)

    assert "800MB" in note
    assert "1.7GB" in note  # 说清真实落盘量，别让人以为要腾出 2.4GB（那是解包峰值）
    assert "AI_ASSISTANT_HOME" in note  # 要给出换盘的路，而不是只说不够


def test_space_problem_quiet_when_plenty(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_ASSISTANT_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(start_local.shutil, "disk_usage",
                        lambda path: type("U", (), {"free": 50 * 1024 ** 3})())

    assert start_local.space_problem(2400) is None


def test_free_space_falls_back_to_existing_parent(tmp_path, monkeypatch):
    """首次运行时 install_root 还不存在，得往上找父目录，否则查空间直接报错。"""
    monkeypatch.setenv("AI_ASSISTANT_HOME", str(tmp_path / "not" / "yet" / "created"))
    monkeypatch.setattr(start_local.shutil, "disk_usage",
                        lambda path: type("U", (), {"free": 1024 ** 3})())

    assert start_local.free_space_mb(start_local.install_root()) == 1024.0


def test_launchers_share_the_same_gate():
    """两个启动器的版本闸门和安装根目录必须一致，否则同一仓库在两套系统上行为不同。"""
    gate = "(3,10) <= sys.version_info[:2] <= (3,13)"
    for name in ("start_local.cmd", "start_local.sh"):
        text = (start_local.HERE / name).read_text(encoding="utf-8")
        assert gate in text, f"{name} 的版本闸门漂了"
        assert "AI_ASSISTANT_HOME" in text, f"{name} 没跟 install_root 的规则"


def test_gitattributes_pins_launcher_line_endings():
    """.sh 带 CR 在 Linux 上会报 bad interpreter；.cmd 用 LF 会让 goto 跳错位置。"""
    lines = {}
    for line in (start_local.HERE / ".gitattributes").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            lines[line.split()[0]] = line
    assert "eol=lf" in lines["start_local.sh"]
    assert "eol=crlf" in lines["start_local.cmd"]


def test_docs_fingerprint_ignores_mtime_but_tracks_content(tmp_path, monkeypatch):
    """指纹只看内容：clone 会把 mtime 全改成 checkout 时间，靠时间戳等于每台新机器都误报。"""
    docs = tmp_path / "data" / "docs" / "python"
    docs.mkdir(parents=True)
    page = docs / "01-basics.md"
    page.write_text("变量不需要声明类型", encoding="utf-8")
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)

    first = start_local.docs_fingerprint()
    page.touch()  # 只改 mtime
    assert start_local.docs_fingerprint() == first

    page.write_text("变量不需要声明类型；补充一句", encoding="utf-8")
    assert start_local.docs_fingerprint() != first


def test_ensure_vectors_warns_only_when_docs_really_changed(tmp_path, monkeypatch, capsys):
    """快照与课件对不上才提示；内容没变时一句都不说，免得用户以为要重建 4 分钟。"""
    docs = tmp_path / "data" / "docs"
    docs.mkdir(parents=True)
    (docs / "a.md").write_text("v1", encoding="utf-8")
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)

    snap = tmp_path / "snap.zip"
    with zipfile.ZipFile(snap, "w") as zf:
        zf.writestr("collections/teaching_assistant_chunks_d768/part", "1")
        zf.writestr(
            start_local.SNAPSHOT_META,
            json.dumps({"docs": start_local.docs_fingerprint()}),
        )
    monkeypatch.setattr(start_local, "SNAPSHOT", snap)
    db = tmp_path / "milvus.db"

    assert start_local.ensure_vectors(db) == "restored"
    capsys.readouterr()
    assert start_local.ensure_vectors(db) == "exists"
    assert "对不上" not in capsys.readouterr().out

    (docs / "a.md").write_text("v2 改了课件", encoding="utf-8")
    assert start_local.ensure_vectors(db) == "exists"
    assert "对不上" in capsys.readouterr().out


def test_snapshot_docs_hash_is_authoritative_not_recomputed(tmp_path, monkeypatch):
    """基准来自 zip，不是"解压那一刻的课件"。

    否则拿到"旧快照 + 被别人改过的课件"时，会把改过的课件当成基准，永远查不出错配。
    """
    docs = tmp_path / "data" / "docs"
    docs.mkdir(parents=True)
    (docs / "a.md").write_text("现在的内容", encoding="utf-8")
    monkeypatch.setattr(start_local, "REPO_ROOT", tmp_path)

    snap = tmp_path / "snap.zip"
    with zipfile.ZipFile(snap, "w") as zf:
        zf.writestr(start_local.SNAPSHOT_META, json.dumps({"docs": "deadbeef00000000"}))
    monkeypatch.setattr(start_local, "SNAPSHOT", snap)

    assert start_local.snapshot_docs_hash() == "deadbeef00000000"


def test_snapshot_docs_hash_missing_meta_is_unknown(tmp_path, monkeypatch):
    """旧包没有清单 → 返回空串表示"无法判断"，而不是拿当前课件顶上。"""
    snap = tmp_path / "old.zip"
    with zipfile.ZipFile(snap, "w") as zf:
        zf.writestr("collections/x/part", "1")
    monkeypatch.setattr(start_local, "SNAPSHOT", snap)

    assert start_local.snapshot_docs_hash() == ""


def test_read_snapshot_mark_accepts_legacy_plain_text(tmp_path):
    """旧标记只写了一个文件名，读到它不能崩，也不能凭空造一个 docs 指纹。"""
    db = tmp_path / "milvus.db"
    db.mkdir()
    (db / start_local.SNAPSHOT_MARK).write_text("teaching_vectors_d768.zip", encoding="utf-8")

    mark = start_local.read_snapshot_mark(db)
    assert mark == {"snapshot": "teaching_vectors_d768.zip"}
    assert "docs" not in mark  # 没有指纹就不比，避免把当前课件误认成基准


def test_torch_cuda_note_passes_cpu_build(monkeypatch):
    """CPU 版 torch 不该有任何输出：一句废话都不加，启动日志保持干净。"""
    monkeypatch.setattr(start_local, "torch_is_cuda", lambda: False)

    assert start_local.torch_cuda_note() is None


def test_torch_cuda_note_reports_size_without_blocking(monkeypatch):
    """CUDA 版只在 CPU 机器上白占磁盘，能正常跑，所以报体积 + 给命令，不给退出码。"""
    monkeypatch.setattr(start_local, "torch_is_cuda", lambda: True)
    monkeypatch.setattr(start_local, "torch_disk_mb", lambda: 2412.0)

    note = start_local.torch_cuda_note()

    assert "2412MB" in note
    assert "不拦你启动" in note
    assert "download.pytorch.org/whl/cpu" in note
