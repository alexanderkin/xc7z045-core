# 04 - PS 外设（Bank 0 / QSPI / 8GB eMMC / 千兆 PHY / PS 1GB DDR3L）设计手册（KiCad 版）

> **对应 KiCad 层级原理图页**：
> - `05_PS_MIO_QSPI_eMMC.kicad_sch`（Bank 0 + Bank 500/501 + `W25Q256` + `8GB eMMC` + 启动拨码）
> - `06_Gigabit_PHY.kicad_sch`（板载 `YT8521SC` 千兆 PHY，4 对 MDI 引出至 BTB）
> - `07_PS_DDR3_1GB.kicad_sch`（Bank 502 + 双片 `MT41K256M16` 32-bit 1 GB DDR3L）
>
> **验证来源**：本手册全部 `XC7Z045-FFG900` 球号（Bank 0 / Bank 500 / Bank 501 / Bank 502 共 150+ 球）均已通过脚本与 Xilinx 官方封装引脚表 **`xc7z045ffg900pkg.txt`** 逐一程序化核验（**0 错误**），并对照 `W25Q256JV_RevG.pdf`、`KLM8G1GETF-B041`、正点原子 **`Z100 (FFG900)`** 及 **`ZYNQ7020`** 完成审查，**无需等待 Vivado 即可直接在 KiCad 完成绘图！**

---

## 一、Bank 0 配置与 JTAG / XADC / 时钟引脚清单（`FFG900`）

| 信号名 | `FFG900` 球号 | 精确电路接法 | 说明 |
| :--- | :---: | :--- | :--- |
| `VCCO_0` | `Y13, Y15` | 接 `+3.3V_SYS`（配 `47 µF + 0.1 µF`） | Bank 0 供电 3.3 V |
| `CFGBVS_0` | `V9` | 直接接 `+3.3V_SYS` | 声明 Bank 0 为 3.3 V 模式 |
| `INIT_B_0` / `PROGRAM_B_0` | `W9` / `Y9` | 各经 **`4.7 kΩ`** 上拉至 `+3.3V_SYS` | — |
| `DONE_0` | `AA9` | 按 `UG470 Fig 2-4` 直接 **`330 Ω`** 上拉至 `+3.3V_SYS`，再经 **`Q501 (BSS138)`** 高电平驱动绿色 LED `D501`（严禁将 LED 直接串接在 `DONE_0` 上拉通路！） | FPGA 加载完成指示灯 |
| `TCK / TMS / TDI / TDO` | `Y12 / V10 / P10 / Y10` | 接 `02` 号手册的 `U_ISO1 (SN74AXC4T774)` B 侧 | 单口 Type-C #1 隔离 JTAG |
| `VCCPLL` | `N18` | 经 **`100 Ω @ 2A`** 磁珠接 `+1.8V_AUX`（配 `10 µF + 470 nF`） | PS/PL 内部锁相环滤波 |
| `VCCADC_0` / `GNDADC_0` | `P15` / `P14` | 分别经 `BLM18SG121TN1` 磁珠接 `+1.8V_AUX` 和 `GND`（配 `0.1 µF + 470 nF`） | 片内 XADC 供电与模拟地 |
| `VREFP_0` / `VREFN_0` | `T15` / `R14` | 均接至 `GNDADC` 模拟地（使用片内高精度基准） | 省去外部精密基准芯片 |
| `VP_0` / `VN_0` | `R15` / `T14` | 走差分对引出至 BTB-3（可测外部模拟量） | 片内 12-bit 1 MSPS XADC 通道 |
| `RSVDVCC1/2/3` / `RSVDGND` | `U9, T9, R9` / `AA12` | 前三脚接 `+3.3V_SYS`，`AA12` 接 `GND` | 官方保留引脚固定接法 |
| `VCCBATT_0` | `P9` | 接 `GND`（不使用 AES 密钥电池备份） | 省成本 |

---

## 二、Bank 500/501 MIO 全分配表（QSPI + 8GB eMMC + 千兆 PHY + 串口 + 启动拨码）

