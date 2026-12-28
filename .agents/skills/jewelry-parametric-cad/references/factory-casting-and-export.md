# Dual-Version Casting, 2-Page A4 PDF, Two-Tone Maps, ZIP & 8-Item QA (v4)

Synthesized from fine-jewelry manufacturing workflows (`MeetJewelry`, `lilivy-jewelry-studio` ADR027/ADR028, `jewelcraft` design report & gem map).

---

## 1. Dual-Version Output Architecture & Split-Screen Curtain ("一次设计，两个版本")

Drive both builds from the exact same `RingSpec` v4 JSON + `LayoutResult`:

| Attribute | Finished Presentation Version | Factory Casting Version |
| :--- | :--- | :--- |
| **Audience** | Customer closing at storefront / web | Wax 3D printing (DLP/SLA) & lost-wax casting factory |
| **Gemstones** | Visible, flat-faceted, TIR/dispersion shader | Removed completely |
| **Prongs** | Bent inward (`claw` / `round` / `v_prong` / `bezel`) | Straight upright (`立爪`), `+0.55–1.0 mm` taller |
| **Seats & Azures** | Clean seats below crown | Curved bearing seats + lacy open-window wash-holes (`镂空窗格`) |
| **Finger Bore** | Clean interior | Strictly boolean-subtracted cylinder of exact `R_in` |
| **Scale** | `1.000` (nominal finished mm) | `1.000 + shrinkage_pct / 100` |
| **Live Viewport** | Dark burgundy stage + `2400px` photo capture | Real-time **Scissor split-screen `成品 | 倒模` curtain** |

---

## 2. Precious Metal Densities, Shrinkage & Wax Weight

| Alloy ID | Name | Density (`g/cm³`) | Default Shrinkage | Quote Loss Factor |
| :--- | :--- | :--- | :--- | :--- |
| `PT950` | PT950 铂金 | `20.10` | `1.5%` | `1.12–1.15×` |
| `AU750_W` | 18K 白金 | `15.50` | `1.8%` | `1.10–1.12×` |
| `AU750_Y` | 18K 黄金 | `15.50` | `1.8%` | `1.10–1.12×` |
| `AU750_R` | 18K 玫瑰金 | `15.10` | `1.8%` | `1.10–1.12×` |
| `AG925` | S925 纯银 | `10.36` | `2.0%` | `1.10×` |

- **Finished Metal Weight**: `(finished_volume_mm3 / 1000.0) * metal.density`
- **Casting Metal Weight**: scaled solid volume × `metal.density`
- **Wax Weight (`wax_weight_g`)**: `casting_volume_mm3 * 0.00105` g/mm³ (SLA/DLP castable wax resin density `1.05 g/cm³`).

---

## 3. Guaranteed Watertight Pipeline & Non-Destructive Blender Polish

1. Construct analytical components in `Build123d` / `Manifold3D`, export `.step`, `.glb`, `.stl`, `.3mf`.
2. In Blender (`polish_all_presets.py` & `render_dynamic.py`):
   - **Non-Destructive Topology Rule**: Check `nm_before = sum(not e.is_manifold)` first. **Only** run `bmesh.ops.remove_doubles(dist=1e-6)` when `nm_before > 0` so Manifold3D's crisp `0`-non-manifold edges are never collapsed into micro-slivers!
   - Recalculate outward normals, verify `bad_contiguous_edges == 0` and `zero_area_faces == 0`.
   - Smooth shade metal (`rough = 0.055` polished, `0.18` satin); flat shade gemstones.
   - Export `finished_polished.glb` and `casting_polished.stl` in native mm.

---

## 4. Mandatory 8-Item Automated QA Gate (`AuditResult.checks`)

Every built ring returns 8 explicit checks (`{id, label_zh, passed, value, target}`):

| # | `id` | `label_zh` | Gate Target |
| :--- | :--- | :--- | :--- |
| 1 | `watertight` | 水密流形校验 | `is_watertight == True` |
| 2 | `single_component` | 金属单连通体（防断裂） | `connected_components == 1` |
| 3 | `non_manifold` | 零非流形边 | `non_manifold_edges == 0` |
| 4 | `stone_clipping` | 宝石 3D 零穿模 | `stone_clipping_pairs == 0` |
| 5 | `finger_bore` | 指圈内壁零入侵 | `finger_bore_intrusion_mm <= 0.05 mm` |
| 6 | `min_wall` | 最小壁厚/戒底厚度达标 | `>= 1.1 mm` |
| 7 | `prong_ratio` | 主爪与主石比例安全 | trade safe ratio |
| 8 | `shrinkage` | 倒模缩水补偿范围校验 | `0% – 3%` |

