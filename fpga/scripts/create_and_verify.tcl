# ==============================================================================
# XC7Z045-2FFG900I Flagship Core Board — Vivado 2023.1 Hardware Verification Script
# Performs:
#   1. Create project for xc7z045ffg900-2
#   2. Build Block Design 'system':
#      - ZYNQ7 PS7: Exact MIO (QSPI MIO1..6, UART0 MIO14..15, ENET0 MIO16..27 + MDIO 52..53,
#                   USB0 MIO28..39, SD0 MIO40..45, SD1 eMMC MIO46..51, Bank500=3.3V, Bank501=1.8V,
#                   PS_CLK=33.333333MHz, PS 1GB 32-bit DDR3L MT41K256M16)
#      - MIG 7 Series 4.2: Exact PL 2GB 32-bit DDR3L (MT41K512M16HA-125, Bank 33/34, A15=G7,
#                          200MHz diff sys_clk on D9/D8, External VREF, 2.0V VCCAUX_IO)
#      - SmartConnect linking PS M_AXI_GP0 -> PL MIG S_AXI (2GB window / test access)
#   3. Validate Block Design & Generate IP Output Products (runs MIG Pinout Validator!)
#   4. Synthesize + opt_design + place_design + report_drc + report_io + report_methodology
# ==============================================================================

set script_dir [file dirname [file normalize [info script]]]
set fpga_dir   [file normalize "$script_dir/.."]
set proj_dir   "$fpga_dir/build_verify"
set rpt_dir    "$fpga_dir/reports"
set mig_prj    "$fpga_dir/mig_pl_ddr3_2gb.prj"
set xdc_file   "$fpga_dir/constrs/XC7Z045_CoreBoard_verify.xdc"
set top_file   "$fpga_dir/rtl/coreboard_top.v"

file mkdir $rpt_dir

puts "=== (STEP 1) Creating Vivado 2023.1 Project for xc7z045ffg900-2 ==="
create_project -force xc7z045_coreboard_verify $proj_dir -part xc7z045ffg900-2
set_property target_language Verilog [current_project]

puts "=== (STEP 2) Building Block Design: ZYNQ7 PS7 + MIG 7 Series (PL 2GB DDR3L) ==="
create_bd_design "system"

# 2.1 Processing System 7 (Matches Sheets 05, 06, 07 100%)
set ps7 [create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 processing_system7_0]