### 2.1 Bank 500（`VCCO_MIO0 = B23, E24, F21` 接 **`+3.3V_SYS`**）
- **PS 主时钟**：`PS_CLK_500 (A22)` ← **`33.3333 MHz` 3.3 V 有源晶振**（2520/3225，串 `33 Ω` 阻尼电阻）。
- **上电复位**：`PS_POR_B_500 (D21)` ← `03` 号手册 `HX811T` 复位输出。
- **启动与电压 Bootstrap 配置电阻（全部必须用 `20 kΩ` 弱上下拉，严禁 0 Ω 直连！）**：
  - `MIO2 (F23)`：`20 kΩ` 下拉 GND → 级联 JTAG 模式
  - `MIO3 (C23)`：`20 kΩ` 下拉 GND → 启用 JTAG / QSPI / SD 启动选择
  - `MIO6 (D24)`：`20 kΩ` 下拉 GND → 使能 PS PLL
  - `MIO7 (B24)`：`20 kΩ` 下拉 GND → 声明 **Bank 500 = 3.3 V**
  - `MIO8 (C21)`：`20 kΩ` 上拉 `+3.3V_SYS` → 声明 **Bank 501 = 1.8 V**
  - **`MIO4 (E23)` & `MIO5 (C24)` 接 2 位启动模式拨码开关 `SW501`（经 `20 kΩ` 切换上拉 3.3V / 下拉 GND，严格对照 `UG585` Table 6-4 `MIO[5:3]`）**：

| 拨码 `SW501-2 (MIO5)` | 拨码 `SW501-1 (MIO4)` | `MIO[5:3]` | 启动模式 | 使用场景 |
| :---: | :---: | :---: | :--- | :--- |
| `OFF (0)` | `OFF (0)` | `000` | **JTAG 启动** | 开发调试阶段（Vivado/Vitis 直接下载） |
| `ON (1)` | `OFF (0)` | `100` | **Quad-SPI (`W25Q256`) 启动** | **单板独立运行默认档**（同时释放 `W25Q256` `/HOLD`，加载 FSBL/U-Boot 后挂载 8GB eMMC） |
| `ON (1)` | `ON (1)` | `110` | **SD0（底板 TF 卡）启动** | 插底板急救刷机 / 无需烧 QSPI 快速测试镜像 |
| `OFF (0)` | `ON (1)` | `010` | NAND（板载未贴，勿选） | — |

### 2.2 Bank 500/501 全部 54 个 MIO 归属一览表（`FFG900` 实测球号）

| MIO 编号 | `FFG900` 球号 | 功能归属 | 信号名与去向 |
| :--- | :--- | :--- | :--- |
| `MIO0` | `F24` | PS 指示灯 | 接板载 `PS_LED`（串联 `330 Ω`） |
| **`MIO1 ~ MIO6`** | `D23, F23, C23, E23, C24, D24` | **板载 32 MB QSPI** | `CS, D0, D1, D2, D3, SCK(串33Ω)` → **`W25Q256JVEIQ`** |
| `MIO7 ~ MIO8` | `B24, C21` | 启动/电压配置 | 20 kΩ 固定上下拉（可兼引出至 BTB） |
| `MIO9 ~ MIO13` | `A24, E22, A23, E21, F22` | 通用 PS 外设 | 引出至 BTB-3（推荐给底板作 `I2C0 / CAN / 按钮`） |
| **`MIO14 ~ MIO15`** | `B22, C22` | **板载调试串口** | `UART_RXD / UART_TXD` → **`U_ISO2` → `FT2232HQ`** |
| **`MIO16 ~ MIO27`** | `L19, K21, K20, J20, M20, J19, L20, J21, M19, G19, M17, G20` | **板载千兆 PHY (RGMII 1.8V)** | `TXCK, TXD[0..3], TXCTL, RXCK, RXD[0..3], RXCTL` → **`YT8521SC`** |
| `MIO28 ~ MIO39` | `L17, H22, L18, H21, K17, G22, K18, G21, H17, B21, A20, F18` | **USB0 ULPI (1.8V)** | 全部 12 脚引出至 BTB-3（供底板接 `USB3320` 高速 USB） |
| `MIO40 ~ MIO45` | `B20(串40.2Ω), J18, D20, E18, E20, H18` | **SD0 TF 卡 (1.8V)** | 全部 6 脚引出至 BTB-3（底板配 `TXS02612` + TF 卡槽） |
| **`MIO46 ~ MIO51`** | `F20, A18, C19(串40.2Ω), D18, A19, F19` | **板载 8 GB eMMC (1.8V)** | `DATA0, CMD, CCLK, DATA1, DATA2, DATA3` → **`KLM8G1GETF`** |
| **`MIO52 ~ MIO53`** | `D19, C18` | **板载千兆 PHY 管理口** | `ETH_MDC / ETH_MDIO` → **`YT8521SC`** |

