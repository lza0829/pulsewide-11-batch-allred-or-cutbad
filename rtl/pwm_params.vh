`ifndef PWM_PARAMS_VH
`define PWM_PARAMS_VH
`define PWM_CLK_DIV  4
`define PWM_PERIOD   16
`define PWM_DUTY     6
`define PWM_DEAD     2

// 周期合法窗口：单份作业的周期刻度必须落在 [MIN, MAX] 才算自身合格。
`ifndef PWM_PERIOD_MIN
`define PWM_PERIOD_MIN 2
`endif
`ifndef PWM_PERIOD_MAX
`define PWM_PERIOD_MAX 64
`endif

// 合装名册裁定口径：
//   1 = 连坐空名（整表抽空）：只要有一份周期越窗，有效过关名单整表清空；
//   0 = 只划坏名（剔窗外留好）：仅剔除越窗那份，其余自身合格作业照常留名。
`ifndef PWM_BATCH_ALLRED
`define PWM_BATCH_ALLRED 1
`endif
`endif
