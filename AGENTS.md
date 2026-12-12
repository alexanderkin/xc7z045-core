# XC7Z045 CoreBoard — Permanent Hardware & PCB Quality Rules

These rules apply to all schematic, layout, and routing work in this repository (`xc7z045-core`).

## 1. Workflow & Stage Gates
- **NEVER re-run `gen_sheets_*.py`** (schematic pages are finalized and manually refined).
- **Bare-Routing Review Mode**: Do NOT add copper pours or export Gerber/BOM/production files until the user explicitly approves bare-routing quality and requests pours/tape-out.
- **Mandatory Post-Edit Verification**: After EVERY modification to `hardware/XC7Z045_CoreBoard.kicad_pcb`, you MUST invoke the `pcb-routing-qc` skill (`.agents/skills/pcb-routing-qc/SKILL.md`) and run `audit_pcb_qc.py --drc` to verify **0 KiCad 10 DRC violations** and **0 geometric/routing defects** before reporting or committing.
- **KiCad 10 SWIG Safety**: Never call `board.GetTracks()` again after `board.Remove()` or `board.Add()` in the same Python process; snapshot track/via lists once up front and apply removals/additions in a single final batch.

## 2. Hard PCB Routing Quality Standards (Zero-Tolerance Gates)
1. **No Duplicate, Overlapping, or Redundant Tracks**:
   - `0` exact/near-duplicate track segments.
   - `0` same-net crossing, overlapping, or `0°` hairpin fold-back track pairs.
   - `0` redundant same-layer signal cycles/loops.
2. **Via Discipline & Cleanliness**:
   - `0` overlapping or close same-net vias (`>= 0.50 mm` center-to-center).
   - `0` close different-net drills (`>= 0.25 mm` drill-wall-to-drill-wall).
   - **No Dead or Redundant Vias**: `0` single-layer dead-end signal vias (`<= 1` connected copper layer), `0` floating `0`-layer orphan vias, and prune unnecessary double-via layer hops / same-island duplicate vias.
   - **No Via-Bridging Same-Layer Pads**: Never drop vias to bridge two pads on the same layer when a clean direct same-layer trace fits.
   - **Minimize Pad-Touching Vias (Plan A VIPPO Policy)**: Retain free JLCPCB 12L resin-plugged VIPPO on fine-pitch BGA packages (`U1` FFG900, `U701/702/801/802` DDR3L, `U502` eMMC); avoid via-in-pad on non-BGA SMD pads (`0402/0603`, BTB `CN1..CN4`, QFN/SOP pins) wherever routing space permits, and recognize built-in PTH thermal vias inside QFN/VTT IC exposed pads (`TPS51200` `U703`/`U803`).
3. **100% Pad-Center Termination**:
   - Every track connecting to a pad MUST terminate at the exact pad center (`<= 0.015 mm`), NEVER merely grazing the pad edge.
4. **Track Width Consistency**:
   - Every signal, DDR3, GTX, and standard power net MUST use **one single uniform track width** across the entire net.
   - Only wide-span high-current trunk nets (`GND`, `VBUS_SYS`, `+1.0V_INT`) may use tiered widths (`0.20 / 0.15 / 0.09 mm`) across **completely separate copper islands**.
   - **Zero Width Jumps**: `0` mid-run shared-vertex width changes, `0` near-endpoint (`<= 0.25 mm`) width mismatches, and `0` same-pad same-layer width mismatches.
5. **Strict Routing Angle & Topology Discipline**:
   - **Pure Octilinear Only (`0° / 45° / 90° / 135°`, 横平竖直 + 45°)**: `100%` of all track segments across all layers MUST be `0°`, `45°`, `90°`, or `135°` (`±1.5°`). Arbitrary off-angle lines AND `120°` (`30°/60°`) Y-tees are **strictly forbidden** (`0` allowed) because they break orthogonal/45° grid consistency.
   - **No Bare Right-Angle (`90°`) or Acute (`< 90°`) Bends**: `0` free-space `90°` L-corners (chamfer to `135°` miters) and `0` free-space acute bends (`< 88.5°`).
   - **Minimize 3-Way Junctions — Solid `45°` Triangular Gusset for Unavoidable T / 45°-Y Splits**: Avoid free-space 3-way junctions whenever direct pin-to-pin / pad-to-pad / via-branched routing fits. When a 3-way junction is unavoidable (e.g., two traces merging onto one pad centerline), route strictly orthogonal (`0°/90°` T-junction) or `45°` Y-fork and reinforce every inner `90°` corner with a **compact solid triangular gusset** (`d ≈ 1.45 × w <= 1.70 × w` at uniform track width `w`, ensuring 100% solid copper with zero hollow pinhole, `135°` outer transitions, zero width jumps, and minimal parasitic capacitance on high-speed nets).
   - **Minimize Bends & Eliminate Short-Range Zigzags**: Keep traces as straight as possible (`0` redundant `180°` collinear splits; collapse short-distance multi-bend staircases into clean `1`–`2` segment octilinear runs whenever clearance permits).
   - **Clean QFN / Power-IC Fanout**: Opposite-side GND pads across a thermal EPAD must connect straight orthogonally through the EPAD (or cleanly via `135°` center pass-through); external vias must connect orthogonally (`0°/90°`) or via clean `H/V + 45°` (`135°` bend).
6. **High-Speed Differential-Pair & Length-Matching Discipline**:
   - Route differential pairs tightly coupled (`0.20 mm` center-to-center / `0.105 mm` gap on `0.095 mm` traces) with matching layer/via counts wherever possible.
   - All serpentine/trombone length-matching meanders MUST use strictly `0° / 45° / 90° / 135°` segments with `135°` miters (`0` bare `90°` corners, `0` acute corners) and respect `.kicad_dru` class clearances (`GTX >= 0.35 mm`, `DDR3 >= 0.15 mm`, `VBUS >= 0.25 mm`).
   - Target intra-pair skew tolerances: GTX 12.5 Gbps `<= 0.15 mm`, DDR3L CLK/DQS `<= 0.15 mm`, PHY_MDI/USB `<= 0.25 mm`, BTB FPGA Diff `<= 0.50 mm`.
7. **3D Mechanical & DRC Compliance**:
   - `100%` of physical components must have valid `.step` 3D models (`0` missing/broken paths; only mounting holes & flat test pads exempt).
   - Respect bottom-side component height clearance around BTB connectors (`CN1..CN4`).
   - KiCad 10 DRC (`kicad-cli pcb drc --severity-error`) MUST report **`0` violations**.