- **Bank 501 供电与参考**：`VCCO_MIO1 = C20, G18, J22, K19` 接 `+1.8V_AUX`；`PS_MIO_VREF_501 (H19)` 经两颗 `1.0 kΩ 1%` 分压自 `+1.8V_AUX` 得 `0.90 V`（加 `10 nF` 滤波）；`PS_SRST_B_501 (B19)` 经 `10 kΩ` 上拉至 `+1.8V_AUX` 并引出至 BTB-3。

---

## 三、板载存储电路：`W25Q256`（QSPI）+ `KLM8G1GETF`（8 GB eMMC）

### 3.1 32 MB QSPI Flash（`U_QSPI`: **`W25Q256JVEIQ`**, WSON-8 或 SOIC-8，成本仅 ¥5）
> [!CAUTION]
> **高危采购防呆（`JV` vs `JW`）**：`reference/zdyz/7_芯片数据手册/04_Flash/` 中附带的是 **1.8 V** 的 `W25Q256JWEIQ`（`JW` 后缀），而本核心板 Bank 500 供电为 **3.3 V**！采购时必须认准 **3.3 V 版本 `W25Q256JVEIQ`（`JV` 后缀，2.7~3.6 V，见 `reference/official/W25Q256JV_RevG.pdf`）**，误贴 `JW` 芯片上电即烧毁！

- `Pin 8 (VCC)` 接 `+3.3V_SYS`（`0.1 µF` 去耦）；`Pin 4 (GND)` 与底部散热焊盘接 `GND`。
- `Pin 1 (/CS)` 接 `PS_QSPI_CS`（经 `4.7 kΩ` 上拉 `+3.3V_SYS`）；`Pin 6 (CLK)` 接 `PS_QSPI_SCK`（经 `33 Ω` 串阻自 `D24`）。
- `Pin 5 (DI/IO0)` → `D0`，`Pin 2 (DO/IO1)` → `D1`，`Pin 3 (/WP/IO2)` → `D2`，`Pin 7 (/HOLD/IO3)` → `D3`。

### 3.2 8 GB eMMC 5.1（`U_EMMC`: `KLM8G1GETF-B041` 或 `MTFC8GAKAJCN-4M`, FBGA-153，成本 ~¥18）
- **完全复用正点原子 Z100 第 14 页 4-bit 1.8V 电路并按三星 `KLM8G1GETF-B041` 官方手册（Table 37/38）核准**（Zynq-7000 SD1 控制器原生为 4-bit，DAT4~DAT7 悬空即可）：
  - `CLK (M6)` ← `MMC_CCLK`（`C19` 端串 `40.2 Ω 1%` 源端匹配）；`CMD (M5)` ↔ `MMC_CMD`；`DAT0~3 (A3, A4, A5, B2)` ↔ `MMC_DATA0~3`；
  - `/RESET (K5)` 接 `10 kΩ` 上拉至 `+1.8V_AUX` 并对地接 `4.7 µF` 实现上电缓启复位；
  - **`Data Strobe (H5)`**：按三星手册 Table 38 要求，经 **`10 kΩ` 下拉至 `GND`**（即使不用 HS400 也建议下拉防浮空误触发）；
  - `CMD` 经 **`10 kΩ`**、`DAT0~3` 各自经 **`10 kΩ ~ 47 kΩ`**（Table 37 允许 `10~100 kΩ`）上拉至 `+1.8V_AUX`（`CLK` 线严禁上拉！）；
  - 电源：`VCC (E6, F5, J10, K9)` 接 `+3.3V_SYS`（`10 µF + 3 × 0.1 µF`）；`VCCQ (C6, M4, N4, P3, P5)` 接 `+1.8V_AUX`（`10 µF + 3 × 0.1 µF`）；**`VDDI (C2)` 仅接 `1.0 µF + 0.1 µF` 电容到 `GND`（严禁接任何外部电源！）**。

