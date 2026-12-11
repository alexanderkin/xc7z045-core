# 02 - 双 Type-C 与底板优先供电切换 + 调试隔离电路设计手册（KiCad 版）

> **对应 KiCad 层级原理图页**：
> - `02_Dual_TypeC_PowerMux.kicad_sch`（Type-C #2 PD 供电口 + 双路 `LM74800-Q1` 底板优先无缝切换）
> - `04_FT2232_Debug_Iso.kicad_sch`（Type-C #1 调试口 + `FT2232HQ` JTAG/UART + `SN74AXC4T774` 断电零漏电隔离）
>
> **关键设计升级**：相比单 MOSFET 理想二极管（`LM74700`，拉低 EN 后体二极管仍可能正向导通），本手册升级为 **TI `LM74800-Q1` + 共漏背靠背双 N-MOSFET**，实现**真正的底板绝对优先关断 + 15.5 V 硬件过压保护（OVP）+ 0.5 µs 防倒灌**！

---

## 一、KiCad 8/9 工程结构与绘图规范（建工程先按此配好）

1. **层级原理图结构（Hierarchical Sheets）**：
   - 顶层 `XC7Z045_CoreBoard.kicad_sch` 仅放 11 个子页方块和页间总线连接，清晰度极高；
   - 电源网络（`VBUS_SYS`、`+1.0V_INT`、`+3.3V_SYS`、`3V3_USB`、`GND` 等）使用全局电源符号，并在电源入口（`V_BB_12V`、`V_USBC_IN`、`VBUS_DBG`、`GND`）放置 KiCad **`PWR_FLAG`** 消除 ERC 假报错。
2. **网络与差分对命名规范**：
   - KiCad 自动识别 **`_P` / `_N`** 或 **`+` / `-`** 后缀为差分对，本项目全板统一使用 **`_P` / `_N`**（例如 `USB_DBG_D_P` / `USB_DBG_D_N`、`GTX109_TX0_P` / `GTX109_TX0_N`、`PHY_MDI0_P` / `PHY_MDI0_N`）。
   - 提前在 `Board Setup → Net Classes` 建好网络类：
     - `PWR_MAIN`（线宽 ≥ 1.5 mm / 大铜皮：`VBUS_SYS`、`V_BB_12V`、`V_USBC_IN`、`+1.0V_INT`）
     - `DIFF_90R`（USB 2.0 差分 `90 Ω`）
     - `DIFF_100R`（DDR3 CK/DQS、LVDS、MDI、参考时钟 `100 Ω`）
     - `GTX_100R`（16 路 GTX 专用类，独立约束）
3. **嘉立创生产插件**：推荐在 KiCad 插件管理器（PCM）安装 **`Bouni/kicad-jlcpcb-tools`** 或 **`Fabrication Toolkit`**，一键导出符合嘉立创 12 层盘中孔 + SMT 规范的 Gerber、BOM 和坐标（CPL）文件。

---

## 二、电路模块 A：Type-C #2 独立供电口（`CH224K` USB-PD 12V 诱骗）

### 2.1 设计目标
- 单核心板插在 PD 充电头时，自动握手 **`12 V / 3 A (36 W)`**，显著降低大电流压降与发热量；
- 插在普通 5 V USB 电源时自动安全回落至 **5 V** 依然可开机；
- 兼容 QC2.0/3.0 协议，板载 12 V 握手成功指示灯。

### 2.2 原理图逐脚连接表（`U_PD1`: `CH224K`, ESSOP-10）

```text
Type-C #2 (16P)
  VBUS (A4/B4/A9/B9) ---+---[ F1: 5A 自恢复/快断保险丝 ]---+---> V_USBC_IN (去往 LM74800 U_OR2)
                        |                                 |
                     [TVS1] SMBJ15A (双向/单向 15V)       +---[ R_PD1: 1.0kΩ 0603 ]---> CH224K Pin8 (VBUS)
                        |                                 |
                       GND                                +---[ R_LED: 2.2kΩ ]---[ LED_PD(绿) ]---> Pin10 (PG)

  CC1 (A5) --------------------------------------------------> CH224K Pin7 (CC1)  (内部已带5.1kΩ, 外部勿加!)
  CC2 (B5) --------------------------------------------------> CH224K Pin6 (CC2)
  DP  (A6/B6短接) -------------------------------------------> CH224K Pin4 (DP)
  DM  (A7/B7短接) -------------------------------------------> CH224K Pin5 (DM)
```

