`timescale 1ns/1ps
`include "pwm_params.vh"
// 合装名册波形巡检：三份脉宽作业同跑，按当前口径给出有效过关名单。
// 期望的通过掩码由外面按口径算好后经 plusarg 传入，本台只做测与对拍。
module tb_batch_pack;
    reg clk = 0;
    reg rst_n = 0;
    reg run_pulse = 0;
    always #5 clk = ~clk;

    reg [7:0] p0 = 8'd16;
    reg [7:0] p1 = 8'd20;
    reg [7:0] p2 = 8'd200;
    reg [2:0] used = 3'b111;
    reg [3:0] id0 = 4'd1;
    reg [3:0] id1 = 4'd2;
    reg [3:0] id2 = 4'd3;

    wire [2:0] accepted_mask;
    wire [2:0] rejected_mask;
    wire [1:0] accepted_count;
    wire [1:0] rejected_count;
    wire       allred_hit;
    wire [3:0] first_accepted_id;
    wire [2:0] window_mask;

    batch_pack dut (
        .clk(clk), .rst_n(rst_n), .run_pulse(run_pulse),
        .slot_used(used),
        .job_id0(id0), .job_id1(id1), .job_id2(id2),
        .job_period0(p0), .job_period1(p1), .job_period2(p2),
        .accepted_mask(accepted_mask), .rejected_mask(rejected_mask),
        .accepted_count(accepted_count), .rejected_count(rejected_count),
        .allred_hit(allred_hit), .first_accepted_id(first_accepted_id),
        .window_mask(window_mask)
    );

    integer expect_acc, expect_rej;
    initial begin
        if (!$value$plusargs("P0=%d", p0)) p0 = 16;
        if (!$value$plusargs("P1=%d", p1)) p1 = 20;
        if (!$value$plusargs("P2=%d", p2)) p2 = 200;
        if (!$value$plusargs("USED=%d", used)) used = 3'b111;
        if (!$value$plusargs("ID0=%d", id0)) id0 = 1;
        if (!$value$plusargs("ID1=%d", id1)) id1 = 2;
        if (!$value$plusargs("ID2=%d", id2)) id2 = 3;
        if (!$value$plusargs("EXPECT_ACC=%d", expect_acc)) expect_acc = -1;
        if (!$value$plusargs("EXPECT_REJ=%d", expect_rej)) expect_rej = -1;

        #20 rst_n = 1;
        @(posedge clk);
        run_pulse = 1;
        @(posedge clk);
        run_pulse = 0;
        @(posedge clk);

        $display("BATCH_RESULT accepted=%03b rejected=%03b count=%0d first=%0d allred=%0b window=%03b",
                 accepted_mask, rejected_mask, accepted_count, first_accepted_id,
                 allred_hit, window_mask);

        if ((expect_acc >= 0) && (accepted_mask !== expect_acc[2:0])) begin
            $display("TB_FAIL batch accepted expected=%03b got=%03b",
                     expect_acc[2:0], accepted_mask);
            $finish;
        end
        if ((expect_rej >= 0) && (rejected_mask !== expect_rej[2:0])) begin
            $display("TB_FAIL batch rejected expected=%03b got=%03b",
                     expect_rej[2:0], rejected_mask);
            $finish;
        end
        $display("TB_PASS batch accepted=%03b rejected=%03b count=%0d", accepted_mask,
                 rejected_mask, accepted_count);
        $finish;
    end
endmodule
