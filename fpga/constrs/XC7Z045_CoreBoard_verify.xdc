# ==============================================================================
# XC7Z045-2FFG900I Flagship Core Board — Board-Level Hardware Verification XDC
# Matches KiCad 10 Schematic V1.0 (hardware/XC7Z045_CoreBoard.kicad_sch)
# ==============================================================================

# 1. Bank 0 Configuration Voltage & CFGBVS (Sheet 05: VCCO_0=+3.3V_SYS, CFGBVS_0(V9)=+3.3V_SYS)
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]

# 2. Bitstream & SPI Configuration Options (32MB W25Q256JVEIQ QSPI x4)
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]

# 3. PL DDR3L Bank 33/34 System Clock & External VREF
#    - 200MHz LVDS AC-Coupled + 1k/1k 0.675V Bias -> D9/D8 (MRCC_34, DIFF_SSTL135)
#    - External VREF (PL_VTTREF = 0.675V) wired to J6, C3 (Bank 33) and C8, K7 (Bank 34)
#    - MIG InternalVref=0 enforces true external VREF checks during place_design & report_drc!

# 4. User IO Bank Smoke-Test Pins (1 test pin per user bank to verify VCCO/IOSTANDARD compatibility)
#    - Bank 35 HP (1.8V): B35_L1_P = L15
#    - Bank 9  HR (3.3V): B9_L6_P  = Y20
#    - Bank 10 HR (3.3V): B10_L1_P = AK13
#    - Bank 11 HR (3.3V): B11_L1_P = AJ25
#    - Bank 12 HR (VADJ default 3.3V): B12_L1_P = Y30
#    - Bank 13 HR (VADJ default 3.3V): B13_L1_P = P30
set_property -dict { PACKAGE_PIN L15  IOSTANDARD LVCMOS18 } [get_ports { pl_hb_b35 }]
set_property -dict { PACKAGE_PIN Y20  IOSTANDARD LVCMOS33 } [get_ports { pl_hb_b9  }]
set_property -dict { PACKAGE_PIN AK13 IOSTANDARD LVCMOS33 } [get_ports { pl_hb_b10 }]
set_property -dict { PACKAGE_PIN AJ25 IOSTANDARD LVCMOS33 } [get_ports { pl_hb_b11 }]
set_property -dict { PACKAGE_PIN Y30  IOSTANDARD LVCMOS33 } [get_ports { pl_hb_b12 }]
set_property -dict { PACKAGE_PIN P30  IOSTANDARD LVCMOS33 } [get_ports { pl_hb_b13 }]