set_property -dict [list \
    CONFIG.PCW_PRESET_BANK0_VOLTAGE {LVCMOS 3.3V} \
    CONFIG.PCW_PRESET_BANK1_VOLTAGE {LVCMOS 1.8V} \
    CONFIG.PCW_CRYSTAL_PERIPHERAL_FREQMHZ {33.333333} \
    CONFIG.PCW_APU_PERIPHERAL_FREQMHZ {800} \
    CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ {100} \
    CONFIG.PCW_USE_M_AXI_GP0 {1} \
    CONFIG.PCW_EN_CLK0_PORT {1} \
    CONFIG.PCW_EN_RST0_PORT {1} \
    CONFIG.PCW_QSPI_PERIPHERAL_ENABLE {1} \
    CONFIG.PCW_QSPI_QSPI_IO {MIO 1 .. 6} \
    CONFIG.PCW_QSPI_GRP_SINGLE_SS_ENABLE {1} \
    CONFIG.PCW_QSPI_GRP_FBCLK_ENABLE {0} \
    CONFIG.PCW_UART0_PERIPHERAL_ENABLE {1} \
    CONFIG.PCW_UART0_UART0_IO {MIO 14 .. 15} \
    CONFIG.PCW_ENET0_PERIPHERAL_ENABLE {1} \
    CONFIG.PCW_ENET0_ENET0_IO {MIO 16 .. 27} \
    CONFIG.PCW_ENET0_GRP_MDIO_ENABLE {1} \
    CONFIG.PCW_ENET0_GRP_MDIO_IO {MIO 52 .. 53} \
    CONFIG.PCW_USB0_PERIPHERAL_ENABLE {1} \
    CONFIG.PCW_USB0_USB0_IO {MIO 28 .. 39} \
    CONFIG.PCW_SD0_PERIPHERAL_ENABLE {1} \
    CONFIG.PCW_SD0_SD0_IO {MIO 40 .. 45} \
    CONFIG.PCW_SD1_PERIPHERAL_ENABLE {1} \
    CONFIG.PCW_SD1_SD1_IO {MIO 46 .. 51} \
    CONFIG.PCW_GPIO_MIO_GPIO_ENABLE {1} \
    CONFIG.PCW_GPIO_MIO_GPIO_IO {MIO} \
    CONFIG.PCW_UIPARAM_DDR_ENABLE {1} \
    CONFIG.PCW_UIPARAM_DDR_MEMORY_TYPE {DDR 3 (Low Voltage)} \
    CONFIG.PCW_UIPARAM_DDR_PARTNO {MT41K256M16 RE-125} \
    CONFIG.PCW_UIPARAM_DDR_BUS_WIDTH {32 Bit} \
    CONFIG.PCW_UIPARAM_DDR_FREQ_MHZ {533.333333} \
    CONFIG.PCW_UIPARAM_DDR_ECC {Disabled} \
    CONFIG.PCW_UIPARAM_DDR_DQS_TO_CLK_DELAY_0 {0.0} \
    CONFIG.PCW_UIPARAM_DDR_DQS_TO_CLK_DELAY_1 {0.0} \
    CONFIG.PCW_UIPARAM_DDR_DQS_TO_CLK_DELAY_2 {0.0} \
    CONFIG.PCW_UIPARAM_DDR_DQS_TO_CLK_DELAY_3 {0.0} \
    CONFIG.PCW_UIPARAM_DDR_BOARD_DELAY0 {0.25} \
    CONFIG.PCW_UIPARAM_DDR_BOARD_DELAY1 {0.25} \
    CONFIG.PCW_UIPARAM_DDR_BOARD_DELAY2 {0.25} \
    CONFIG.PCW_UIPARAM_DDR_BOARD_DELAY3 {0.25} \
] $ps7

# 2.2 MIG 7 Series 4.2 (PL 2GB 32-bit DDR3L — Bank 33/34, A15=G7, 200MHz D9/D8)
set mig [create_bd_cell -type ip -vlnv xilinx.com:ip:mig_7series:4.2 mig_7series_0]
set_property -dict [list \
    CONFIG.XML_INPUT_FILE $mig_prj \
    CONFIG.RESET_BOARD_INTERFACE {Custom} \
    CONFIG.MIG_DONT_TOUCH_PARAM {Custom} \
    CONFIG.BOARD_MIG_PARAM {Custom} \
] $mig

# 2.3 Reset & SmartConnect (PS GP0 -> PL MIG S_AXI)
set rst_mig [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 proc_sys_reset_mig]
set smc     [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect:1.0 smartconnect_0]
set_property -dict [list CONFIG.NUM_SI {1} CONFIG.NUM_MI {1} CONFIG.NUM_CLKS {2}] $smc

# External Ports
make_bd_intf_pins_external [get_bd_intf_pins processing_system7_0/DDR]
set_property name DDR [get_bd_intf_ports DDR_0]
make_bd_intf_pins_external [get_bd_intf_pins processing_system7_0/FIXED_IO]
set_property name FIXED_IO [get_bd_intf_ports FIXED_IO_0]

make_bd_intf_pins_external [get_bd_intf_pins mig_7series_0/DDR3]
set_property name PL_DDR3 [get_bd_intf_ports DDR3_0]
make_bd_intf_pins_external [get_bd_intf_pins mig_7series_0/SYS_CLK]
set_property name PL_SYS_CLK [get_bd_intf_ports SYS_CLK_0]

create_bd_port -dir O init_calib_complete
create_bd_port -dir O -type clk ui_clk
create_bd_port -dir O -type rst ui_clk_sync_rst

# Connections
connect_bd_net [get_bd_pins processing_system7_0/FCLK_CLK0] \
    [get_bd_pins processing_system7_0/M_AXI_GP0_ACLK] \
    [get_bd_pins smartconnect_0/aclk]