| `CH224K` 引脚 | 名称 | 精确接法（**硬件电平模式锁定 12 V**） | 注意事项 |
| :---: | :---: | :--- | :--- |
| **Pin 1** | `VDD` | 接 **`1 µF / 10V X7R (0402)`** 电容到 `GND` | 芯片内部 3.3V LDO 输出，不可对外带重负载 |
| **Pin 2** | `CFG2` | 直接接 `GND`（逻辑 `0`） | 与 Pin 3 / Pin 9 组成 **`CFG1=0, CFG2=0, CFG3=1` → 锁定 12 V** |
| **Pin 3** | `CFG3` | 经 `10 kΩ` 上拉至 **Pin 1 (`VDD`)**（逻辑 `1`） | 严禁直接拉到 5V/12V（耐压上限 3.7 V！） |
| **Pin 4 / 5** | `DP / DM` | 接 Type-C #2 的 `DP / DM` | 支持老式 QC 快充头诱骗 12 V |
| **Pin 6 / 7** | `CC2 / CC1` | 直连 Type-C #2 的 `CC2 / CC1` | **切勿再外接 5.1 kΩ 下拉电阻！** |
| **Pin 8** | `VBUS` | 经 **`1.0 kΩ`** 电阻接 `V_USBC_IN` | 官方强制串联限流保护电阻 |
| **Pin 9** | `CFG1` | 直接接 `GND`（逻辑 `0`） | 电平模式比单电阻模式更抗温漂，最稳妥 |
| **Pin 10** | `PG` | 经 `LED_PD` + `2.2 kΩ` 上拉至 `V_USBC_IN` | 开漏低有效，握手 12 V 成功即亮灯 |
| **EPAD (0)** | `GND` | 焊接至完整 `GND` 铜皮 | — |

---

## 三、电路模块 B：双路 `LM74800-Q1` 底板优先无缝切换（零倒灌 + OVP）

### 3.1 为什么必须用 `LM74800-Q1` 共漏背靠背 MOSFET？
- **通道 1（底板大功率，绝对优先）**：来自 BTB-1 的 16 个并联供电脚 `V_BB_12V`（支持 `9 V ~ 15 V`，持续电流 **6~10 A**）。
- **通道 2（Type-C PD，单板独立备用）**：来自 `CH224K` 的 `V_USBC_IN`（支持 `4.5 V ~ 15 V`，持续电流 **3 A**）。
- **硬保护指标**：
  - 底板未插时：Type-C 通道导通供电，底板通道关断且 **BTB 脚不带电**；
  - 底板插入（`V_BB_12V > 8.8 V`）时：硬件比较器立刻拉低 Type-C 通道 `EN/UVLO`，`LM74800-Q1` 的 `HGATE` 彻底关断背靠背 MOSFET，**即使 Type-C 电压比底板高 0.3 V 也不会倒灌或抢电**；
  - 两路均内置 **`15.4 V` 过压保护（OVP）**，万一接错 20 V PD 或 24 V 工业电源直接硬件切断，保住昂贵的 `XC7Z045`！

### 3.2 核心拓扑示意图（共漏背靠背 Common-Drain）

```text
==================== 通道 1: 底板大功率 (绝对优先, 10A) ====================
                                 Q1 (理想二极管FET)     Q2 (负载开关FET)
V_BB_12V ---+---[TVS2:SMBJ15A]--- S1 [AON7408] D1 === D2 [AON7408] S2 ---+---> VBUS_SYS
            |                          ^      MID1 (C/VS)      ^         |       |
            +---> U_OR1 Pin2(A)/3(VSNS)|                       |         |    [C_BULK1: 470µF/25V 固态]
            |                   Pin1(DGATE)               Pin8(HGATE)    |    [C_BULK2: 470µF/25V 固态]
            |                   Pin12(C)/10(VS) <-- MID1                 |    [C_HF: 10µF + 0.1µF]
            |                   Pin9(OUT) <------------------------------+       |
            |                                                                   GND
            +---[ D_Z1: BZX84C7V5 (7.5V稳压管阴极朝V_BB) ]---+
                                                             |
                                                   [ R_Z1: 10kΩ ]
                                                             |
                                                             +---> Q_PRI (BSS138 栅极, 另并100kΩ到GND + 5.1V稳压管保护)
                                                             |     Q_PRI 漏极 ---> 直接拉低 U_OR2 的 Pin6 (EN/UVLO) !
                                                             |     Q_PRI 源极 ---> GND

==================== 通道 2: Type-C PD (单板独立, 3A) =====================
                                 Q3 (理想二极管FET)     Q4 (负载开关FET)
V_USBC_IN --+-------------------- S3 [AON7408] D3 === D4 [AON7408] S4 ---+---> VBUS_SYS (与通道1合流)
            |                          ^      MID2 (C/VS)      ^
            +---> U_OR2 Pin2(A)/3(VSNS)|                       |
                                Pin1(DGATE)               Pin8(HGATE)
                                Pin12(C)/10(VS) <-- MID2
                                Pin9(OUT) <------------------------------+
```

