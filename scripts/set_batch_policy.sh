#!/bin/sh
# 合装裁定口径开关：不带参数看当前口径；带 allred / cutbad 切换口径。
#   sh scripts/set_batch_policy.sh            # 看
#   sh scripts/set_batch_policy.sh allred     # 连坐空名
#   sh scripts/set_batch_policy.sh cutbad     # 只划坏名
set -e
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
case "${1:-show}" in
  allred|连坐|连坐空名|整表抽空) python3 -I -c "
import sys; sys.path.insert(0, '$ROOT')
from harness import batch_policy as p
p.set_allred(True)
print('合装口径：' + p.policy_name())" ;;
  cutbad|只划坏名|剔窗外留好) python3 -I -c "
import sys; sys.path.insert(0, '$ROOT')
from harness import batch_policy as p
p.set_allred(False)
print('合装口径：' + p.policy_name())" ;;
  show)
    python3 -I -c "
import sys; sys.path.insert(0, '$ROOT')
from harness import batch_policy as p
print('合装口径：' + p.policy_name())
j = p.judgment()
print('样本：' + j['sample'] + ' · 有效过关名单：' + ('、'.join(j['accepted']) or '（空集）'))" ;;
  *) echo "用法: $0 [allred|cutbad|show]" >&2; exit 2 ;;
esac