---

## 5. Factory Deliverables: 2-Page A4 PDF, Symmetry Two-Tone Map & ZIP Pack

1. **A4 Two-Page Production PDF (`production_sheet.pdf` via `matplotlib PdfPages`)** + dual-page high-res PNGs (`production_page1.png`, `production_page2.png`):
   - **Page 1**: 5-view orthographic + isometric casting layout with crisp engineering dimension arrows (`内径 Ø`, `顶高`, `底厚`, `戒肩宽`, `台面`, `围石高度`), plus standardized **`MJ-XXXXXXXX` title block** reporting finished metal weight, casting metal weight, wax weight, HK/US size, circumference, and shrinkage %.
   - **Page 2**: **Symmetry Two-Tone Stone Map** — faded left half for clarity, right half color-coded (**light blue** inner tapered baguettes `B1..Bn`, **light green** outer round melee `D1..Dn`), **red axis centerline**, side-shank stone strip (`S1..Sk`), and complete grouped stone BOM table.
2. **Live Ortho 2D SVG Dimension Overlay (`DimensionOverlay2D.tsx`)**:
   - When switching viewport to **Front / Top / Side / Back**, transition to clean light technical background and overlay exact ladder dimensions from `elevation_levels_mm`: `main_table`, `metal_rim`, `inner_halo_table`, `outer_halo_table`, `bore_ref: 0.0`, `culet_offset`, `total_width_mm`, `total_height_mm`, `shank_thickness_side_mm`.
3. **CAD Map & Procurement Files**:
   - Layered `.dxf` (`CENTERLINES`, `OUTLINE_METAL`, `STONES_MAIN`, `STONES_HALO_INNER`, `STONES_HALO_OUTER`, `STONES_SHANK`, `LABELS`) + `.svg`.
   - UTF-8-SIG `.csv` stone BOM + `report.json` + `ring_spec.json`.
4. **One-Click Factory ZIP (`GET /api/jobs/{job_id}/production_pack.zip`)**:
   - Packages `production_sheet.pdf` + `.stl` + `.3mf` + `.dxf` + `.csv` + `.json` for instant factory handoff.

---

## 6. Santa Fe Symposium Metallurgy, Shrinkage Decoupling & 3D-Print Gate (v1.0)