### 3.3 两颗 `LM74800-Q1`（WSON-12 `DRR` 封装）精确逐脚参数表

| `LM74800-Q1` 引脚 | 名称 | **`U_OR1`（底板 12V 通道）精确接法** | **`U_OR2`（Type-C PD 通道）精确接法** |
| :---: | :---: | :--- | :--- |
| **Pin 1** | `DGATE` | 经 `10 Ω (0402)` 接 `Q1` 栅极 | 经 `10 Ω (0402)` 接 `Q3` 栅极 |
| **Pin 2** | `A` | 接 `V_BB_12V`（`Q1` 源极） | 接 `V_USBC_IN`（`Q3` 源极） |
| **Pin 3** | `VSNS` | 接 `V_BB_12V` | 接 `V_USBC_IN` |
| **Pin 4** | `SW` | 接 `OV` 分压电阻上端（`R_OV1_T`） | 接 `OV` 分压电阻上端（`R_OV2_T`） |
| **Pin 5** | `OV` | `R_OV1_T = 115 kΩ (1%)` 接 `SW`，`R_OV1_B = 10.0 kΩ (1%)` 到地 → **15.38 V 过压切断** | 同左：`115 kΩ / 10.0 kΩ` → **15.38 V 过压切断**（防止 20V PD 误入！） |
| **Pin 6** | `EN/UVLO` | `R_UV1_T = 100 kΩ (1%)` 接 `V_BB_12V`，`R_UV1_B = 17.4 kΩ (1%)` 到地 → **8.37 V 欠压解锁** | `R_UV2_T = 100 kΩ (1%)` 接 `V_USBC_IN`，`R_UV2_B = 39.2 kΩ (1%)` 到地 → **4.40 V 解锁（兼容 5V）**；**同时接 `Q_PRI (BSS138)` 漏极实现底板优先强制关断！** |
| **Pin 7** | `GND` | 接 `GND` | 接 `GND` |
| **Pin 8** | `HGATE` | 经 `10 Ω (0402)` 接 `Q2` 栅极；`Q2` 栅源间预留 `10 nF` 软启动电容位（防浪涌冲击） | 经 `10 Ω (0402)` 接 `Q4` 栅极；同样预留 `10 nF` 软启动电容位 |
| **Pin 9** | `OUT` | 接 `VBUS_SYS`（`Q2` 源极） | 接 `VBUS_SYS`（`Q4` 源极） |
| **Pin 10** | `VS` | 接 `MID1`（`Q1`/`Q2` 公共漏极） | 接 `MID2`（`Q3`/`Q4` 公共漏极） |
| **Pin 11** | `CAP` | 跨接 **`100 nF / 25V X7R (0603)`** 至 Pin 10 (`VS`) | 跨接 **`100 nF / 25V X7R (0603)`** 至 Pin 10 (`VS`) |
| **Pin 12** | `C` | 接 `MID1`（`Q1`/`Q2` 公共漏极） | 接 `MID2`（`Q3`/`Q4` 公共漏极） |
| **EPAD (13)** | `RTN` | 接 `GND` | 接 `GND` |

