"""
Unified PCB Routing & Geometry Quality Control (QC) Audit Script
for XC7Z045_CoreBoard.kicad_pcb (KiCad 10).

Checks all 7 zero-tolerance hard engineering gates + 3 signal-integrity / DFM audit reports in one pass:
  1. Via spacing (same-net <0.40 / <0.50mm, diff-net drill wall <0.25mm) & dead/orphan vias
  2. Exact/near-duplicate tracks, genuine same-net crossings/overlaps/0-deg fold-backs, redundant signal cycles
  3. 100% pad-center track termination (<= 0.015mm)
  4. Track width continuity (0 mid-run, near-endpoint, or same-pad jumps)
  5. Strict octilinear angles (100% 0/45/90/135 deg; 0 crooked, 0 120-deg Y-tees), 0 free acute/bare-90 bends, solid gussets on free 3-way 90-deg corners
  6. 3D STEP model coverage & path existence
  7. Optional KiCad 10 CLI DRC (--drc, asserts 0 error violations)
  8. True signal connectivity audit (union-find across all non-plane >=2-pin nets, bypassing KiCad's 500-item DRC cap)
  9. Plan A non-BGA VIPPO (via-in-pad) audit
 10. High-speed differential-pair skew & DDR3/RGMII bus length matching audit
"""

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from collections import defaultdict

import pcbnew

DEFAULT_PCB = r"C:\Users\lt\Desktop\xc7z045-core\hardware\XC7Z045_CoreBoard.kicad_pcb"
KICAD_CLI = r"D:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
KICAD_3D_DIR = r"D:\Program Files\KiCad\10.0\share\kicad\3dmodels"
ALLOWED_TIERED_NETS = {"GND", "VBUS_SYS", "+1.0V_INT"}


def to_mm(v):
    return pcbnew.ToMM(v)


def pt_key(p):
    return (round(p[0], 3), round(p[1], 3))


def pt_seg_dist(px, py, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - a[0], py - a[1])
    t = max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / l2))
    return math.hypot(px - (a[0] + t * dx), py - (a[1] + t * dy))