Distilled from [jewelry_parametric_modeling_and_engineering_manual_v1.md](file:///d:/Gemini/珠宝建模设计/jewelry_parametric_modeling_and_engineering_manual_v1.md) (Ch. 4.3, 6.4, 7.1–7.2 & 8.1).

### 6.1 Precious Metal Metallurgy & Wax/Resin Conversion Ratios (Ch. 7.1)
Reference conversion bases: **injection casting wax = `0.96 g/cm³`**, **3D-printable castable resin = `1.12 g/cm³`** (ash `< 0.02%`). Net weight: $M_{\text{net}} = (V_{\text{CAD}}\,\rho / 1000)(1 - \eta_{\text{polish}})$; gross tree weight adds sprue allowance $\eta_{\text{sprue}} \approx 25\%\text{–}40\%$.

| Alloy | Density (`g/cm³`) | Wax→Metal (`ρ/0.96`) | Resin→Metal (`ρ/1.12`) | Solidification Shrinkage |
| :--- | :---: | :---: | :---: | :---: |
| **PT950-Ru (95Pt/5Ru)** | `20.70` | `21.56×` | `18.48×` | `1.8–2.2%` |
| **PT950-Co (95Pt/5Co)** | `20.10` | `20.94×` | `17.95×` | `1.6–2.0%` |
| **PT900-Ir (90Pt/10Ir)** | `21.55` | `22.45×` | `19.24×` | `1.8–2.2%` |
| **Au999 (24K)** | `19.32` | `20.12×` | `17.25×` | `1.5–1.8%` |
| **18K Yellow (Au750-Y)** | `15.58` | `16.23×` | `13.91×` | `1.2–1.5%` |
| **18K Rose (Au750-R)** | `15.15` | `15.78×` | `13.53×` | `1.2–1.5%` |
| **18K White-Pd (Au750-W)** | `15.95` | `16.61×` | `14.24×` | `1.3–1.6%` |
| **18K White-Ni (Au750-W)** | `14.80` | `15.42×` | `13.21×` | `1.2–1.5%` |
| **14K Yellow / Rose / White** | `13.05 / 12.95 / 12.80` | `13.59 / 13.49 / 13.33×` | `11.65 / 11.56 / 11.43×` | `1.2–1.5%` |
| **S925 Silver (+20% min walls)** | `10.36` | `10.79×` | `9.25×` | `1.5–2.0%` |

### 6.2 Decoupled Shrinkage Compensation vs. Cubic Volume Inflation Law (Ch. 7.2)

| Production Path | Mold/Print Shrinkage | Metal Shrinkage | Total Linear Shrinkage |
| :--- | :---: | :---: | :---: |
| **Direct 3D Wax Printing** | `0.0–0.3%` | `1.2–1.8%` | **`1.5–2.0%`** |
| **Direct SLA/DLP Castable Resin** | `0.3–0.8%` | `1.2–1.8%` | **`1.8–2.5%`** |
| **RTV Liquid Silicone Mold** | `0.0–0.25%` | `1.2–1.8%` | **`1.5–2.2%`** |
| **LTV Low-Temp Mold (70–90°C)** | `0.65–1.40%` | `1.2–1.8%` | **`2.2–3.2%`** |
| **HTV High-Temp Rubber (150–170°C)** | `3.50–3.66%` | `1.2–1.8%` | **`4.5–5.5%`** (silver master only) |

> [!CAUTION]
> **Cubic Volume Inflation Law**: Uniformly scaling a CAD mesh by $(1+s)$ inflates metal mass and cost by $(1+s)^3$: **`+2%` → `+6.12%` weight**, **`+3%` → `+9.27%`**, **`+5%` → `+15.76%`** (a `7.00 g` 14K ring jumps to `8.10 g`!). Prefer **decoupled parametric compensation**: scale inner bore via $D_{\text{CAD}} = D_{\text{final}}/(1 - s_{\text{total}})$ minus `~0.15 mm` inner polish gain, add fixed polishing allowance to walls/prongs (never uniform scale!), and compensate stone seats to measured naked-stone calipers.

### 6.3 Polishing Loss Allowances (Ch. 6.4)
Filing, sanding, magnetic tumbling, and buffing remove **`4%–8%` total net metal weight**:
- **Outer shank & walls**: add **`+0.15–0.20 mm`** above finished target thickness (`0.10–0.18 mm` loss per side).
- **Inner bore**: loses `0.08–0.15 mm` per side → finished bore opens **`+0.16–0.30 mm`** (~half HK size).
- **Prongs**: pre-add **`+0.15 mm`** diameter (`0.10–0.15 mm` polish loss) and **`+0.80–1.50 mm`** casting height stub.
- **Micro-pavé seat holes**: keep CAD bores **`0.05–0.10 mm` undersized** so bench setters ream exact bearing seats with setting burs.

### 6.4 3D-Printing Mesh Tolerance & Slice Spec (Ch. 8.1)
- **Units**: strictly `mm`, identity transform (`Scale == 1.0`).
- **Chordal Tolerance**: **`<= 0.005 mm`** (hard ceiling `0.01 mm`) to eliminate faceting on mirror shanks.
- **Max Angle Tolerance**: **`<= 5°`** (`2°–3°` recommended on smooth curved shanks).
- **Triangle Budget**: `50,000 – 300,000` triangles (`> 1,000,000` wastes slicer memory without physical gain).
- **Min Print Feature / Gap**: embossed/raised lines `>= 0.30 mm`, gaps/grooves `>= 0.25 mm` (`>= 8–10×` DLP pixel size).
- **Sprues (`水口`)**: attach `2.5–3.5 mm` main sprue strictly to the **thickest section** (bottom shank or heavy under-gallery) to prevent shrinkage porosity.

### 6.5 Six-Point Watertight 2-Manifold Topology Assertions (Botsch et al. 2010, Ch. 4.3)
1. **Edge-Manifold & Watertight**: `boundary_edges == 0`, `non_manifold_edges == 0`; every undirected edge maps to exactly 2 opposite half-edges.
2. **Vertex-Manifold**: every vertex 1-ring forms a single closed disk (`pinch_vertices == 0`).
3. **Outward Consistent Normals & Positive Signed Volume**: $V = \frac{1}{6}\sum_f \mathbf{v}_{f,0}\cdot(\mathbf{v}_{f,1}\times\mathbf{v}_{f,2}) > 0$.
4. **Euler-Poincaré Consistency**: per connected component, $V - E + F = 2(1 - g)$ with integer genus $g \ge 0$ (`g = 1` simple ring band; `g = 1 + k` ring with `k` open azure windows).
5. **Zero Self-Intersections & Degenerate Faces**: `self_intersections == 0`, triangle area $A_f > 10^{-6}\,\text{mm}^2$, zero duplicate coincident vertices.
6. **Medial-Axis Wall Thickness Check**: raycast along $-\mathbf{n}_f$ across the mesh to verify wall thickness never breaches alloy casting minimums (Ch. 6.1).