- **MOSFET 选型建议（`Q1 ~ Q4` 共 4 颗同料号）**：**`AON7408`** 或 **`CSD18532Q5B`** 或国产平替 **`RU30L30M` / `AP4435` 对应 N-MOS（30 V ~ 40 V，≥ 30 A，$R_{DS(on)} \le 5\text{ m}\Omega$，DFN-5×6）**。在 10 A 满载下两颗串联总压降仅 `~80 mV`，单颗温升可忽略不计！
- **母线防跌压储能**：`VBUS_SYS` 必须放置 **2 颗 `470 µF / 25 V` 低 ESR 贴片高分子固态电容（如 8×10 mm 或 10×10 mm 铝聚合物固态）**，保障底板插拔热切换瞬间母线平滑不触发 Zynq 掉电复位。

---

## 四、电路模块 C：Type-C #1 调试口（`FT2232HQ` + 断电零漏电隔离）

### 4.1 架构亮点（彻底消灭“串口漏电/拔电掉串口”顽疾）
1. **电源域严格隔离**：`FT2232HQ`（QFN-64）及其 EEPROM `93LC56BT-I/OT`（SOT-23-6）全部由 Type-C #1 的 `VBUS_DBG (5V)` 经独立 LDO **`ME6211C33M5G`** 生成 **`3V3_USB`** 供电，**与核心板主电源完全物理断开！**
2. **信号域双电源高阻隔离**：使用 **2 颗 TI `SN74AXC4T774RSVR`（UQFN-16 或 TSSOP-16，4 通道双电源缓冲器，支持 `Ioff` 局部断电隔离！）**：
   - A 侧电源 `VCCA = 3V3_USB`（接 `FT2232HQ`）
   - B 侧电源 `VCCB = +3.3V_SYS`（接 `XC7Z045` Bank 0 & Bank 500）
   - **当核心板断电时（`VCCB = 0V`）**，所有 B 侧引脚自动进入高阻态，**零微安漏电进入 Zynq**，电脑端设备管理器中的 JTAG 和 COM 口纹丝不动！

### 4.2 Type-C #1 与 `FT2232HQ` 关键连接清单
1. **Type-C #1（16-Pin USB 2.0 座）**：
   - `CC1 (A5)` 经 **`5.1 kΩ 1%`** 到 `GND`；`CC2 (B5)` 经 **`5.1 kΩ 1%`** 到 `GND`（**务必各自独立一颗 5.1 kΩ**，才能识别 C-to-C 线！）；
   - `DP / DM` 经共模电感 **`DLW21HN900SQ2L`** 和 ESD **`USBLC6-2SC6`** 走 `90 Ω` 差分线至 `FT2232HQ` 的 `USBDM (Pin 7)` / `USBDP (Pin 8)`；
   - `VBUS` 经 `500 mA` 自恢复保险丝 + 磁珠 → `ME6211C33M5G` → `3V3_USB`。
2. **`FT2232HQ` 核心外围**：
   - **12 MHz 无源晶振**（`3225` 4脚封装，配两颗 `18 pF / 22 pF` 负载电容）接 `OSCI (Pin 2)` / `OSCO (Pin 3)`；
   - `VPLL (Pin 4)` 与 `VPHY (Pin 9)` 各自经 `600Ω@100MHz` 磁珠 + `4.7 µF + 0.1 µF` 接 `3V3_USB`；
   - `VREGIN (Pin 50)` 接 `3V3_USB`，片内 1.8V 稳压输出 `VREGOUT (Pin 49)` 接 `3.3 µF + 0.1 µF` 并连至所有 `VCORE (Pin 12/37/64)`；
   - `REF (Pin 6)` 经 **`12.0 kΩ 1%`** 电阻接地；`RESET# (Pin 14)` 经 `10 kΩ` 上拉至 `3V3_USB` 并接 `0.1 µF` 到地。
3. **`93LC56BT-I/OT`（SOT-23-6）精确连线**（Vivado 原生 `program_ftdi` 唯一推荐容量）：
   - `Pin 1 (CS)` → `FT2232HQ Pin 63 (EECS)`（经 `10 kΩ` 上拉 `3V3_USB`）
   - `Pin 2 (VSS)` → `GND`
   - `Pin 3 (DI)` → 直接接 `FT2232HQ Pin 61 (EEDATA)`
   - `Pin 4 (CLK)` → `FT2232HQ Pin 62 (EECLK)`
   - `Pin 5 (DO)` → 经 **`2.2 kΩ`** 电阻接 `FT2232HQ Pin 61 (EEDATA)`（`EEDATA` 经 `10 kΩ` 上拉 `3V3_USB`）
   - `Pin 6 (VCC)` → `3V3_USB`（加 `0.1 µF` 去耦）

