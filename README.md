# XC7Z045-2FFG900I 独立运行旗舰核心板（KiCad 硬件工程）

基于 **Xilinx `XC7Z045-2FFG900I`** 设计的满血独立运行核心板（SoM）：支持**单板插 Type-C 独立运行与调试**，插接底板后由**底板 12 V 大功率自动优先接管**，并通过 **4 × `FX10A-144`（576 Pin）** 高速 BTB 连接器将芯片余量高速资源 100% 满血引出。

## 核心硬件规格
- **主控**：`XC7Z045-2FFG900I`（双核 Cortex-A9 + 350K LC + 900 DSP + 19.1 Mb BRAM + 16 路 12.5 Gbps GTX）
- **内存**：PS 端 **1 GB 32-bit DDR3L**（2×`MT41K256M16`）+ PL 端 **2 GB 32-bit DDR3L**（2×`MT41K512M16`，占 Bank 33/34）
- **存储**：**8 GB eMMC 5.1**（`KLM8G1GETF`，SD1）+ **32 MB QSPI Flash**（`W25Q256JVEIQ`，保障 BootROM 稳定冷启动）
- **千兆以太网**：板载 **`YT8521SC`** 千兆 PHY（Bank 501 RGMII 1.8V），4 对 `MDI` 差分线经 BTB 引出至底板 RJ45
- **双 Type-C 与供电切换**：
  - Type-C #1（调试口）：`FT2232HQ`（JTAG + UART）+ `93LC56BT` + 双 `SN74AXC4T774` 断电零漏电隔离
  - Type-C #2（供电口）：`CH224K`（PD 12V/3A，向下兼容 5V）
  - 双路电源仲裁：双 `LM74800-Q1` + 4×`CSD18532Q5B` 背靠背 MOSFET，底板 12V（24 脚 `FX10A` 实标 7.2 A / 86.4 W，MOSFET 通路支持 10 A+）绝对优先 Make-Before-Break 接管 + 14.15 V OVP（严守 `TPS53355` 15 V 上限）+ `47 nF` 软启控流（1.4 A）+ 零倒灌
- **8 轨官方合规高性价比电源树（总 BOM ~¥79）**：`TPS53355` (30A 核电) + `SY8388ARHC`×3 (8A, `ILMT=GND`) + `TPS62130ARGTR`×3 (`+2.0V VCCAUX_IO` & GTX 低噪 π 滤波轨，`MPZ2012S300AT000` ≤10 mΩ + 0.1% 反馈满足 `DS191` ±2.5%) + `TPS51200`×2 + `TPS70933DBVR` (30V 常开辅电, `EN=NC`) + 严格 PG 硬件链式上电时序
- **扩展引出**：**4 × `FX10A-144`（576 Pin）** 引出完整 Bank 35 HP (50 IO, 1.8V) + Bank 9~13 HR (212 IO, 含 VADJ) + 全部 16 路 GTX + PHY MDI + PS USB0/SD0/I2C + 底板 12V × 24 脚（7.2 A / 86.4 W）
- **EDA 与 PCB**：**KiCad 10** + **12 层沉金盘中孔（VIPPO）**

## 文档目录导航
- [XC7Z045_FFG900I核心板立项文档.md](XC7Z045_FFG900I核心板立项文档.md) — 项目定位、UG865 资源总览与总体架构
- [docs/00-项目完整实施流程与里程碑.md](docs/00-项目完整实施流程与里程碑.md) — Stage 0 ~ Stage 6 全流程路线图与验收门槛
- [docs/01-硬件架构与电源BOM设计.md](docs/01-硬件架构与电源BOM设计.md) — Phase 0 系统架构与 12 层 VIPPO 叠层总纲
- [docs/02-双TypeC与底板优先供电切换电路设计.md](docs/02-双TypeC与底板优先供电切换电路设计.md) — KiCad 规范、`CH224K` + 双 `LM74800-Q1` + `FT2232HQ` 隔离逐脚设计
- [docs/03-XC7Z045核心电源树与PG链式上电时序设计.md](docs/03-XC7Z045核心电源树与PG链式上电时序设计.md) — 8 轨高性价比电源树、精确 1% 反馈电阻与 PG 级联时序
- [docs/04-PS外设(QSPI_eMMC_PHY_PSDDR)与启动配置设计手册.md](docs/04-PS外设(QSPI_eMMC_PHY_PSDDR)与启动配置设计手册.md) — Bank 0/500/501/502 实测球号、QSPI/eMMC、YT8521SC 与 PS 1GB DDR3L
- [docs/05-PL_2GB_DDR3引脚与4x144P_BTB规划手册.md](docs/05-PL_2GB_DDR3引脚与4x144P_BTB规划手册.md) — Bank 33/34 PL 2GB DDR3L MIG 候选引脚表、16 路 GTX 校准、4×`FX10A-144` 分配与最终 BOM（~¥1,901）
- [docs/06-官方数据手册合规性审查报告.md](docs/06-官方数据手册合规性审查报告.md) — 全板官方 Datasheet 与 `xc7z045ffg900pkg.txt` 逐项合规审查结论、11 项架构级修复及 **7 轮零信任对抗闭环审查记录**
- [docs/07-核心板硬件配置与对外资源总表.md](docs/07-核心板硬件配置与对外资源总表.md) — 核心板完整硬件配置规格、电源树、启动拨码真值表、4 × `FX10A-144`（576 Pin）对外资源总表与底板开发指南

## 目录结构与当前状态
- `hardware/` — **KiCad 10 原理图与封装库已通过 7 轮零信任对抗审查 & Pre-PCB 终审（ERC 0 错误 / 0 警告，全板电压域/引脚耐压自动审计 0 错误 / 0 警告，531 器件 0 封装/焊盘失配、0 短路、全标准可采购 SMD 封装，4×`FX10A-144` 170 差分对 100% 同排相邻）**：含根页 + 12 张模块化子图（`XC7Z045_CoreBoard.kicad_pro`）、69 器件符号库（含 900 球 19 单元 `XC7Z045-2FFG900I`）、14 个精准封装库、BOM 清单与 13 页 PDF 预览
- `fpga/` — **Vivado 2023.1 硬件硬校验已通过（`xc7z045ffg900-2` 0 Error / 0 Critical Warning）**：含 PL 2 GB DDR3L `MIG 7 Series 4.2` 配置（`MT41K512M16HA-125`, `A15=G7`, `200 MHz D9/D8`, 800 MHz / 1600 MT/s）、Zynq PS7 全外设一键建工程脚本（`fpga/scripts/create_and_verify.tcl`）、顶层约束与实测 DRC/IO 报告
- `reference/` — 外部参考原理图与官方 Datasheet（含 `xc7z045ffg900pkg.txt` 等 13 份官方资料）