def seg_seg_dist(a1, a2, b1, b2):
    def ccw(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    d1, d2 = ccw(a1, a2, b1), ccw(a1, a2, b2)
    d3, d4 = ccw(b1, b2, a1), ccw(b1, b2, a2)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return 0.0
    return min(
        pt_seg_dist(a1[0], a1[1], b1, b2),
        pt_seg_dist(a2[0], a2[1], b1, b2),
        pt_seg_dist(b1[0], b1[1], a1, a2),
        pt_seg_dist(b2[0], b2[1], a1, a2),
    )


def resolve_3d_path(raw_path, pcb_dir):
    p = raw_path.replace("${KICAD10_3DMODEL_DIR}", KICAD_3D_DIR)
    p = p.replace("${KICAD9_3DMODEL_DIR}", KICAD_3D_DIR)
    p = p.replace("${KICAD8_3DMODEL_DIR}", KICAD_3D_DIR)
    p = p.replace("${KIPRJMOD}", pcb_dir)
    if not os.path.isabs(p):
        p = os.path.join(pcb_dir, p)
    return os.path.normpath(p)


def identify_solid_gussets(nl_segs):
    """
    Identify compact solid 45-deg/octilinear triangular gusset segments bridging
    90-deg inner corners at 3-way junctions (length <= 2.5*w, both endpoints sit
    on two perpendicular branches sharing a nearby 3-way apex within 1.72*w).
    Returns:
      gusset_seg_ids: set of track indices that are valid solid T/Y gussets
      gusseted_corners: dict[(net, lay, apex_pt)] -> set of (round_dir1, round_dir2) pairs covered
    """
    gusset_seg_ids = set()
    gusseted_corners = defaultdict(set)

    for (net, lay), lst in nl_segs.items():
        # Build vertex incidence map (exact endpoints)
        vmap = defaultdict(list)
        for idx, a1, a2, w in lst:
            k1, k2 = pt_key(a1), pt_key(a2)
            vmap[k1].append((idx, a2, w, math.degrees(math.atan2(a2[1] - a1[1], a2[0] - a1[0]))))
            vmap[k2].append((idx, a1, w, math.degrees(math.atan2(a1[1] - a2[1], a1[0] - a2[0]))))

        # Candidate 3+-way apexes
        apexes = []
        for pk, edges in vmap.items():
            if len(edges) >= 3:
                apexes.append((pk, edges))
        if not apexes:
            continue

        # Check each short segment to see if it bridges two perpendicular legs of a nearby apex
        for idx, a1, a2, w in lst:
            L = math.hypot(a2[0] - a1[0], a2[1] - a1[1])
            if L < 0.04 or L > 2.6 * w + 0.02:
                continue
            for pk, edges in apexes:
                d1 = math.hypot(a1[0] - pk[0], a1[1] - pk[1])
                d2 = math.hypot(a2[0] - pk[0], a2[1] - pk[1])
                if d1 < 0.03 or d2 < 0.03 or max(d1, d2) > 1.72 * w + 0.02:
                    continue
                if abs(d1 - d2) > 0.025:
                    continue
                # Check vectors pk->a1 and pk->a2 are perpendicular (~90 deg) and align with two edges at pk
                ang1 = math.degrees(math.atan2(a1[1] - pk[1], a1[0] - pk[0])) % 360
                ang2 = math.degrees(math.atan2(a2[1] - pk[1], a2[0] - pk[0])) % 360
                da = abs(ang1 - ang2) % 360
                if da > 180:
                    da = 360 - da
                if not (87.5 <= da <= 92.5):
                    continue
                # Confirm edges exist along ang1 and ang2
                m1 = any(min(abs((e[3] % 360) - ang1), 360 - abs((e[3] % 360) - ang1)) < 2.5 for e in edges)
                m2 = any(min(abs((e[3] % 360) - ang2), 360 - abs((e[3] % 360) - ang2)) < 2.5 for e in edges)
                if m1 and m2:
                    gusset_seg_ids.add(idx)
                    c1 = round(ang1 / 45.0) * 45 % 360
                    c2 = round(ang2 / 45.0) * 45 % 360
                    gusseted_corners[(net, lay, pk)].add((min(c1, c2), max(c1, c2)))
                    break

    return gusset_seg_ids, gusseted_corners


def run_audit(pcb_path, run_drc=False):
    board = pcbnew.LoadBoard(pcb_path)
    pcb_dir = os.path.dirname(os.path.abspath(pcb_path))
    items = list(board.GetTracks())
    tracks = [t for t in items if t.GetClass() == "PCB_TRACK"]
    arcs = [t for t in items if t.GetClass() == "PCB_ARC"]
    vias = [t for t in items if t.GetClass() == "PCB_VIA"]
    footprints = list(board.GetFootprints())

    failures = []

    # ------------------------------------------------------------------
    # 1. VIA AUDIT
    # ------------------------------------------------------------------
    v_data = [
        (
            v.GetNetname(),
            to_mm(v.GetPosition().x),
            to_mm(v.GetPosition().y),
            to_mm(v.GetWidth(pcbnew.F_Cu)),
            to_mm(v.GetDrillValue()),
        )
        for v in vias
    ]
    small_vias = sum(1 for _, _, _, d, h in v_data if d < 0.399 or h < 0.199)
    same_overlap, same_close, diff_drill = 0, 0, 0
    for i in range(len(v_data)):
        n1, x1, y1, d1, h1 = v_data[i]
        for j in range(i + 1, len(v_data)):
            n2, x2, y2, d2, h2 = v_data[j]
            if abs(x1 - x2) > 0.6 or abs(y1 - y2) > 0.6:
                continue
            dist = math.hypot(x1 - x2, y1 - y2)
            if n1 == n2:
                if dist < 0.40:
                    same_overlap += 1
                elif dist < 0.50:
                    same_close += 1
            else:
                if dist - (h1 + h2) * 0.5 < 0.25:
                    diff_drill += 1

    print(
        f"[1] VIAS (total={len(vias)}): small(<0.20/0.40)={small_vias}, "
        f"same_overlap(<0.40)={same_overlap}, same_close(0.40..0.50)={same_close}, diff_drill(<0.25)={diff_drill}"
    )
    if small_vias or same_overlap or same_close or diff_drill:
        failures.append(
            f"Via violations: small(<0.20/0.40)={small_vias}, overlap={same_overlap}, close={same_close}, diff_drill={diff_drill}"
        )

    # Dead/orphan via check (0-layer floating vias or <=1-layer signal vias)
    plane_nets = {
        "GND", "+1.0V_INT", "+1.35V_DDR", "+1.8V_AUX", "+2.0V_AUXIO", "+3.3V_SYS",
        "+3.3V_STBY", "3V3_USB", "VBUS_SYS", "V_BB_12V", "V_USBC_IN", "VCCPINT",
        "VCCBRAM", "VCCADC", "MGTAVCC", "MGTAVTT", "MGTVCCAUX", "VADJ_12", "VADJ_13",
        "PL_DDRVTT", "PS_DDRVTT", "PHY_VDDL", "PHY_AVDD33", "PHY_DVDD12",
    }
    tr_by_net_v = defaultdict(list)
    for tr in tracks:
        tr_by_net_v[tr.GetNetname()].append((tr.GetLayer(), (to_mm(tr.GetStart().x), to_mm(tr.GetStart().y)), (to_mm(tr.GetEnd().x), to_mm(tr.GetEnd().y))))
    nl_arcs = defaultdict(list)
    for idx, arc in enumerate(arcs):
        p1 = (to_mm(arc.GetStart().x), to_mm(arc.GetStart().y))
        pm = (to_mm(arc.GetMid().x), to_mm(arc.GetMid().y))
        p2 = (to_mm(arc.GetEnd().x), to_mm(arc.GetEnd().y))
        net = arc.GetNetname()
        lay = arc.GetLayer()
        w = to_mm(arc.GetWidth())
        alen = to_mm(arc.GetLength())
        nl_arcs[(net, lay)].append((idx, p1, pm, p2, w, alen))
        # Two chords preserve exact endpoint & midpoint connectivity for via/union-find checks
        tr_by_net_v[net].append((lay, p1, pm))
        tr_by_net_v[net].append((lay, pm, p2))
    pads_by_net_v = defaultdict(list)
    for fp in footprints:
        for p in fp.Pads():
            if not p.GetNetname():
                continue
            px, py = to_mm(p.GetPosition().x), to_mm(p.GetPosition().y)
            sx, sy = to_mm(p.GetSize().x), to_mm(p.GetSize().y)
            rot = p.GetOrientationDegrees() % 180
            hx, hy = (sy * 0.5, sx * 0.5) if abs(rot - 90) < 45 else (sx * 0.5, sy * 0.5)
            lays = [l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(l)]
            pads_by_net_v[p.GetNetname()].append((px, py, hx, hy, lays))
    dead_sig_vias, orphan_plane_vias = 0, 0
    for net, vx, vy, _, _ in v_data:
        lays = set()
        for lay, a, b in tr_by_net_v.get(net, ()):
            if pt_seg_dist(vx, vy, a, b) <= 0.22:
                lays.add(lay)
        for px, py, hx, hy, plays in pads_by_net_v.get(net, ()):
            if abs(vx - px) <= hx + 0.20 and abs(vy - py) <= hy + 0.20:
                lays.update(plays)
        if net in plane_nets or net.startswith("GND"):
            if len(lays) == 0:
                orphan_plane_vias += 1
        else:
            if len(lays) <= 1:
                dead_sig_vias += 1
    print(f"    DEAD/ORPHAN VIAS: dead_1lay_signal={dead_sig_vias}, floating_0lay_plane={orphan_plane_vias}")
    if dead_sig_vias or orphan_plane_vias:
        failures.append(f"Dead/orphan vias: dead_signal={dead_sig_vias}, floating_plane={orphan_plane_vias}")

    # ------------------------------------------------------------------
    # 2 & 3 & 4. DUPLICATES, GENUINE OVERLAPS/FOLDBACKS, SIGNAL CYCLES
    # ------------------------------------------------------------------
    nl_segs = defaultdict(list)
    dup_cnt = 0
    seen_seg = set()
    for idx, tr in enumerate(tracks):
        p1 = (to_mm(tr.GetStart().x), to_mm(tr.GetStart().y))
        p2 = (to_mm(tr.GetEnd().x), to_mm(tr.GetEnd().y))
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-4:
            continue
        net = tr.GetNetname()
        lay = tr.GetLayer()
        w = to_mm(tr.GetWidth())
        k1, k2 = (round(p1[0], 2), round(p1[1], 2)), (round(p2[0], 2), round(p2[1], 2))
        skey = (net, lay, min(k1, k2), max(k1, k2))
        if skey in seen_seg:
            dup_cnt += 1
        else:
            seen_seg.add(skey)
        nl_segs[(net, lay)].append((idx, p1, p2, w))

    gusset_ids, gusseted_corners = identify_solid_gussets(nl_segs)

    genuine_overlaps = []
    foldbacks = []
    for (net, lay), lst in nl_segs.items():
        # Filter out valid solid gusset segments when checking overlaps/cycles
        main_lst = [x for x in lst if x[0] not in gusset_ids]
        n = len(main_lst)
        for i in range(n):
            _, a1, a2, w1 = main_lst[i]
            for j in range(i + 1, n):
                _, b1, b2, w2 = main_lst[j]
                shared = None
                for pa, oa in ((a1, a2), (a2, a1)):
                    for pb, ob in ((b1, b2), (b2, b1)):
                        if math.hypot(pa[0] - pb[0], pa[1] - pb[1]) <= 0.015:
                            shared = (pa, oa, ob)
                            break
                    if shared:
                        break
                if shared:
                    pa, oa, ob = shared
                    ang1 = math.degrees(math.atan2(oa[1] - pa[1], oa[0] - pa[0]))
                    ang2 = math.degrees(math.atan2(ob[1] - pa[1], ob[0] - pa[0]))
                    da = abs(ang1 - ang2) % 360
                    if da > 180:
                        da = 360 - da
                    if da < 2.0:
                        foldbacks.append((net, board.GetLayerName(lay), pt_key(pa)))
                    continue
                if max(a1[0], a2[0]) + 0.3 < min(b1[0], b2[0]) or max(b1[0], b2[0]) + 0.3 < min(a1[0], a2[0]):
                    continue
                if max(a1[1], a2[1]) + 0.3 < min(b1[1], b2[1]) or max(b1[1], b2[1]) + 0.3 < min(a1[1], a2[1]):
                    continue
                d = seg_seg_dist(a1, a2, b1, b2)
                if d < (w1 + w2) * 0.35:
                    min_end = min(
                        math.hypot(a1[0] - b1[0], a1[1] - b1[1]),
                        math.hypot(a1[0] - b2[0], a1[1] - b2[1]),
                        math.hypot(a2[0] - b1[0], a2[1] - b1[1]),
                        math.hypot(a2[0] - b2[0], a2[1] - b2[1]),
                    )
                    if not (min_end < 0.16 and d >= min_end * 0.65):
                        genuine_overlaps.append((net, board.GetLayerName(lay), round(d, 3), pt_key(a1), pt_key(a2)))

    pwr_prefixes = ("GND", "+", "V_", "VBUS", "VCC", "VADJ", "3V3", "MGT", "PL_DDRVTT", "PS_DDRVTT", "PL_VTT", "PS_VTT", "PHY_VDD")
    cycle_nets = set()
    for (net, lay), lst in nl_segs.items():
        if any(net.startswith(p) for p in pwr_prefixes):
            continue
        parent = {}

        def find(x):
            while parent.get(x, x) != x:
                parent[x] = parent.get(parent[x], parent[x])
                x = parent[x]
            return x

        for idx, a1, a2, _ in lst:
            if idx in gusset_ids:
                continue
            k1, k2 = pt_key(a1), pt_key(a2)
            if k1 == k2:
                continue
            r1, r2 = find(k1), find(k2)
            if r1 == r2:
                cycle_nets.add(net)
                break
            parent[r1] = r2

    # Dangling dead-end stub check (any straight/arc endpoint not on a pad, via, or another same-net same-layer track/arc)
    pad_boxes_nl = defaultdict(list)
    for fp in footprints:
        for p in fp.Pads():
            nn = p.GetNetname()
            if not nn:
                continue
            bb = p.GetBoundingBox()
            box = (to_mm(bb.GetLeft()), to_mm(bb.GetTop()), to_mm(bb.GetRight()), to_mm(bb.GetBottom()))
            for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
                if p.IsOnLayer(lay):
                    pad_boxes_nl[(nn, lay)].append(box)
    vias_by_net_stub = defaultdict(list)
    for nn, vx, vy, vd, _ in v_data:
        vias_by_net_stub[nn].append((vx, vy, vd * 0.5))

    dangling_stubs = []
    all_nl_keys = set(nl_segs.keys()) | set(nl_arcs.keys())
    for net, lay in all_nl_keys:
        segs_nl = nl_segs.get((net, lay), ())
        arcs_nl = nl_arcs.get((net, lay), ())
        pboxes = pad_boxes_nl.get((net, lay), ())
        vlist_n = vias_by_net_stub.get(net, ())

        def _is_terminated(pt, skip_seg_idx=-1, skip_arc_idx=-1):
            px, py = pt
            for x0, y0, x1, y1 in pboxes:
                if x0 - 0.06 <= px <= x1 + 0.06 and y0 - 0.06 <= py <= y1 + 0.06:
                    return True
            for vx, vy, vr in vlist_n:
                if math.hypot(px - vx, py - vy) <= vr + 0.06:
                    return True
            for s_idx, a1, a2, _ in segs_nl:
                if s_idx == skip_seg_idx:
                    continue
                if pt_seg_dist(px, py, a1, a2) <= 0.035:
                    return True
            for a_idx, ap1, _, ap2, _, _ in arcs_nl:
                if a_idx == skip_arc_idx:
                    continue
                if math.hypot(px - ap1[0], py - ap1[1]) <= 0.035 or math.hypot(px - ap2[0], py - ap2[1]) <= 0.035:
                    return True
            return False

        for s_idx, a1, a2, _ in segs_nl:
            if s_idx in gusset_ids:
                continue
            if not _is_terminated(a1, skip_seg_idx=s_idx):
                dangling_stubs.append((net, board.GetLayerName(lay), pt_key(a1)))
            if not _is_terminated(a2, skip_seg_idx=s_idx):
                dangling_stubs.append((net, board.GetLayerName(lay), pt_key(a2)))
        for a_idx, ap1, _, ap2, _, _ in arcs_nl:
            if not _is_terminated(ap1, skip_arc_idx=a_idx):
                dangling_stubs.append((net, board.GetLayerName(lay), pt_key(ap1)))
            if not _is_terminated(ap2, skip_arc_idx=a_idx):
                dangling_stubs.append((net, board.GetLayerName(lay), pt_key(ap2)))

    print(
        f"[2] TRACKS (total={len(tracks)}, arcs={len(arcs)}, solid_gussets={len(gusset_ids)}): "
        f"duplicates={dup_cnt}, genuine_overlaps={len(genuine_overlaps)}, 0deg_foldbacks={len(foldbacks)}, "
        f"signal_cycles={len(cycle_nets)}, dangling_stubs={len(dangling_stubs)}"
    )
    if dup_cnt or genuine_overlaps or foldbacks or cycle_nets or dangling_stubs:
        failures.append(
            f"Track topology defects: dup={dup_cnt}, overlap={len(genuine_overlaps)}, "
            f"foldback={len(foldbacks)}, cycles={len(cycle_nets)}, dangling_stubs={len(dangling_stubs)}"
        )
        for x in genuine_overlaps[:5]:
            print("    OVERLAP:", x)
        for x in foldbacks[:5]:
            print("    FOLDBACK:", x)
        for x in dangling_stubs[:5]:
            print("    DANGLING_STUB:", x)

    # ------------------------------------------------------------------
    # 5. PAD-CENTER TERMINATION AUDIT (grouped by footprint + pad number)
    # ------------------------------------------------------------------
    centered_pads, off_center_pads = 0, []
    for fp in footprints:
        pads_by_num = defaultdict(list)
        for pad in fp.Pads():
            if pad.GetNetname():
                pads_by_num[pad.GetNumber()].append(pad)
        for pnum, plist in pads_by_num.items():
            net = plist[0].GetNetname()
            for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
                sub_on_lay = [p for p in plist if p.IsOnLayer(lay)]
                if not sub_on_lay:
                    continue
                touched = False
                at_center = False
                best_d = 999.0
                max_dim = 0.0
                for pad in sub_on_lay:
                    px, py = to_mm(pad.GetPosition().x), to_mm(pad.GetPosition().y)
                    sx, sy = to_mm(pad.GetSize().x), to_mm(pad.GetSize().y)
                    max_dim = max(max_dim, sx, sy)
                    rot = pad.GetOrientationDegrees() % 180
                    hx, hy = (sy * 0.5, sx * 0.5) if abs(rot - 90) < 45 else (sx * 0.5, sy * 0.5)
                    for idx, a1, a2, w in nl_segs.get((net, lay), ()):
                        if idx in gusset_ids:
                            continue
                        if (
                            (abs(a1[0] - px) <= hx + w * 0.5 + 0.02 and abs(a1[1] - py) <= hy + w * 0.5 + 0.02)
                            or (abs(a2[0] - px) <= hx + w * 0.5 + 0.02 and abs(a2[1] - py) <= hy + w * 0.5 + 0.02)
                        ):
                            touched = True
                            d_center = min(
                                math.hypot(a1[0] - px, a1[1] - py),
                                math.hypot(a2[0] - px, a2[1] - py),
                                pt_seg_dist(px, py, a1, a2),
                            )
                            if d_center < best_d:
                                best_d = d_center
                            if d_center <= 0.015:
                                at_center = True
                                break
                    if at_center:
                        break
                if touched:
                    if at_center or (max_dim > 1.5 and best_d <= max_dim * 0.25):
                        centered_pads += 1
                    else:
                        off_center_pads.append((f"{fp.GetReference()}.{pnum}", net, round(best_d, 3)))

    print(f"[3] PAD-CENTER TERMINATION: centered={centered_pads}, off_center={len(off_center_pads)}")
    if off_center_pads:
        failures.append(f"Off-center pad terminations: {len(off_center_pads)}")
        for x in off_center_pads[:10]:
            print("    OFF-CENTER:", x)

    # ------------------------------------------------------------------
    # 6. TRACK WIDTH CONTINUITY
    # ------------------------------------------------------------------
    net_ws = defaultdict(set)
    mid_jumps = 0
    near_jumps = 0
    pad_jumps = 0
    for (net, lay) in all_nl_keys:
        lst = list(nl_segs.get((net, lay), ()))
        for a_idx, ap1, _, ap2, aw, _ in nl_arcs.get((net, lay), ()):
            lst.append((-(a_idx + 1), ap1, ap2, aw))
        vmap = defaultdict(set)
        for _, a1, a2, w in lst:
            wr = round(w, 4)
            net_ws[net].add(wr)
            vmap[pt_key(a1)].add(wr)
            vmap[pt_key(a2)].add(wr)
        for pk, ws in vmap.items():
            if len(ws) > 1:
                mid_jumps += 1
        if len(set(round(x[3], 4) for x in lst)) > 1:
            for i in range(len(lst)):
                _, a1, a2, w1 = lst[i]
                for j in range(i + 1, len(lst)):
                    _, b1, b2, w2 = lst[j]
                    if round(w1, 4) == round(w2, 4):
                        continue
                    if min(
                        math.hypot(a1[0] - b1[0], a1[1] - b1[1]),
                        math.hypot(a1[0] - b2[0], a1[1] - b2[1]),
                        math.hypot(a2[0] - b1[0], a2[1] - b1[1]),
                        math.hypot(a2[0] - b2[0], a2[1] - b2[1]),
                    ) <= 0.25:
                        near_jumps += 1

    for fp in footprints:
        for pad in fp.Pads():
            net = pad.GetNetname()
            if len(net_ws.get(net, ())) <= 1:
                continue
            px, py = to_mm(pad.GetPosition().x), to_mm(pad.GetPosition().y)
            rad = max(to_mm(pad.GetSize().x), to_mm(pad.GetSize().y)) * 0.6 + 0.15
            for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
                if not pad.IsOnLayer(lay):
                    continue
                ws = set()
                for _, a1, a2, w in nl_segs.get((net, lay), ()):
                    if math.hypot(a1[0] - px, a1[1] - py) <= rad or math.hypot(a2[0] - px, a2[1] - py) <= rad:
                        ws.add(round(w, 4))
                if len(ws) > 1:
                    pad_jumps += 1

    bad_multi_nets = [n for n, ws in net_ws.items() if len(ws) > 1 and n not in ALLOWED_TIERED_NETS]
    print(f"[4] TRACK WIDTHS: total_nets={len(net_ws)}, single_width={sum(1 for ws in net_ws.values() if len(ws)==1)}, mid_jumps={mid_jumps}, near_jumps={near_jumps}, pad_jumps={pad_jumps}, unallowed_multi_nets={len(bad_multi_nets)}")
    if mid_jumps or near_jumps or pad_jumps or bad_multi_nets:
        failures.append(f"Track width jumps/inconsistencies: mid={mid_jumps}, near={near_jumps}, pad={pad_jumps}, nets={bad_multi_nets}")

    # ------------------------------------------------------------------
    # 7 & 8. STRICT OCTILINEAR ANGLES, BENDS & GUSSETED 3-WAY JUNCTIONS
    # ------------------------------------------------------------------
    via_pts = defaultdict(set)
    for n, x, y, _, _ in v_data:
        via_pts[n].add((round(x, 3), round(y, 3)))
    pad_pts = defaultdict(list)
    for fp in footprints:
        for p in fp.Pads():
            px, py = to_mm(p.GetPosition().x), to_mm(p.GetPosition().y)
            r = max(to_mm(p.GetSize().x), to_mm(p.GetSize().y)) * 0.5
            for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
                if p.IsOnLayer(lay):
                    pad_pts[(p.GetNetname(), lay)].append((px, py, r))

    def on_pv(net, lay, pk):
        if pk in via_pts.get(net, set()):
            return True
        for px, py, r in pad_pts.get((net, lay), ()):
            if math.hypot(pk[0] - px, pk[1] - py) <= r + 0.03:
                return True
        return False

    # Build main-track adjacency (excluding solid gusset triangles!)
    adj = defaultdict(lambda: defaultdict(list))
    crooked = 0
    for (net, lay), lst in nl_segs.items():
        for idx, a1, a2, _ in lst:
            ang = (math.degrees(math.atan2(a2[1] - a1[1], a2[0] - a1[0])) + 360) % 180
            if not any(abs(ang - a) <= 1.5 for a in (0, 45, 90, 135, 180)):
                crooked += 1
            if idx in gusset_ids:
                continue
            k1, k2 = pt_key(a1), pt_key(a2)
            adj[(net, lay)][k1].append((idx, math.degrees(math.atan2(a2[1] - a1[1], a2[0] - a1[0]))))
            adj[(net, lay)][k2].append((idx, math.degrees(math.atan2(a1[1] - a2[1], a1[0] - a2[0]))))

    free_2_acute, free_2_right = 0, 0
    free_3_acute, free_3_bare_right = 0, 0
    gusseted_t_nodes = 0
    for (net, lay), vmap in adj.items():
        for pk, edges in vmap.items():
            deg = len(edges)
            if deg < 2 or on_pv(net, lay, pk):
                continue
            if deg == 2:
                diff = abs(edges[0][1] - edges[1][1]) % 360
                if diff > 180:
                    diff = 360 - diff
                if diff < 88.5:
                    free_2_acute += 1
                elif diff <= 91.5:
                    free_2_right += 1
            else:
                dirs = sorted(e[1] % 360 for e in edges)
                gaps = [(dirs[(k + 1) % deg] - dirs[k]) % 360 for k in range(deg)]
                if min(gaps) < 88.5:
                    free_3_acute += 1
                else:
                    # Check every ~90 deg gap is reinforced with a valid solid gusset!
                    covered = gusseted_corners.get((net, lay, pk), set())
                    missing_gusset = False
                    has_90 = False
                    for k in range(deg):
                        if 88.5 <= gaps[k] <= 91.5:
                            has_90 = True
                            c1 = round(dirs[k] / 45.0) * 45 % 360
                            c2 = round(dirs[(k + 1) % deg] / 45.0) * 45 % 360
                            if (min(c1, c2), max(c1, c2)) not in covered:
                                missing_gusset = True
                    if has_90:
                        if missing_gusset:
                            free_3_bare_right += 1
                        else:
                            gusseted_t_nodes += 1

    print(
        f"[5] ANGLES & BENDS: non_octilinear={crooked}, smooth_arcs={len(arcs)}, gusseted_T/Y_nodes={gusseted_t_nodes}, "
        f"free_acute(2w/3w)={free_2_acute}/{free_3_acute}, bare_90deg(2w/3w)={free_2_right}/{free_3_bare_right}"
    )
    if crooked or free_2_acute or free_2_right or free_3_acute or free_3_bare_right:
        failures.append(
            f"Angle/bend violations: non_octilinear={crooked}, acute={free_2_acute}+{free_3_acute}, bare_90deg={free_2_right}+{free_3_bare_right}"
        )

    # ------------------------------------------------------------------
    # 9. 3D STEP MODEL INTEGRITY
    # ------------------------------------------------------------------
    missing_3d = []
    broken_3d = []
    for fp in footprints:
        ref = fp.GetReference()
        models = list(fp.Models())
        if not models:
            if not (ref.startswith("MH") or ref.startswith("TP")):
                missing_3d.append(ref)
        else:
            for m in models:
                resolved = resolve_3d_path(m.m_Filename, pcb_dir)
                if not os.path.exists(resolved):
                    broken_3d.append((ref, m.m_Filename))

    print(f"[6] 3D MODELS (footprints={len(footprints)}): missing_physical={len(missing_3d)}, broken_paths={len(broken_3d)}")
    if missing_3d or broken_3d:
        failures.append(f"3D model defects: missing={missing_3d}, broken={len(broken_3d)}")

    # ------------------------------------------------------------------
    # 10. KICAD 10 CLI DRC (optional --drc)
    # ------------------------------------------------------------------
    if run_drc:
        tmp_json = os.path.join(tempfile.gettempdir(), "pcb_qc_drc.json")
        cmd = [KICAD_CLI, "pcb", "drc", "--severity-error", "--format", "json", "--output", tmp_json, pcb_path]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 and not os.path.exists(tmp_json):
            failures.append(f"kicad-cli DRC execution failed: {res.stderr.strip()}")
        else:
            with open(tmp_json, "r", encoding="utf-8") as f:
                drc_data = json.load(f)
            v_cnt = len(drc_data.get("violations", []))
            u_cnt = len(drc_data.get("unconnected_items", []))
            print(f"[7] KICAD 10 DRC: violations={v_cnt}, unconnected_items={u_cnt}")
            if v_cnt > 0:
                failures.append(f"KiCad 10 DRC violations: {v_cnt}")

    # ------------------------------------------------------------------
    # 8. TRUE SIGNAL CONNECTIVITY AUDIT (non-plane nets with >=2 pins)
    # ------------------------------------------------------------------
    sig_pads = defaultdict(list)
    for fp in footprints:
        for p in fp.Pads():
            nn = p.GetNetname()
            if not nn or nn in plane_nets:
                continue
            bb = p.GetBoundingBox()
            px, py = to_mm(p.GetPosition().x), to_mm(p.GetPosition().y)
            hx = max(to_mm(bb.GetWidth()) * 0.5, 0.05)
            hy = max(to_mm(bb.GetHeight()) * 0.5, 0.05)
            lays = [l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(l)]
            sig_pads[nn].append((px, py, hx, hy, lays))

    sig_vias = defaultdict(list)
    for net, vx, vy, _, _ in v_data:
        if net and net not in plane_nets:
            sig_vias[net].append((vx, vy))

    sig_total, sig_routed = 0, 0
    sub_tot = defaultdict(int)
    sub_ok = defaultdict(int)
    routed_sig_set = set()
    for nn, plist in sig_pads.items():
        if len(plist) < 2:
            continue
        sig_total += 1
        if nn.startswith("GTX1"):
            cat = "GTX"
        elif "DDR3_" in nn or "PL_SYS_CLK" in nn:
            cat = "DDR3"
        elif "ETH_" in nn or "PHY_" in nn or "USB_" in nn or "USB0_" in nn:
            cat = "ETH/USB"
        elif nn.startswith(("B10_", "B11_", "B12_", "B13_", "B34_", "B35_")):
            cat = "BTB_IO"
        else:
            cat = "OTHER"
        sub_tot[cat] += 1
        tlist = tr_by_net_v.get(nn, ())
        vlist = sig_vias.get(nn, ())
        npads, ntr, nv = len(plist), len(tlist), len(vlist)
        par = list(range(npads + ntr + nv))

        def _find(x):
            while par[x] != x:
                par[x] = par[par[x]]
                x = par[x]
            return x

        def _uni(a, b):
            ra, rb = _find(a), _find(b)
            if ra != rb:
                par[ra] = rb

        for i in range(ntr):
            l1, a1, a2 = tlist[i]
            for j in range(i + 1, ntr):
                l2, b1, b2 = tlist[j]
                if l1 != l2:
                    continue
                if min(
                    pt_seg_dist(a1[0], a1[1], b1, b2),
                    pt_seg_dist(a2[0], a2[1], b1, b2),
                    pt_seg_dist(b1[0], b1[1], a1, a2),
                    pt_seg_dist(b2[0], b2[1], a1, a2),
                ) <= 0.12:
                    _uni(npads + i, npads + j)
        for i, (px, py, hx, hy, plays) in enumerate(plist):
            for j, (l, a1, a2) in enumerate(tlist):
                if l in plays and (
                    (abs(a1[0] - px) <= hx + 0.12 and abs(a1[1] - py) <= hy + 0.12)
                    or (abs(a2[0] - px) <= hx + 0.12 and abs(a2[1] - py) <= hy + 0.12)
                    or pt_seg_dist(px, py, a1, a2) <= max(hx, hy) + 0.10
                ):
                    _uni(i, npads + j)
            for j, (vx, vy) in enumerate(vlist):
                if abs(vx - px) <= hx + 0.20 and abs(vy - py) <= hy + 0.20:
                    _uni(i, npads + ntr + j)
        for j, (vx, vy) in enumerate(vlist):
            for i, (l, a1, a2) in enumerate(tlist):
                if pt_seg_dist(vx, vy, a1, a2) <= 0.22:
                    _uni(npads + i, npads + ntr + j)
        if len({_find(i) for i in range(npads)}) == 1:
            sig_routed += 1
            sub_ok[cat] += 1
            routed_sig_set.add(nn)

    sub_str = ", ".join(f"{k}={sub_ok[k]}/{sub_tot[k]}" for k in ("GTX", "DDR3", "ETH/USB", "BTB_IO", "OTHER") if sub_tot[k])
    print(f"[8] TRUE SIGNAL CONNECTIVITY: routed={sig_routed}/{sig_total} ({100.0*sig_routed/max(1,sig_total):.1f}%) | {sub_str}")

    # ------------------------------------------------------------------
    # 9. PLAN A NON-BGA VIPPO (VIA-IN-PAD) AUDIT
    # ------------------------------------------------------------------
    bga_refs = {"U1", "U701", "U702", "U801", "U802", "U502"}
    smd_pads = []
    for fp in footprints:
        ref = fp.GetReference()
        for p in fp.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                bb = p.GetBoundingBox()
                smd_pads.append((ref, to_mm(bb.GetLeft()), to_mm(bb.GetTop()), to_mm(bb.GetRight()), to_mm(bb.GetBottom())))
    vip_free, vip_bga, vip_nonbga_in, vip_nonbga_edge = 0, 0, 0, 0
    for _, vx, vy, vd, _ in v_data:
        vr = vd * 0.5
        hit_bga = False
        hit_nb_in = False
        hit_nb_edge = False
        for ref, x0, y0, x1, y1 in smd_pads:
            if vx < x0 - vr - 0.02 or vx > x1 + vr + 0.02 or vy < y0 - vr - 0.02 or vy > y1 + vr + 0.02:
                continue
            dx = max(x0 - vx, 0.0, vx - x1)
            dy = max(y0 - vy, 0.0, vy - y1)
            dist = math.hypot(dx, dy)
            if dist <= vr + 0.01:
                if ref in bga_refs:
                    hit_bga = True
                elif dx == 0.0 and dy == 0.0:
                    hit_nb_in = True
                else:
                    hit_nb_edge = True
        if hit_bga:
            vip_bga += 1
        elif hit_nb_in:
            vip_nonbga_in += 1
        elif hit_nb_edge:
            vip_nonbga_edge += 1
        else:
            vip_free += 1
    print(f"[9] PLAN A VIPPO AUDIT: free={vip_free}, bga_vippo={vip_bga}, non_bga_inside={vip_nonbga_in}, non_bga_edge={vip_nonbga_edge}")

    # ------------------------------------------------------------------
    # 10. HIGH-SPEED DIFF-PAIR SKEW AUDIT
    # ------------------------------------------------------------------
    net_len = defaultdict(float)
    for (net, _), lst in nl_segs.items():
        for idx, a1, a2, _ in lst:
            net_len[net] += math.hypot(a2[0] - a1[0], a2[1] - a1[1])
    for (net, _), alst in nl_arcs.items():
        for _, _, _, _, _, alen in alst:
            net_len[net] += alen

    def _pair_stats(pairs, tol):
        ok, tot, mx = 0, 0, 0.0
        for p, n in pairs:
            if p in routed_sig_set and n in routed_sig_set:
                tot += 1
                sk = abs(net_len[p] - net_len[n])
                mx = max(mx, sk)
                if sk <= tol:
                    ok += 1
        return ok, tot, mx

    all_sig = set(sig_pads.keys())
    gtx_p, ddr_p, ethusb_p, btb_p = [], [], [], []
    seen_p = set()
    for nn in sorted(all_sig):
        if nn in seen_p:
            continue
        pn = (nn[:-2] + "_N") if nn.endswith("_P") and (nn[:-2] + "_N") in all_sig else (
            (nn[:-3] + "_DM") if nn.endswith("_DP") and (nn[:-3] + "_DM") in all_sig else None
        )
        if not pn:
            continue
        seen_p.add(nn)
        seen_p.add(pn)
        if nn.startswith("GTX1"):
            gtx_p.append((nn, pn))
        elif "DDR3_CLK" in nn or "DDR3_DQS" in nn or "PL_SYS_CLK" in nn:
            ddr_p.append((nn, pn))
        elif "PHY_MDI" in nn or "USB_DBG_D" in nn or "PD_D" in nn:
            ethusb_p.append((nn, pn))
        elif nn.startswith(("B10_L", "B11_L", "B12_L", "B13_L", "B34_L", "B35_L")):
            btb_p.append((nn, pn))

    g_ok, g_t, g_mx = _pair_stats(gtx_p, 0.15)
    d_ok, d_t, d_mx = _pair_stats(ddr_p, 0.15)
    e_ok, e_t, e_mx = _pair_stats(ethusb_p, 0.25)
    b_ok, b_t, b_mx = _pair_stats(btb_p, 0.50)
    print(
        f"[10] HIGH-SPEED DIFF SKEW: GTX(<=0.15)={g_ok}/{g_t} (max={g_mx:.2f}mm), "
        f"DDR3_CLK/DQS(<=0.15)={d_ok}/{d_t} (max={d_mx:.2f}mm), "
        f"ETH/USB(<=0.25)={e_ok}/{e_t} (max={e_mx:.2f}mm), "
        f"BTB(<=0.50)={b_ok}/{b_t} (max={b_mx:.2f}mm)"
    )

    # ------------------------------------------------------------------
    # 11. ROUTING AESTHETICS & HIGH-SPEED SI BENCHMARK (vs Antmicro FFG900)
    # ------------------------------------------------------------------
    hv_len, d45_len = 0.0, 0.0
    sig_bends_list = []
    sig_segs_by_net = defaultdict(list)
    for (net, lay), lst in nl_segs.items():
        if net in plane_nets or any(net.startswith(p) for p in pwr_prefixes):
            continue
        for idx, a1, a2, w in lst:
            if idx in gusset_ids:
                continue
            L = math.hypot(a2[0] - a1[0], a2[1] - a1[1])
            if L < 1e-4:
                continue
            ang = (math.degrees(math.atan2(a2[1] - a1[1], a2[0] - a1[0])) + 360.0) % 180.0
            if ang <= 2.0 or ang >= 178.0 or 88.0 <= ang <= 92.0:
                hv_len += L
            else:
                d45_len += L
            sig_segs_by_net[net].append((lay, a1, a2, L))
    for net, sl in sig_segs_by_net.items():
        if len(sl) < 2:
            continue
        v_angs = defaultdict(list)
        for lay, a1, a2, L in sl:
            if L < 0.05:
                continue
            ang = math.degrees(math.atan2(a2[1] - a1[1], a2[0] - a1[0]))
            v_angs[(lay, round(a1[0], 2), round(a1[1], 2))].append(ang)
            v_angs[(lay, round(a2[0], 2), round(a2[1], 2))].append((ang + 180.0) % 360.0 - 180.0)
        bends = 0
        for angs in v_angs.values():
            if len(angs) == 2:
                da = abs(angs[0] - angs[1]) % 360.0
                if da > 180.0:
                    da = 360.0 - da
                if da < 175.0:
                    bends += 1
        sig_bends_list.append(bends)
    med_bends = sorted(sig_bends_list)[len(sig_bends_list) // 2] if sig_bends_list else 0
    diag_pct = 100.0 * d45_len / max(1e-6, hv_len + d45_len)

    def _pair_coupling(pairs):
        sl_arr, cp_arr = [], []
        for p, n in pairs:
            if p not in routed_sig_set or n not in routed_sig_set:
                continue
            ps = sig_segs_by_net.get(p, ())
            ns = sig_segs_by_net.get(n, ())
            ptot = sum(s[3] for s in ps)
            if ptot < 2.0:
                continue
            n_by_l = defaultdict(list)
            for s in ns:
                n_by_l[s[0]].append(s)
            sl_l, cp_l = 0.0, 0.0
            for lay, a1, a2, L in ps:
                if lay not in n_by_l:
                    continue
                sl_l += L
                mx, my = (a1[0] + a2[0]) * 0.5, (a1[1] + a2[1]) * 0.5
                bd = 999.0
                for _, b1, b2, _ in n_by_l[lay]:
                    d = pt_seg_dist(mx, my, b1, b2)
                    if d < bd:
                        bd = d
                if bd <= 0.45:
                    cp_l += L
            sl_arr.append(100.0 * sl_l / ptot)
            cp_arr.append(100.0 * cp_l / ptot)
        if not sl_arr:
            return 0, 0.0, 0.0
        return len(sl_arr), sum(sl_arr) / len(sl_arr), sum(cp_arr) / len(cp_arr)

    gn, gsl, gcp = _pair_coupling(gtx_p)
    dn, dsl, dcp = _pair_coupling(ddr_p)
    bn, bsl, bcp = _pair_coupling(btb_p)
    print(
        f"[11] AESTHETICS & COUPLING: H/V={100.0-diag_pct:.1f}% (45deg={diag_pct:.1f}%), median_bends={med_bends}, "
        f"GTX_coup({gn})={gcp:.1f}%[sl={gsl:.1f}%], DDR_coup({dn})={dcp:.1f}%[sl={dsl:.1f}%], BTB_coup({bn})={bcp:.1f}%[sl={bsl:.1f}%]"
    )

    print("\n" + "=" * 68)
    if failures:
        print("RESULT: FAILED")
        for f in failures:
            print("  - " + f)
        return 1
    print("RESULT: ALL PCB QC GATES PASSED (0 VIOLATIONS)")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Run XC7Z045 CoreBoard PCB QC audit.")
    parser.add_argument("--pcb", default=DEFAULT_PCB, help="Path to .kicad_pcb file")
    parser.add_argument("--drc", action="store_true", help="Also run KiCad 10 CLI DRC check")
    args = parser.parse_args()
    sys.exit(run_audit(args.pcb, run_drc=args.drc))


if __name__ == "__main__":
    main()