### 4.3 `SN74AXC4T774` 双电源隔离通道分配表

| 器件 | 通道 | 方向 (`DIR`) | A 侧（`3V3_USB` / `FT2232HQ`） | B 侧（`+3.3V_SYS` / `XC7Z045`） | 串阻与说明 |
| :--- | :---: | :---: | :--- | :--- | :--- |
| **`U_ISO1`**<br>(JTAG 专用) | CH1 | `A → B` (`DIR1=H`) | `ADBUS0` (Pin 16, `TCK`) | `FPGA_TCK` (Bank 0) | B 侧串 `22 Ω` |
| | CH2 | `A → B` (`DIR2=H`) | `ADBUS1` (Pin 17, `TDI`) | `FPGA_TDI` (Bank 0) | B 侧串 `22 Ω` |
| | CH3 | `A → B` (`DIR3=H`) | `ADBUS3` (Pin 19, `TMS`) | `FPGA_TMS` (Bank 0) | B 侧串 `22 Ω` |
| | CH4 | `B → A` (`DIR4=L`) | `ADBUS2` (Pin 18, `TDO`) | `FPGA_TDO` (Bank 0) | 反向通道！注意 `DIR4` 接地 |
| **`U_ISO2`**<br>(UART + 复位) | CH1 | `A → B` (`DIR1=H`) | `BDBUS0` (Pin 38, `TXD`) | `PS_UART_RXD` (Bank 500 `MIO14`) | B 侧串 `33 Ω` |
| | CH2 | `B → A` (`DIR2=L`) | `BDBUS1` (Pin 39, `RXD`) | `PS_UART_TXD` (Bank 500 `MIO15`) | 反向通道！`DIR2` 接地 |
| | CH3 | `A → B` (`DIR3=H`) | `ACBUS0` (可选软复位) | 悬空 / 预留 `PS_SRST_B` 0Ω位 | 默认 NC |
| | CH4 | 备用 | 接地防浮空 | 悬空 | `OE#` 两颗均接 `GND`（常使能，靠 `Ioff` 自动断电隔离） |

> [!TIP]
> **首次拿到板子后的 `FT2232HQ` 一键初始化**：插上 Type-C #1 到电脑，在 Vivado TCL 控制台执行官方内置命令即可免驱变身正宗 Xilinx JTAG + UART 下载器：
> ```tcl
> program_ftdi -write -ftdi FT2232H -serial 70450001 -vendor "CustomSoM" -board "XC7Z045_FFG900" -desc "Zynq7045 JTAG UART"
> ```

---

## 五、本模块立创商城核心物料速查表

| 位号 | 推荐料号 | 封装 | 用量 | 关键说明 |
| :--- | :--- | :--- | :---: | :--- |
| `U_PD1` | **`CH224K`** | ESSOP-10 | 1 | 电平模式 `0-0-1` 锁定 12 V PD |
| `U_OR1, U_OR2` | **`LM74800QDRRRQ1`** | WSON-12 | 2 | 理想二极管 + 负载开关 + 15.4V OVP |
| `Q1 ~ Q4` | **`AON7408`** / **`CSD18532Q5B`** | DFN-5×6 | 4 | 30V+ 低内阻 N-MOSFET（< 5 mΩ） |
| `Q_PRI` | **`BSS138`** | SOT-23 | 1 | 配合 `BZX84C7V5` 实现底板优先关断 |
| `U_DBG` | **`FT2232HQ`** | QFN-64 | 1 | 通道 A = JTAG，通道 B = UART |
| `U_EE` | **`93LC56BT-I/OT`** | SOT-23-6 | 1 | 2K-bit EEPROM（16-bit 组织） |
| `U_ISO1, U_ISO2` | **`SN74AXC4T774RSVR`** | UQFN-16 | 2 | 双电源 `Ioff` 断电零漏电隔离 |
| `U_LDO_USB` | **`ME6211C33M5G`** | SOT-23-5 | 1 | 独立生成 `3V3_USB` |
| `J_USBC1, J_USBC2` | **16-Pin USB 2.0 Type-C 母座** | SMD | 2 | 建议板边并排布置，丝印醒目标注 `DBG` / `PWR(PD 12V)` |
