# Prong Heads, 5 Sculpted Filigree Baskets, Tilted Halos & Seat Cutters (v4)

Synthesized from `lilivy-jewelry-studio` (`docs/settings.md`, `setting.cpp`, `cutter.cpp`), `nsheaps/ring-creator` (`heads/common.ts`, `heads/prongHeads.ts`, `heads/haloHeads.ts`), and `mrachinskiy/jewelcraft` (`prongs_mesh.py`, `cutter_mesh.py`).

---

## 1. Prong Head Engineering Standards

### Prong Styles (`ProngStyle`) & Count by Cut
- **`claw`** (eagle/petite claw — fine-jewelry default): tapered tip hugging the crown facet slope.
- **`round`** (classic bead tip): smooth hemisphere cap gripping the girdle.
- **`v_prong`** (protective chevron): two tapered arms shielding sharp corners on `princess`, `pear`, `marquise`.
- **`bezel`** (full/sculpted collar rim): continuous bezel seat wrapping the girdle (used in `dome_emerald_bezel_band`).
- **Count**:
  - `round` / `oval`: `4` prongs (`< 6.0 mm`) or `6` prongs (`>= 6.0 mm`).
  - `cushion` / `emerald` / `radiant` / `princess`: minimum `4` corner-anchored prongs.
  - `pear` (`5` typical) / `marquise` (`6` typical): anchor protective V-prongs or corner prongs on sharp points first.

### Automatic Prong Wire Diameter (`wireMm`)
`wireMm = clamp(0.55 + 0.07 * sqrt(L * W), 0.50, 1.35)`
- Melee (`<= 3.0 mm`): `0.50–0.60 mm`
- `1 ct` (`6.5 mm` round): `~0.92–1.00 mm`
- `7×8 mm` cushion (`~2 ct`): `~0.95–1.10 mm`
- Large stones (`>= 10 mm`): `1.20–1.35 mm`

### Prong Placement & Dual-Mode Tips
- **Girdle Bite Offset**: `off = min(2.4 * r, (0.60 * r) / max(0.30, sin(halfAngle)))` (`20%–35%` overlap).
- **Finished Mode**: `claw` / `round` / `v_prong` / `bezel` hugging the crown facets cleanly.
- **Casting Mode**: Upright extended casting prongs (`立爪`), `+0.55–1.0 mm` above girdle (`+1.0 × wireMm`), domed tops for bench setter burring and folding.

---

## 2. Five Sculpted Filigree Baskets (`BasketStyle` v4)

Replace generic cylindrical walls or thick slabs with one of **5 fine-jewelry open-work gallery baskets**, tuned smoothly via **`curve_factor: 0.0 .. 1.0`** (`0.0` straight architectural wall → `1.0` full voluptuous petal curve):

| `BasketStyle` | 中文名 | Structural Motif & Best Use |
| :--- | :--- | :--- |
| `shared_wire` | 共爪丝 | Clean shared vertical/tapered wires + slender tubular gallery rail; classic 3/5/7-stone & emerald cuts |
| `petal_wire` | 花瓣丝 | Swept lotus-petal curved wire ribs rising symmetrically to each prong (hero `spinel_double_halo_7x8` default) |
| `cross_wire` | 交叉丝 | Interlacing trellis/X-arch filigree rails maximizing side-light entry on round & princess solitaires |
| `arch_window` | 拱窗 | Sculpted cathedral arch window gallery framing open light apertures underneath the pavilion |
| `petal_side` | 花瓣侧托 | Pronounced bowed side-petal gallery embracing cushion/oval colored stones (`curve_factor ~ 0.60–0.75`) |

- **Tubular Gallery Rail**: `rail_dia = 0.62–0.70 × prong_dia` (min `0.35 mm`), placed strictly on the ruled surface between girdle offset and lower seat ring so pavilion clearance stays clean.
- **Legacy Aliases**: Auto-map v3 `"open_gallery" -> "petal_wire"`, `"cathedral_rail" -> "shared_wire"`, `"tulip" -> "arch_window"`.