---

## 四、板载千兆以太网 PHY（`YT8521SC`，无 RJ45，MDI 经 BTB-3 引出）

选用裕太微 **`YT8521SC`**（QFN-48，立创现货 ~¥10，内建 1.1 V 开关稳压器，省去外置 LDO 且为电压驱动型 PHY，**最适合跨 BTB 接底板网络变压器！**）：
1. **RGMII 1.8 V 侧（直连 Bank 501）**：
   - `DVDD_RGMII (Pin 29)` 启用芯片**内部 1.8 V LDO 输出**（`CFG_LDO[1:0] = 2'b10`：`R608 = 4.7 kΩ` 上拉 `+3.3V_SYS`、`R607 = 4.7 kΩ` 下拉 `GND`），`Pin 29` 独立为网络 `PHY_DVDD_RGMII` 仅接 **`4.7 µF + 0.1 µF`** 去耦到地（**严禁与外部 `+1.8V_AUX` 短接！**）；
   - `DVDD33 (Pin 30)` / `AVDD33 (Pin 1, 12)` / `VDD33_LX (Pin 31)` 接 `+3.3V_SYS`；`LX (Pin 32)` 经 `2.2 µH / 1A` 电感生成 `VDDL (1.1V)` 供 `DVDDL (Pin 22)` 和 `AVDDL (Pin 4, 9, 47)`；
   - `XTAL_I/O (Pin 45/46)` 接 **25 MHz 无源晶振**（配 2 颗负载电容，依晶振 `C_L` 规格匹配，原理图默认 `15 pF` 适配 `C_L = 10~12 pF`）；`RBIAS (Pin 48)` 经 **`2.49 kΩ 1%`** 到地；`RESET_N (Pin 13)` 接 `PS_POR_B`；
   - **上电硬件配置电阻（RGMII 1.8 V + `PHYAD=001` + 抗 Zynq 内部弱上拉竞争）**：`LED0/PHYAD0` 经 `4.7 kΩ` 上拉 `+3.3V_SYS`；`LED2/CFG_LDO1` 经 `4.7 kΩ` 上拉 `+3.3V_SYS`、`LED1/CFG_LDO0` 经 `4.7 kΩ` 下拉 `GND`；**RGMII 侧 Strap 下拉电阻（`RX_CLK/PHYAD1`、`RX_DV/PHYAD2`、`RXD0..3`）与 `ETH_MDIO` 上拉电阻全部加强为 `2.2 kΩ`**，确保在 `PS_POR_B=0` 期间即使 Zynq Bank 501 `1.8 V` MIO 内部上拉电流达 `DS191` 最坏 `220 µA`，引脚电平仍 `≤ 0.48 V < V_IL (0.63 V)`，绝不锁错 Strap！
2. **模拟差分线 `MDI[0..3]` 跨 BTB-3 引出铁律**：
   - `TRXP0/N0 (Pin 2/3)`、`TRXP1/N1 (Pin 5/6)`、`TRXP2/N2 (Pin 7/8)`、`TRXP3/N3 (Pin 10/11)` 严格按 **`100 Ω` 差分阻抗**、对内等长 ≤ ±5 mil 引至 **BTB-3**，每对差分两侧由 GND 脚隔离；
   - 同时引出 `PHY_LED0`（Link）和 `PHY_LED1`（Act）至 BTB-3 点亮底板 RJ45 指示灯；
   - **底板侧接法**：直接接一体式千兆带变压器 RJ45（如 `HR911130A`），变压器芯片侧 4 个中心抽头**只需各接 `0.1 µF` 到地，无需上拉电压**！

