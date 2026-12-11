# 脉宽（pulsewide）

模块级可综合 Verilog · PWM 周期/占空/死区观测栈。

- 观测页 http://127.0.0.1:8300
- 控制面 http://127.0.0.1:13300
- `docker compose up -d --build`
- 页面只展示可读摘要与表格，不出现原始结构包。


## 合装名册裁定口径（两面可拨，选择落盘冷启动保持）

一次合装最多塞入三份脉宽作业同跑。**单份作业自身合格的原有规矩不变**：
只看它自己的周期刻度是否落在合法窗口 `[PWM_PERIOD_MIN, PWM_PERIOD_MAX]`。

掺入窗外非法作业后，“有效过关名单”按当前口径裁定，二选一：

- **连坐空名 `batch_allred`（出厂默认）**：只要有一份越窗，名单整表抽空，
  哪怕另外两份各自单跑都能亮绿，也不得在名单上留名。
- **只划坏名 `batch_cutbad`**：仅把越窗那份移出名单，其余自身合格能绿的作业
  名称照常保留。

同一份“两好一窗外”样本上，两套口径给出的名单完全相反（空集 ↔ 两份好作业）。

### 样本与核验

- 夹具 `data/fixtures/batch_cases.txt`：两好一窗外、一好两窗外、
  窗外排头 / 窗外居中 / 纯单份合法 / 纯单份越窗，合计六套。
- `tb/tb_batch_pack.v` + `scripts/run_batch_case.sh`：真实编译仿真，按口径
  逐位对拍有效过关掩码与移出掩码。
- `harness/batch_policy.py`：口径读写、判定、四套以上形态复现矩阵、
  两口径名单整表互换、冷启动持久化。
- 对外两处核验同刻站住：
  1. 合装名册页 `/api/batch` 的有效过关名单与终局并读 `/api/suite` 的亮灭一致；
  2. 各份占空对照 `/api/duty` 不得宣称名单之外的作业在本轮仍算过关。
- 波形巡检（`/api/wave`）与综合晒单（`/api/synth`，两口径都无锁存）保持亮绿。
- 邻路只跑合法单份作业的会话不受牵连；双路旁听页的甲/乙名单经双线程并行读取
  维持原貌（`harness/dual_slot.py`）。

口径选择写 `data/runs/batch_policy.json`，每次读取都重读；
新进程 / 服务重启后仍绑定同一套（环境变量 `PWM_BATCH_ALLRED` 可临时覆盖）。
切换：`sh scripts/set_batch_policy.sh allred|cutbad`。

## 一键总验收

```sh
sh scripts/verify_task.sh
```

串联：两条独立核验链（波形+综合、钩子）、四套以上合跑形态在两口径下逐位复现、
三页同口径对拍、两口径名单整表互换、冷启动持久化、邻路隔离与双线程并行读、
前端构建、自起 uvicorn 的真实 HTTP 冒烟。逐条结果写 `data/runs/acceptance.json`，
全部通过打印 `TASK_ACCEPTANCE_PASS` 并以退出码 0 结束。

## 本地直跑页面（不经 Docker）

```sh
cd frontend && npm install && npm run build && cd ..
PYTHONPATH=/workspace:/workspace/backend \
  python3 -m uvicorn app.main:app --host 127.0.0.1 --port 13300
```

无系统 EDA 工具时，可把 Debian 官方 `iverilog`/`yosys` 及其依赖的 deb 解压到
`.toolchain/`（布局见 `.toolchain/bin` 包装器），所有脚本会自动前置该路径。