---

## 3. Tilted Single & Double Halos (v4)

### Flower-Like Outward Tilt (`tilt_deg`)
Instead of flat 0° pancake slabs, incline halo stones outward along the dome normal so the halo radiates like a blossom:
- **Inner Halo (`B1..Bn`)**: default **`tilt_deg = 14.0°`** (`12°–16°` typical), radial gap `0.28–0.35 mm`, `z_drop_mm = 0.32–0.45 mm`.
- **Outer Halo (`D1..Dn`)**: default **`tilt_deg = 24.0°`** (`20°–28°` typical), chained directly outside the inner halo, additional drop (`z_drop_mm = 0.72–0.85 mm`) creating a lush tiered crown silhouette.
- **Optional Override**: `stone_count_override: Optional[int]` lets factories lock exact stone counts; `None` solves automatically via true 3D chord spacing.

### Halo Setting Styles (`HaloSettingStyle`) & Outer Contour (`HaloEdgeStyle`)
- **`setting_style`**:
  - `shared_prong` (共爪 — default airy halo sparkle)
  - `independent_prong` (独立爪 — vintage micro-claws per stone)
  - `bezel` (圆筒包边 — protective contemporary rim)
  - `petal` (花瓣边 — scalloped floral outer cup)
- **`edge_style`**:
  - `none` (clean continuous rim)
  - `scallop` (扇贝波浪边)
  - `quatrefoil` (四叶草雕边)

### Exact Shared Bead Alignment & Zero Clipping
1. **True Straight-Line Chord Distance**: Pack melee stones by straight-line chord (`d + gap`), never arc length alone, so tight corners never clip.
2. **Pythagoras Circle-Circle Tangent Beads** (round melee): `half_dist = sqrt(max(0, (r_stone + r_b - overlap)^2 - (L/2)^2))` with `overlap = 0.16 * r_b`; Union-Find merge corner beads closer than `0.75 * bead_dia`.
3. **Baguette Corner Beads**: Compute directly from adjacent placed trapezoid corner vertices (`quad[k]`, `quad[k+1]`), offset cleanly along outward/inward bisector.
4. **Main-Prong Clearance**: Keep `inner_halo_radial_gap >= r_prong * 1.45` (or drop inner halo `z_drop >= 0.45 mm`) so main prongs never impale inner halo stones.

---

## 4. Lacy Open-Window Casting Seats & Azure Cutters

Every stone in **Casting Mode** subtracts a 3-zone cutter (`Handle + Curved Bearing Seat + Open-Window Azure`):
1. **Upper Clearance / Handle (`+0.15..+0.25 mm` above girdle)**: crisp bearing notch (`+0.03..+0.05 mm` radial oversize).
2. **Curved Bearing Seat**: follows the tilted stone's local frame so stones seat squarely without rocking.
3. **Delicate Lacy Open-Window Wash-Hole (`镂空窗格 / 洗孔`)**: `62%–68%` through-aperture (or scaled trapezoid for tapered baguettes) piercing the U-channel seat cleanly while leaving `>= 0.42 mm` wall margin on rims and bridges between adjacent azures so `connected_components == 1` and `non_manifold_edges == 0`.

---

## 5. Industrial Engineering Standards: Meet-Point, 6 Setting Topologies & SDF Clearance (v1.0)

