#!/usr/bin/env sh
# macOS / Linux 一条命令启动：建独立运行时 → 起服务 → 等预热 → 开页面。
#
#   ./contexts/teaching_assistant/start_local.sh
#
# 和 start_local.cmd 做的是同一件事，两边必须同步改：安装根目录、版本闸门、
# 探查顺序、坏运行时重建，任何一处不一致，同一个仓库在两套系统上就会给出
# 不同的行为（最难查的那种 bug）。
#
# 为什么建 venv 而不用系统 Python：把 400MB 依赖装进"PATH 上碰巧第一个"
# 解释器，既污染用户环境又不可复现。venv 放在 $AI_ASSISTANT_HOME/venv
# （默认 ~/.ai-assistant/venv），只建一次。
#
# 指定基础解释器：TA_PYTHON=/usr/local/bin/python3.12 ./start_local.sh
set -u

# 与 start_local.install_root() 同一条规则：AI_ASSISTANT_HOME 一个变量决定
# 运行时和模型的位置，搬走 1.7GB 不用改代码；有 LOCALAPPDATA（Git Bash /
# MSYS）时跟 .cmd 落到同一个目录，避免同一台机器建两份运行时。
if [ -n "${AI_ASSISTANT_HOME:-}" ]; then
    ROOT=$AI_ASSISTANT_HOME
elif [ -n "${LOCALAPPDATA:-}" ]; then
    ROOT=$LOCALAPPDATA/ai-assistant
else
    ROOT=$HOME/.ai-assistant
fi
VENV=$ROOT/venv
HERE=$(cd "$(dirname "$0")" && pwd)

# 版本闸门只在这一处定义：3.10–3.13。只 import sys 是不够的，PATH 上往往是
# 刚装的最新版（3.14+），而 torch 还没有对应轮子。
VERCHK='import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)'

supports_py() {
    # $1 可能是命令名（python3.12）或绝对路径，两种都得能跑
    "$1" -c "$VERCHK" >/dev/null 2>&1
}

# 定位已有的运行时：POSIX 是 venv/bin/python，Git Bash / MSYS 是 Scripts/python.exe
find_venv_py() {
    for candidate in "$VENV/bin/python" "$VENV/Scripts/python.exe"; do
        if [ -x "$candidate" ]; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    return 1
}

hold() {
    # 只在交互终端停一下：管道里跑（自动化、CI）不能卡住
    if [ -t 0 ]; then
        printf '\n按回车关闭...'
        read -r _
    fi
}

VPY=$(find_venv_py || true)

# 用不被支持的 Python 建的运行时，比没有还糟：每次启动都在 start_local.py
# 里失败，而唯一出路是删掉一个用户根本不知道的目录。所以先验，验不过就重建。
if [ -n "$VPY" ] && ! supports_py "$VPY"; then
    printf '现有运行时用的不是 3.10–3.13，删掉重建：%s\n' "$VENV"
    rm -rf "$VENV"
    VPY=""
fi

if [ -z "$VPY" ]; then
    BASE=""
    if [ -n "${TA_PYTHON:-}" ]; then
        if supports_py "$TA_PYTHON"; then
            BASE=$TA_PYTHON
        else
            printf '\nTA_PYTHON 不是 3.10–3.13：%s\n' "$TA_PYTHON"
            printf '  换成一个 3.10–3.13 的解释器，或 unset TA_PYTHON 让它自动探查。\n'
            hold
            exit 1
        fi
    else
        # 顺序与 .cmd 一致：3.12 → 3.11 → 3.10 → 3.13，多个版本时优先 3.12
        for candidate in python3.12 python3.11 python3.10 python3.13 python3 python; do
            if command -v "$candidate" >/dev/null 2>&1 && supports_py "$candidate"; then
                BASE=$candidate
                break
            fi
        done
    fi

    if [ -z "$BASE" ]; then
        printf '\n没找到 Python 3.10–3.13。\n'
        printf '  macOS：brew install python@3.12\n'
        printf '  Ubuntu/Debian：sudo apt install python3.12 python3.12-venv\n'
        printf '  或者指定已有的：TA_PYTHON=/path/to/python3.12 %s\n' "$0"
        printf '  注意：系统自带的 python3 常是 3.9（macOS CommandLineTools）或 3.14+，都会被拦下。\n'
        hold
        exit 1
    fi

    printf '用 %s 在 %s 建独立运行时（一次性，约 10 秒）...\n' "$BASE" "$VENV"
    if ! "$BASE" -m venv "$VENV"; then
        printf '\n建运行时失败。常见的两种：\n'
        printf '  Debian/Ubuntu 缺 venv 模块：sudo apt install python3-venv\n'
        printf '  目录无写权限：换一块盘，AI_ASSISTANT_HOME=/path ./start_local.sh\n'
        hold
        exit 1
    fi

    VPY=$(find_venv_py || true)
    if [ -z "$VPY" ]; then
        printf '\n建完仍找不到 venv 里的解释器：%s\n' "$VENV"
        hold
        exit 1
    fi
fi

# 运行时依赖（含 torch）装在这一个解释器里，之后每步都在它里面跑
"$VPY" "$HERE/start_local.py" "$@"
status=$?
if [ "$status" -ne 0 ]; then
    hold
fi
exit "$status"