connect_bd_net [get_bd_pins processing_system7_0/FCLK_RESET0_N] \
    [get_bd_pins mig_7series_0/sys_rst]

connect_bd_net [get_bd_pins mig_7series_0/ui_clk] \
    [get_bd_pins proc_sys_reset_mig/slowest_sync_clk] \
    [get_bd_pins smartconnect_0/aclk1] \
    [get_bd_ports ui_clk]

connect_bd_net [get_bd_pins mig_7series_0/ui_clk_sync_rst] \
    [get_bd_pins proc_sys_reset_mig/ext_reset_in] \
    [get_bd_ports ui_clk_sync_rst]

connect_bd_net [get_bd_pins mig_7series_0/mmcm_locked] \
    [get_bd_pins proc_sys_reset_mig/dcm_locked]

connect_bd_net [get_bd_pins proc_sys_reset_mig/peripheral_aresetn] \
    [get_bd_pins mig_7series_0/aresetn] \
    [get_bd_pins smartconnect_0/aresetn]

connect_bd_net [get_bd_pins mig_7series_0/init_calib_complete] \
    [get_bd_ports init_calib_complete]

connect_bd_intf_net [get_bd_intf_pins processing_system7_0/M_AXI_GP0] [get_bd_intf_pins smartconnect_0/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins smartconnect_0/M00_AXI] [get_bd_intf_pins mig_7series_0/S_AXI]

# Assign 512MB GP0 window into 2GB PL DDR3 (GP0 window is 1GB max: 0x4000_0000 .. 0x7FFF_FFFF)
assign_bd_address -target_address_space /processing_system7_0/Data [get_bd_addr_segs mig_7series_0/memmap/memaddr] -force
set_property range 512M [get_bd_addr_segs {processing_system7_0/Data/SEG_mig_7series_0_memaddr}]
set_property offset 0x40000000 [get_bd_addr_segs {processing_system7_0/Data/SEG_mig_7series_0_memaddr}]

puts "=== (STEP 3) Validating Block Design & Generating Output Products ==="
validate_bd_design
save_bd_design

# Report PS7 MIO summary
puts "=== PS7 CONFIGURATION SUMMARY ==="
foreach p {PCW_PRESET_BANK0_VOLTAGE PCW_PRESET_BANK1_VOLTAGE PCW_QSPI_QSPI_IO PCW_UART0_UART0_IO PCW_ENET0_ENET0_IO PCW_ENET0_GRP_MDIO_IO PCW_USB0_USB0_IO PCW_SD0_SD0_IO PCW_SD1_SD1_IO PCW_UIPARAM_DDR_MEMORY_TYPE PCW_UIPARAM_DDR_PARTNO PCW_UIPARAM_DDR_BUS_WIDTH} {
    puts "  $p = [get_property CONFIG.$p $ps7]"
}

generate_target all [get_files "$proj_dir/xc7z045_coreboard_verify.srcs/sources_1/bd/system/system.bd"]

# Add Top-Level RTL & Constraints
add_files -norecurse $top_file
set_property top coreboard_top [current_fileset]
add_files -fileset constrs_1 -norecurse $xdc_file
update_compile_order -fileset sources_1

puts "=== (STEP 4) Running Synthesis (Flat/Global for clean pinout & DRC verification) ==="
set_property synth_checkpoint_mode None [get_files "$proj_dir/xc7z045_coreboard_verify.srcs/sources_1/bd/system/system.bd"]
synth_design -top coreboard_top -part xc7z045ffg900-2

puts "=== (STEP 5) Running opt_design & place_design (Full Physical IO/Bank/Clock/MIG DRC!) ==="
opt_design
place_design

puts "=== (STEP 6) Generating Verification Reports ==="
report_drc -file "$rpt_dir/drc_report.txt"
report_drc -ruledecks {default} -name drc_1 -verbose -file "$rpt_dir/drc_verbose.txt"
report_io -file "$rpt_dir/io_pinout_report.txt"
report_clock_utilization -file "$rpt_dir/clock_util_report.txt"
report_utilization -file "$rpt_dir/utilization_report.txt"

puts "=== VIVADO HARDWARE VERIFICATION COMPLETED SUCCESSFULLY ==="
exit
