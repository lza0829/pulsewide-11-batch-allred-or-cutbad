`include "pwm_params.vh"
// 合装名册钩：一次装载最多三份脉宽作业，按当前裁定口径给出有效过关名单。
//
// 单份作业自身合格的原有规矩不变：周期刻度落在 [PWM_PERIOD_MIN, PWM_PERIOD_MAX]
// 即自身可过关；越窗的那份自身不合格。
//
// 合跑时两种口径：
//   ALLRED=1 连坐空名：只要有一份越窗，有效过关名单整表抽空（三份都从名单移除）。
//   ALLRED=0 只划坏名：仅剔除越窗那份，其余自身合格的作业照常留名。
module batch_pack #(
    parameter ALLRED = `PWM_BATCH_ALLRED
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       run_pulse,
    input  wire [2:0] slot_used,      // 本轮实际参跑的槽位（未用槽位不参与裁定）
    input  wire [3:0] job_id0,
    input  wire [3:0] job_id1,
    input  wire [3:0] job_id2,
    input  wire [7:0] job_period0,
    input  wire [7:0] job_period1,
    input  wire [7:0] job_period2,
    output reg  [2:0] accepted_mask,  // 有效过关名单（按槽位）
    output reg  [2:0] rejected_mask,  // 被移除出名单的作业
    output reg  [1:0] accepted_count,
    output reg  [1:0] rejected_count,
    output reg        allred_hit,     // 本轮是否触发了“整表抽空”
    output reg  [3:0] first_accepted_id,
    output wire [2:0] window_mask     // 各槽自身周期是否合法（不看口径）
);
    wire [2:0] used = slot_used;
    wire [2:0] win  = window_mask;
    wire [2:0] bad  = used & ~win;
    wire [2:0] self_ok = used & win;

    assign window_mask = {
        (job_period2 >= `PWM_PERIOD_MIN) && (job_period2 <= `PWM_PERIOD_MAX),
        (job_period1 >= `PWM_PERIOD_MIN) && (job_period1 <= `PWM_PERIOD_MAX),
        (job_period0 >= `PWM_PERIOD_MIN) && (job_period0 <= `PWM_PERIOD_MAX)
    };

    function [1:0] pop3(input [2:0] v);
        pop3 = {1'b0, v[0]} + {1'b0, v[1]} + {1'b0, v[2]};
    endfunction

    wire any_bad = |bad;
    wire [2:0] acc_next = ALLRED ? (any_bad ? 3'b000 : used) : self_ok;
    wire [2:0] rej_next = ALLRED ? (any_bad ? used  : 3'b000) : bad;

    // 名单首名：按槽位从前往后取第一个留名的作业编号，全空则给 0。
    wire [3:0] first_next =
        acc_next[0] ? job_id0 :
        acc_next[1] ? job_id1 :
        acc_next[2] ? job_id2 : 4'd0;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            accepted_mask <= 3'b000;
            rejected_mask <= 3'b000;
            accepted_count <= 2'd0;
            rejected_count <= 2'd0;
            allred_hit <= 1'b0;
            first_accepted_id <= 4'd0;
        end else if (run_pulse) begin
            accepted_mask <= acc_next;
            rejected_mask <= rej_next;
            accepted_count <= pop3(acc_next);
            rejected_count <= pop3(rej_next);
            allred_hit <= ALLRED ? any_bad : 1'b0;
            first_accepted_id <= first_next;
        end
    end
endmodule
