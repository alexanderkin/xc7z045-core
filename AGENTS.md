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
   - **No Via-Bridging Same-Layer Pads**: Never drop vias to bridge two pads on the same layer when a clean direct same-layer trace fits.
   - **Minimize Pad-Touching Vias**: Pull vias off SMD pads wherever space permits; recognize built-in PTH thermal vias inside QFN/VTT IC exposed pads (e.g. `TPS51200` `U703`/`U803`) instead of piling redundant vias around them.
3. **100% Pad-Center Termination**:
   - Every track connecting to a pad MUST terminate at the exact pad center (`<= 0.015 mm`), NEVER merely grazing the pad edge.
4. **Track Width Consistency**:
   - Every signal, DDR3, GTX, and standard power net MUST use **one single uniform track width** across the entire net.
   - Only wide-span high-current trunk nets (`GND`, `VBUS_SYS`, `+1.0V_INT`) may use tiered widths (`0.20 / 0.15 / 0.09 mm`) across **completely separate copper islands**.
   - **Zero Width Jumps**: `0` mid-run shared-vertex width changes, `0` near-endpoint (`<= 0.25 mm`) width mismatches, and `0` same-pad same-layer width mismatches.
5. **Strict Routing Angle & Topology Discipline**:
   - **Orthogonal & 45° Only (横平竖直 + 45°)**: All standard segments MUST be `0°`, `45°`, `90°`, or `135°` (`±1.5°`). Arbitrary crooked off-angle lines (`0` allowed) are forbidden.
   - **No Right-Angle (`90°`) or Acute (`< 90°`) Bends**: `0` free-space `90°` corners (chamfer to `135°` miters) and `0` free-space acute bends (`< 88.5°`).
   - **`120°` Y-Tee for Multi-Branch Convergence & Splits**: When two branches merge into a single pad or split from a trunk, merge them cleanly with a symmetric `120° / 120° / 120°` Y-tee before entering the pad straight along its centerline.
   - **Clean QFN / Power-IC Fanout**: Opposite-side GND pads across a thermal EPAD must connect straight orthogonally through the EPAD (or cleanly via `135°` center pass-through); external vias must connect orthogonally (`0°/90°`) or via clean `H/V + 45°` (`135°` bend).
6. **3D Mechanical & DRC Compliance**:
   - `100%` of physical components must have valid `.step` 3D models (`0` missing/broken paths; only mounting holes & flat test pads exempt).
   - Respect bottom-side component height clearance around BTB connectors (`CN1..CN4`).
   - KiCad 10 DRC (`kicad-cli pcb drc --severity-error`) MUST report **`0` violations**.
