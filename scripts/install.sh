#!/usr/bin/env bash
# ONE TRUTH installer for macOS / Linux.
# Usage: curl -fsSL .../install.sh | bash   or   bash scripts/install.sh [--dev]
set -euo pipefail

REPO="${OTT_REPO:-https://github.com/tianya066/onetruth.git}"
DEV=0
[ "${1:-}" = "--dev" ] && DEV=1

need() { command -v "$1" >/dev/null 2>&1; }

if ! need python3; then
  echo "缺少 Python 3.11+。安装建议："
  echo "  macOS : brew install python@3.12"
  echo "  Linux : sudo apt install python3.12"
  exit 2
fi

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)'; then
  echo "Python 版本过低：$(python3 -V)。需要 3.11+"
  exit 2
fi

if [ "$DEV" = "1" ]; then
  echo "开发模式：克隆仓库并 editable 安装"
  if [ ! -d onetruth ]; then git clone "$REPO" onetruth; fi
  cd onetruth
  python3 -m pip install -e .
else
  echo "从仓库直接安装"
  python3 -m pip install --upgrade "git+${REPO}"
fi

echo
echo "安装完成，开始体检："
ott doctor
echo
echo "下一步："
echo "  ott init demo && ott run --demo --expect-fail"
echo "  ott secure --demo"
