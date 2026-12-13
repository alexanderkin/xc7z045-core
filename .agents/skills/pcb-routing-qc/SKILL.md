---
name: pcb-routing-qc
description: >-
  Run comprehensive KiCad 10 PCB routing, geometry, angle, track-width, via,
  pad-center, 3D STEP, and DRC quality checks for XC7Z045_CoreBoard.kicad_pcb.
  Use this skill after EVERY PCB routing, placement, or cleanup modification
  before reporting results or committing to Git.
---

# PCB Routing & Geometry Quality Control (QC)

This skill enforces all hardware routing standards defined in [AGENTS.md](../../../AGENTS.md) on `hardware/XC7Z045_CoreBoard.kicad_pcb`.

## Mandatory QC Procedure

After making any modification to the PCB, run the unified audit script with KiCad 10's bundled Python and `--drc`:

```powershell
& 'D:\Program Files\KiCad\10.0\bin\python.exe' 'C:\Users\lt\Desktop\xc7z045-core\.agents\skills\pcb-routing-qc\scripts\audit_pcb_qc.py' --drc
```

*(Run with `BypassSandbox: true` because KiCad 10 binaries reside in `D:\Program Files\KiCad\10.0\bin\`.)*

## Checked Quality Gates (All Must Be `0` Violations)

1. **KiCad 10 DRC (`--drc`)**: `0` error-severity violations (`kicad-cli pcb drc --severity-error`).
2. **Via Size, Spacing & Cleanliness**: `0` vias smaller than `0.20 / 0.40 mm` (`drill >= 0.20 mm`, `pad >= 0.40 mm`), `0` overlapping/close same-net vias (`< 0.50 mm`), `0` diff-net close drills (`< 0.25 mm` drill wall), `0` dead single-layer signal vias, `0` floating `0`-layer orphan vias.
3. **Duplicates, Overlaps & Dangling Stubs**: `0` exact/near-duplicate tracks, `0` genuine same-net crossings/overlaps/`0°` fold-backs, `0` redundant same-layer signal cycles, `0` dangling dead-end stubs (`残线 = 0`).
4. **Pad-Center Termination**: `100%` of connected pads terminate within `<= 0.015 mm` of pad center (`0` off-center edge-grazing tracks).
5. **Track Width Continuity**: `0` mid-run shared-vertex width jumps, `0` near-endpoint (`<= 0.25 mm`) mismatches, `0` same-pad mismatches; only high-current trunk nets (`GND`, `VBUS_SYS`, `+1.0V_INT`) may hold multi-island width tiers.
6. **Angle & Topology Discipline**:
   - `0` non-octilinear straight segments (`100%` of straight `PCB_TRACK` segments MUST be `0° / 45° / 90° / 135°` — `120°` Y-tees and off-angle lines are strictly forbidden; smooth tangent-continuous `PCB_ARC` curves are permitted for serpentine length matching).
   - `0` bare free-space `90°` right-angle bends (`88.5°..91.5°`).
   - `0` free-space acute bends (`< 88.5°`).
   - `0` un-gusseted free-space 3+-way acute or `90°` junctions (every unavoidable free-space T / 45°-Y `90°` inner corner MUST carry a compact solid `45°`/octilinear triangular gusset with `d <= 1.70 × w` at uniform width `w`).
7. **3D Model Integrity**: `0` broken/missing `.step` file paths; all physical footprints (excluding mounting holes & test pads) covered.

## Additional Engineering Audit Reports (`[8]`–`[10]`)

`audit_pcb_qc.py` also automatically reports three high-speed / DFM metrics on every run:
- **`[8]` True Signal Connectivity**: Exact union-find completion rate across all non-plane `>=2`-pin signal nets (`GTX`, `DDR3`, `ETH/USB`, `BTB_IO`, `OTHER`), avoiding KiCad CLI DRC's 500-item `unconnected_items` truncation cap.
- **`[9]` Plan A Non-BGA VIPPO Audit**: Separates free-standing vias, BGA VIPPOs (`U1`, `U701/702/801/802`, `U502` — free on JLCPCB 12L), and non-BGA SMD pad-touching vias (keep non-BGA VIPPO minimized to prevent solder wicking).
- **`[10]` High-Speed Differential-Pair Skew Audit**: Intra-pair skew pass counts (including native `PCB_ARC` lengths) for GTX 12.5 Gbps (`<= 0.15 mm`), DDR3L CLK/DQS (`<= 0.15 mm`), PHY_MDI/USB (`<= 0.25 mm`), and BTB FPGA Diff (`<= 0.50 mm`), using smooth `PCB_ARC` or `135°`-mitered (`0` bare `90°`) meanders.

## Remediation Guidelines

- **Any non-zero gate blocks commit**: Diagnose and fix the root cause (never suppress rules or accept partial fixes), then re-run `audit_pcb_qc.py --drc` until exit code is **`0` (`ALL PCB QC GATES PASSED`)**.
- **For multi-branch pad convergence / unavoidable T-junctions**: Avoid free-space 3-way splits when daisy-chaining or via-branching fits. When unavoidable, route strictly orthogonal (`0°/90°`) into the pad centerline and add compact solid `45°` triangular gussets (`d ≈ 1.45 × w`, uniform width `w`) across the inner `90°` corners.
- **For QFN / Power-IC GND pins**: Tie opposite-side GND pads straight orthogonally through the thermal EPAD (or `135°` pass-through touching EPAD center) and align external GND vias orthogonally or with clean `H/V + 45°`.
