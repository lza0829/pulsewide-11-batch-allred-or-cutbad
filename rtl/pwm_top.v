`include "pwm_params.vh"
// 合装顶层：周期 + 占空 + 死区 + 边沿 + 四只空钩
module pwm_top (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       enable,
    input  wire       load_pulse,
    input  wire [7:0] period_cfg,
    input  wire [7:0] duty_cfg,
    input  wire [3:0] dead_cfg,
    input  wire       fault_pulse,
    input  wire       clear_fault,
    output wire       pwm_p,
    output wire       pwm_n,
    output wire [7:0] count_out,
    output wire       wrap_out,
    output wire [7:0] rise_count,
    output wire       sticky,
    output wire       a_seen,
    output wire       b_seen,
    output wire [3:0] accepted_id,
    output wire       batch_reject,
    output wire [2:0] batch_accepted_mask,
    output wire [2:0] batch_rejected_mask,
    output wire [1:0] batch_accepted_count,
    output wire       batch_allred_hit,
    output wire [3:0] batch_first_id
);
    wire [7:0] period_live;
    wire [7:0] duty_live;
    wire [7:0] count;
    wire       wrap;
    wire       raw_high;
    wire       out_high;
    wire       out_low;

    mid_reload u_mid (
        .clk(clk), .rst_n(rst_n), .load_pulse(load_pulse),
        .period_in(period_cfg), .duty_in(duty_cfg),
        .period_live(period_live), .duty_live(duty_live)
    );

    period_counter u_cnt (
        .clk(clk), .rst_n(rst_n), .enable(enable),
        .period(period_live), .count(count), .wrap(wrap)
    );

    duty_compare u_duty (
        .count(count), .duty(duty_live), .high(raw_high)
    );

    deadtime_insert u_dead (
        .clk(clk), .rst_n(rst_n), .raw_high(raw_high),
        .dead(dead_cfg), .out_high(out_high), .out_low(out_low)
    );

    pwm_shaper u_shape (
        .hi(out_high), .lo(out_low), .pwm_p(pwm_p), .pwm_n(pwm_n)
    );

    edge_stamp u_edge (
        .clk(clk), .rst_n(rst_n), .sample(pwm_p), .rise_count(rise_count)
    );

    fault_sticky u_fault (
        .clk(clk), .rst_n(rst_n), .fault_pulse(fault_pulse),
        .clear(clear_fault), .sticky(sticky)
    );

    dual_channel u_dual (
        .clk(clk), .rst_n(rst_n), .a_high(pwm_p), .b_high(pwm_n),
        .a_seen(a_seen), .b_seen(b_seen)
    );

    batch_pack u_batch (
        .clk(clk), .rst_n(rst_n), .run_pulse(load_pulse),
        .slot_used(3'b001),
        .job_id0(4'd1), .job_id1(4'd0), .job_id2(4'd0),
        .job_period0(period_live), .job_period1(8'd0), .job_period2(8'd0),
        .accepted_mask(batch_accepted_mask), .rejected_mask(batch_rejected_mask),
        .accepted_count(batch_accepted_count), .rejected_count(),
        .allred_hit(batch_allred_hit), .first_accepted_id(batch_first_id),
        .window_mask()
    );
    assign accepted_id = batch_first_id;
    // 名册上有作业被移出即视为本轮合装被拒。
    assign batch_reject = |batch_rejected_mask;

    assign count_out = count;
    assign wrap_out = wrap;
endmodule
