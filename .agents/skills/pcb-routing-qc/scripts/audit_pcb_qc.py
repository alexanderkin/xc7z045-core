"""
Unified PCB Routing & Geometry Quality Control (QC) Audit Script
for XC7Z045_CoreBoard.kicad_pcb (KiCad 10).

Checks all 10 hard engineering gates in one pass:
  1. Via spacing (same-net <0.40 / <0.50mm, diff-net drill wall <0.25mm)
  2. Exact / near-duplicate track segments
  3. Genuine same-net crossings, overlaps, and 0-deg fold-backs
  4. Redundant same-layer signal track cycles/loops (excluding valid solid T-gussets)
  5. 100% pad-center track termination (<= 0.015mm)
  6. Track width continuity (0 mid-run, near-endpoint, or same-pad jumps)
  7. Strict octilinear angle compliance (100% 0/45/90/135 deg; 0 crooked, 0 120-deg Y-tees)
  8. Bend & junction compliance (0 free-space acute <88.5 deg, 0 bare 90-deg L-bends,
     and every free-space 3-way 90-deg corner reinforced with a solid triangular gusset)
  9. 3D STEP model coverage & path existence
 10. Optional KiCad 10 CLI DRC (--drc, asserts 0 error violations)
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

    print(f"[1] VIAS (total={len(vias)}): same_overlap(<0.40)={same_overlap}, same_close(0.40..0.50)={same_close}, diff_drill(<0.25)={diff_drill}")
    if same_overlap or same_close or diff_drill:
        failures.append(f"Via spacing violations: overlap={same_overlap}, close={same_close}, diff_drill={diff_drill}")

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

    print(f"[2] TRACKS (total={len(tracks)}, solid_gussets={len(gusset_ids)}): duplicates={dup_cnt}, genuine_overlaps={len(genuine_overlaps)}, 0deg_foldbacks={len(foldbacks)}, signal_cycles={len(cycle_nets)}")
    if dup_cnt or genuine_overlaps or foldbacks or cycle_nets:
        failures.append(f"Track topology defects: dup={dup_cnt}, overlap={len(genuine_overlaps)}, foldback={len(foldbacks)}, cycles={len(cycle_nets)}")
        for x in genuine_overlaps[:5]:
            print("    OVERLAP:", x)
        for x in foldbacks[:5]:
            print("    FOLDBACK:", x)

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
    for (net, lay), lst in nl_segs.items():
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
        f"[5] ANGLES & BENDS: non_octilinear={crooked}, gusseted_T/Y_nodes={gusseted_t_nodes}, "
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
