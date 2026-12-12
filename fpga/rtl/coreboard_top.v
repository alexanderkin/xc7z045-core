`timescale 1ns / 1ps
// ============================================================================
// XC7Z045-2FFG900I Flagship Core Board — Top-Level Hardware Verification Wrapper
// Instantiates Zynq PS7 (Bank 500/501/502) + MIG 7 Series 2GB DDR3L (Bank 33/34)
// + 1 heartbeat/status test pin per PL User Bank (35, 9, 10, 11, 12, 13)
// ============================================================================
module coreboard_top (
    // Zynq PS7 Fixed IO & PS 1GB DDR3L (Bank 500, 501, 502)
    inout  [14:0] DDR_addr,
    inout  [2:0]  DDR_ba,
    inout         DDR_cas_n,
    inout         DDR_ck_n,
    inout         DDR_ck_p,
    inout         DDR_cke,
    inout         DDR_cs_n,
    inout  [3:0]  DDR_dm,
    inout  [31:0] DDR_dq,
    inout  [3:0]  DDR_dqs_n,
    inout  [3:0]  DDR_dqs_p,
    inout         DDR_odt,
    inout         DDR_ras_n,
    inout         DDR_reset_n,
    inout         DDR_we_n,
    inout         FIXED_IO_ddr_vrn,
    inout         FIXED_IO_ddr_vrp,
    inout  [53:0] FIXED_IO_mio,
    inout         FIXED_IO_ps_clk,
    inout         FIXED_IO_ps_porb,
    inout         FIXED_IO_ps_srstb,

    // PL 2GB 32-bit DDR3L (Bank 33/34, 2x MT41K512M16HA-125, A15=G7)
    output [15:0] PL_DDR3_addr,
    output [2:0]  PL_DDR3_ba,
    output        PL_DDR3_cas_n,
    output [0:0]  PL_DDR3_ck_n,
    output [0:0]  PL_DDR3_ck_p,
    output [0:0]  PL_DDR3_cke,
    output [0:0]  PL_DDR3_cs_n,
    output [3:0]  PL_DDR3_dm,
    inout  [31:0] PL_DDR3_dq,
    inout  [3:0]  PL_DDR3_dqs_n,
    inout  [3:0]  PL_DDR3_dqs_p,
    output [0:0]  PL_DDR3_odt,
    output        PL_DDR3_ras_n,
    output        PL_DDR3_reset_n,
    output        PL_DDR3_we_n,

    // 200MHz LVDS Diff Osc -> Bank 34 MRCC (D9/D8)
    input         PL_SYS_CLK_clk_n,
    input         PL_SYS_CLK_clk_p,

    // 1 Status / Heartbeat IO per PL User Bank (VCCO & DRC Check)
    output        pl_hb_b35,
    output        pl_hb_b9,
    output        pl_hb_b10,
    output        pl_hb_b11,
    output        pl_hb_b12,
    output        pl_hb_b13
);

    wire mig_init_calib_complete;
    wire mig_ui_clk;
    wire mig_ui_clk_sync_rst;

    reg [26:0] hb_cnt = 27'd0;
    always @(posedge mig_ui_clk) begin
        if (mig_ui_clk_sync_rst)
            hb_cnt <= 27'd0;
        else
            hb_cnt <= hb_cnt + 27'd1;
    end

    assign pl_hb_b35 = mig_init_calib_complete;
    assign pl_hb_b9  = hb_cnt[26];
    assign pl_hb_b10 = hb_cnt[25];
    assign pl_hb_b11 = hb_cnt[24];
    assign pl_hb_b12 = hb_cnt[23];
    assign pl_hb_b13 = hb_cnt[22];

    system u_system (
        .DDR_addr                (DDR_addr),
        .DDR_ba                  (DDR_ba),
        .DDR_cas_n               (DDR_cas_n),
        .DDR_ck_n                (DDR_ck_n),
        .DDR_ck_p                (DDR_ck_p),
        .DDR_cke                 (DDR_cke),
        .DDR_cs_n                (DDR_cs_n),
        .DDR_dm                  (DDR_dm),
        .DDR_dq                  (DDR_dq),
        .DDR_dqs_n               (DDR_dqs_n),
        .DDR_dqs_p               (DDR_dqs_p),
        .DDR_odt                 (DDR_odt),
        .DDR_ras_n               (DDR_ras_n),
        .DDR_reset_n             (DDR_reset_n),
        .DDR_we_n                (DDR_we_n),
        .FIXED_IO_ddr_vrn        (FIXED_IO_ddr_vrn),
        .FIXED_IO_ddr_vrp        (FIXED_IO_ddr_vrp),
        .FIXED_IO_mio            (FIXED_IO_mio),
        .FIXED_IO_ps_clk         (FIXED_IO_ps_clk),
        .FIXED_IO_ps_porb        (FIXED_IO_ps_porb),
        .FIXED_IO_ps_srstb       (FIXED_IO_ps_srstb),
        .PL_DDR3_addr            (PL_DDR3_addr),
        .PL_DDR3_ba              (PL_DDR3_ba),
        .PL_DDR3_cas_n           (PL_DDR3_cas_n),
        .PL_DDR3_ck_n            (PL_DDR3_ck_n),
        .PL_DDR3_ck_p            (PL_DDR3_ck_p),
        .PL_DDR3_cke             (PL_DDR3_cke),
        .PL_DDR3_cs_n            (PL_DDR3_cs_n),
        .PL_DDR3_dm              (PL_DDR3_dm),
        .PL_DDR3_dq              (PL_DDR3_dq),
        .PL_DDR3_dqs_n           (PL_DDR3_dqs_n),
        .PL_DDR3_dqs_p           (PL_DDR3_dqs_p),
        .PL_DDR3_odt             (PL_DDR3_odt),
        .PL_DDR3_ras_n           (PL_DDR3_ras_n),
        .PL_DDR3_reset_n         (PL_DDR3_reset_n),
        .PL_DDR3_we_n            (PL_DDR3_we_n),
        .PL_SYS_CLK_clk_n        (PL_SYS_CLK_clk_n),
        .PL_SYS_CLK_clk_p        (PL_SYS_CLK_clk_p),
        .init_calib_complete     (mig_init_calib_complete),
        .ui_clk                  (mig_ui_clk),
        .ui_clk_sync_rst         (mig_ui_clk_sync_rst)
    );

endmodule