Distilled from [jewelry_parametric_modeling_and_engineering_manual_v1.md](file:///d:/Gemini/珠宝建模设计/jewelry_parametric_modeling_and_engineering_manual_v1.md) (Ch. 2.1.2, 3.3, 4.1–4.2 & 6.2).

### 5.1 Meet-Point Faceting & Pavilion Critical-Angle Constraint (Ch. 2.1.1–2.1.2)
Every convex faceted stone is defined by outward half-spaces $\mathbf{n}_k \cdot \mathbf{p} \le d_k$, with meet-point intercept locked by $d_k = \mathbf{n}_k \cdot \mathbf{p}_{\text{meet}}$ where $\mathbf{n}_k^{\text{crown}} = (\sin\alpha_k\cos\phi_k,\ \sin\alpha_k\sin\phi_k,\ +\cos\alpha_k)$ and $\mathbf{n}_k^{\text{pav}} = (\sin\alpha_k\cos\phi_k,\ \sin\alpha_k\sin\phi_k,\ -\cos\alpha_k)$.

To achieve dual TIR bounce and prevent **windowing (`漏窗`)** or **extinction (`闭色`)**, pavilion angle $\alpha_p$ must satisfy:
$$\theta_c < \alpha_p < 45^\circ + \frac{1}{2}\arcsin\left(\frac{\sin\alpha_c}{n}\right), \qquad \theta_c = \arcsin\left(\frac{1}{n}\right)$$
- **Diamond** ($n=2.418, \theta_c=24.4^\circ$): $\alpha_p \in [40.6^\circ, 41.0^\circ]$, $\alpha_c \in [34.0^\circ, 35.0^\circ]$.
- **Corundum / Spinel** ($n \approx 1.72\text{–}1.77, \theta_c \approx 34.4^\circ\text{–}35.6^\circ$): $\alpha_p \in [41^\circ, 43^\circ]$, $\alpha_c \in [32^\circ, 38^\circ]$.
- **Beryl / Emerald / Aquamarine** ($n \approx 1.577, \theta_c=39.4^\circ$): $\alpha_p \ge 41^\circ\text{–}43^\circ$ (below `39.4°` causes direct dead-gray window leakage!).

### 5.2 Six Industrial Setting Topologies & Seat-Cut Tolerances (Ch. 3.3)

| Setting Type | Core Topology | Bearing Seat (`吃口`) Geometry | Mandatory Safety Guardrails |
| :--- | :--- | :--- | :--- |
| **Claw / Prong (`爪镶`)** | 4/6/8 tapered prongs + gallery rail | Seat depth **`25%–35%`** of prong dia (max `40%`); upper slope matches $\alpha_c$, lower $\alpha_p$ | Finished tip `0.35–0.60 mm` over girdle; casting stub `+0.8–1.5 mm`; **V-prong** mandatory on sharp points |
| **Shared Prong (`共爪`)** | Shared round/oval wire gripping 2 adjacent stones | Symmetrical **`20%–25%`** notches per side; keep **`>= 50%`** solid core | Size wire `+15%–20%` larger than single prong; stone gap `0.15–0.25 mm` to avoid cutting through wire |
| **Bezel (`包镶`)** | Continuous collar wall + inner bearing shelf | Inner dia = $D_{\text{stone}} + 0.05\text{–}0.10\,\text{mm}$; shelf width `0.25–0.40 mm` | Wall `0.45–0.80 mm` (taper rim to `0.30–0.45 mm` for burnishing); height `0.40–0.65 mm` above girdle |
| **Micro-Pavé (`微镶/钉镶`)** | 4 tiny beads + side guard walls + honeycomb azure | Girdle sunk `0.10–0.15 mm` below rim; French-cut side V-notches expose girdle light | Bead dia `0.35–0.55 mm`; guard wall `>= 0.35–0.50 mm`; azure bore **`60%–70%`** of stone dia |
| **Channel (`轨道镶`)** | Dual parallel walls + inner ledge | Inner V-grooves `0.25–0.35 mm` deep matching girdle; top rim `>= 0.50 mm` | Outer side wall **`>= 0.65–0.85 mm`** against sizing stress; `0.05 mm` chip buffer between stones |
| **Invisible (`无边隐秘镶`)** | Under-girdle groove + hidden T/cross rail | Groove `0.40–0.60 mm` below girdle, `0.35 mm` wide × `0.35 mm` deep (`±0.02 mm` tol) | Requires calibrated `±0.02 mm` cut tolerance and rigid locked outer perimeter frame |

> [!WARNING]
> **Brittle Gemstone V-Prong Rule (Ch. 6.2)**: **Emerald, Aquamarine, Tanzanite, Topaz, Opal, and Zircon** exhibit cleavage or low fracture toughness. Never apply direct compressive pressure onto sharp corners — enforce **V-prongs or twin corner round prongs** on emerald-cut, princess, pear, and marquise tips, and cut exact girdle-matching seats (zero press-fit interference!).

### 5.3 Vertical Height Stack-Up & Gem-Metal Forbidden-Zone SDF Check (Ch. 4.1–4.2)
Let ring bore center sit at origin with finger radius $R_{\text{inner}} = D_{\text{inner}} / 2$ and head axis $+Y$:
- **Closed Bridge (`完整内圈薄桥位`)**: $Y_{\text{bridgeTop}} = R_{\text{inner}} + T_{\text{bridge}}$ ($1.0\text{–}1.3\,\text{mm}$), $Y_{\text{culet}} = Y_{\text{bridgeTop}} + C_{\text{safe}}$ ($C_{\text{safe}} \in [0.30, 0.50]\,\text{mm}$).
- **Open Under-Gallery (`高定透光开口`, halo/large colored stones)**: Mandatory anti-poke redline:
  $$Y_{\text{culet}} \ge R_{\text{inner}} + 0.50\,\text{mm}$$
- **Head Height Ergonomics**: Daily wear `4.5–7.5 mm`; large `>3 ct` halo rings `7.0–10.5 mm` (`> 11 mm` risks top-heavy spinning).
- **Halo Culet Bore Guard**: $Y_{\text{haloCulet}} \ge \sqrt{R_{\text{inner}}^2 - x^2} + 0.40\,\text{mm}$.
- **Convex Polyhedron SDF Collision Check**: For every metal vertex transformed to stone local coords $\mathbf{p}$:
  $$\Phi_{\text{gem}}(\mathbf{p}) = \max_{k=1,\dots,M}\left(\mathbf{n}_k \cdot \mathbf{p} - d_k\right)$$
  - **Forbidden Zone (Zero Tolerance)**: Table zone ($y > Y_{\text{girdleTop}} + 0.30\,\text{mm}$), deep pavilion ($y < Y_{\text{girdleBot}} - 0.35\,\text{mm}$), and entire shank body. Any point with $\Phi_{\text{gem}}(\mathbf{p}) < -0.02\,\text{mm}$ is a **FATAL INTERFERENCE** blocking export.
  - **Allowed Bearing Zone**: Strictly within $y \in [Y_{\text{girdleBot}} - 0.35\,\text{mm},\ Y_{\text{girdleTop}} + 0.30\,\text{mm}]$ on prongs/bezels prior to casting seat boolean subtraction (`0.15–0.35 mm` bite).

---

## 6. Gallery / Basket Manufacturing & Parametric CAD Spec (v1.0 — `gallery_cad_v1_0.md`)

Enforced on all Solitaire, Three-Stone, Halo, and Cluster builds in `ring_builder.py`, `layout_solver.py`, and `mesh_audit.py`:

### 6.1 Metal-Aware Pre-Casting CAD Dimension Redlines
| Structure | 18K Gold CAD | PT950 Platinum CAD | Failure / Manufacturing Rule |
| :--- | :---: | :---: | :--- |
| **Gallery Rail thickness** | `0.85–1.10 mm` | `1.00–1.25 mm` | Locks prong roots against splay (`>= 0.75 mm` absolute floor) |
| **Double-Rail clear slit** | `>= 0.40 mm` | `>= 0.45 mm` | Prevents investment plaster collapse between rails |
| **Culet clearance** | `>= 0.50 mm` | `>= 0.55 mm` | Shortest distance from every stone culet to finger bore / bridge top |
| **Under-Bridge radial thick** | `1.20–1.60 mm` | `1.35–1.75 mm` | Resists hoop bending (`>= 1.00 mm` ultra-light floor) |
| **Azuring wall width** | `>= 0.50 mm` | `>= 0.60 mm` | Inter-hole web thickness against casting break / polish-through |
| **Azuring hole diameter** | `>= 0.45 mm` | `>= 0.50 mm` | Hole depth strictly **`<= 2 × hole diameter`** (prevents plaster core break) |
| **Bearing support shelf** | `0.15 mm` | `0.15 mm` | Inner 45° beveled bearing seat on Upper Bearing Rail |
| **Boolean overlap** | `>= 0.15 mm` | `>= 0.15 mm` | Mandatory interpenetration at every prong/rail/bridge/shoulder joint |

### 6.2 Mandatory Geometry & Topology Rules
1. **Double Gallery & Tapered Basket**:
   - **Upper Bearing Rail**: `0.30–0.50 mm` below main girdle, offset from stone outline with **45° inner beveled seat** + rounded-rect/D-shape outer profile (`0.08–0.15 mm` micro-bevel; **never raw sharp rectangles or plain round pipes**).
   - **Lower Gallery Rail**: Lower pavilion (`0.20–0.40 mm` above culet, never sealing culet), tapered inward along pavilion angle (`上宽下收`).
   - **Prongs**: Anchor from lower rail/under-bridge through upper rail (`>= 0.15 mm` overlap); radial girdle overlap `15%–20%`; boolean seat-cut depth strictly **`<= 25%`** of prong diameter; casting prongs extend `0.60–1.00 mm` above girdle.
2. **Side-Stone Miniature Baskets & True Open Azuring**:
   - Never use solid placeholder blocks under side stones. Build scaled miniature double-rail baskets with cut-matched open beveled azuring holes (trapezoid for baguettes, circular/beveled for rounds) and `>= 0.50 mm` (`0.60 mm` PT950) walls.
   - Main-to-side basket outer clearance `>= 0.40 mm` OR smooth sculpted bridge fusion (no `< 0.25 mm` dead crevices).
3. **Three-Stone Arch Envelope & C² RMF Cathedral Shoulders**:
   - Side-stone tables sit **`0.80–1.50 mm`** below main table with **`10°–18°`** outward tilt along the hoop to form a smooth arched crown silhouette.
   - Main lower gallery rail is firmly seated on a curved **Under-Bridge** spanning the hoop top (with open beveled azure aperture under culets).
   - Shoulders sweep via **C² spline + Wang et al. (2008) RMF** matching shank profile with `0.15–0.25 mm` blended shoulder-to-gallery transition (zero blunt hard-welded blocks).
4. **Boolean Pipeline Order**: `(Shank ∪ Bridge ∪ Shoulders) ∪ (Gallery Rails ∪ Struts ∪ Side Baskets) ∪ Prongs − (Azuring Cutters ∪ Seat Cutters) − Finger Bore` → assert `watertight`, `comp=1`, `nm=0`, `SDF penetration == 0.0000 mm`.
5. **Mandatory `mesh_audit.py` Structural Gates**:
   - `CHECK_GALLERY_SUPPORT`: mid-pavilion horizontal slice (`0.35 mm` below girdle to `0.20 mm` above culet) circumferential coverage + dual-tier rail & bridge support check.
   - `CHECK_AZURING_OPENING`: axial raycast under every non-bezel stone verifying unobstructed open light hole (catches solid side-stone blocks).
   - `CHECK_CULET_AND_BRIDGE`: verifies `d_culet >= 0.50 mm` (`0.55 mm` PT950) across **all** main & cluster side stones.
   - Gray-clay inspection sign-off (`正视 + 侧视 + 斜45°局部放大`) required before syncing to main.