---

## 五、PS 端 1 GB 32-bit DDR3L（Bank 502，完全复用 Z100 第 8/12 页）

- **颗粒**：2 颗 **`MT41K256M16TW-107`** 或 **`NT5CC256M16`**（4Gb × 2 = **1 GB, 32-bit**, `1.35 V`），`U_PS_DDR0` 负责 `DQ[0..15]`，`U_PS_DDR1` 负责 `DQ[16..31]`。
- **关键参数**：
  - `PS_DDR_VRP (M21)` 经 **`80.6 Ω 1%`** 接地；`PS_DDR_VRN (N21)` 经 **`80.6 Ω 1%`** 接 `+1.35V_DDR`（按 Xilinx `UG471` 7-Series DCI 规范：$R_{REF} = 2 \times Z_0 = 2 \times 40\ \Omega \approx 80.6\ \Omega$）；
  - `PS_DDR_VREF0/1 (L22, L24)` 与两颗 DDR3 颗粒的 `VREFCA/VREFDQ` 接 `PS_VTTREF (0.675 V)`（由 PS 专用 `TPS51200` 生成：**每脚仅配 `10 nF (0.01 µF)` 去耦电容**，配合 `TPS51200 Pin 6` 处 `0.1 µF`，确保整条 `REFOUT` 总电容 `~0.16 µF < 0.47 µF` 满足 `SLUS812E` Table 4-1 硬性限制！）；
  - 每颗 DDR3 的 `ZQ (L8)` 经 **`240 Ω 1%`** 接地；`RESET# (T2)` 经 `4.7 kΩ` 下拉接地；
  - 地址/控制线（`A0..A14, BA0..2, CKE, CS_B, RAS_B, CAS_B, WE_B, ODT` 共 24 根）按 **Fly-by** 串联两颗 DDR3 后，在末端经 **`40.2 Ω 1%`** 端接至 `PS_DDRVTT (0.675 V)`；差分时钟 `PS_DDR3_CLK_P/N (K25/J25)` 末端跨接 **`80.6 Ω 1%`** 端接电阻！
- **Z100 实测验证的 `FFG900` Bank 502 全引脚表（可直接照搬组内换脚优化布线）**：
  - **地址与控制**：`A0..A14 = L25, K26, L27, G25, J26, G24, H26, K22, F27, J23, G26, H24, K23, H23, J24`；`BA0..2 = M27, M26, M25`；`CLK_P/N = K25/J25`；`CS_B = N22`；`CKE = M22`；`ODT = L23`；`RAS/CAS/WE = N24/M24/N23`；`DRST_B = F25`。
  - **数据与选通**：
    - Byte 0 (`DQ0..7, DQS0_P/N, DM0`)：`A25, E25, B27, D25, B25, E26, D26, E27` | `C26/B26` | `C27`
    - Byte 1 (`DQ8..15, DQS1_P/N, DM1`)：`A29, A27, A30, A28, C28, D30, D28, D29` | `C29/B29` | `B30`
    - Byte 2 (`DQ16..23, DQS2_P/N, DM2`)：`H27, G27, H28, E28, E30, F28, G30, F30` | `G29/F29` | `H29`
    - Byte 3 (`DQ24..31, DQS3_P/N, DM3`)：`J29, K27, J30, J28, K30, M29, L30, M30` | `L28/L29` | `K28`
  - **等长规范（KiCad 交互式蛇形等长）**：每个 Byte 组内 `DQ[7:0] + DM` 与对应 `DQS_P/N` 等长误差 **≤ ±10 mil**；`DQS` 差分对内误差 **≤ ±2 mil**；所有地址控制线与 `CLK_P/N` 等长误差 **≤ ±50 mil**。
