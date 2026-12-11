#!/bin/sh
# 工具链环境：若仓库内自带便携工具链 .toolchain/bin，就前置到 PATH。
# 缺失时回退系统安装的 iverilog/vvp/yosys（Docker 镜像即如此）。
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
if [ -d "$ROOT/.toolchain/bin" ]; then
    PATH="$ROOT/.toolchain/bin:$PATH"
    export PATH
fi
