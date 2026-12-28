# 5 Ring Profiles, HK Half-Sizes, Shoulders & Multi-Row Pavé (v4)

Synthesized from `lilivy-jewelry-studio` (`ring_profile.cpp`, `docs/settings.md §Pavé`) and `nsheaps/ring-creator` (`shanks/stoneShanks.ts`, `shanks/structuredShanks.ts`).

---

## 1. Hong Kong / China Half-Size Table (`HK_RING_SIZES_INFO`)

Support **`hk_size: float`** from **`6.0` to `24.0` in `0.5` increments** (e.g., `12.0`, `12.5`, `13.5`, `14.0`, `14.5`, `15.5`). Each entry exposes:
- `hk`: numeric HK size (`14.0`)
- `diameter_mm`: exact inner bore diameter (`16.84 mm` for HK 14)
- `circumference_mm`: inner finger circumference (`52.9 mm`)
- `us`: corresponding US ring size (`6.5`)

Always keep the finger bore strictly subtracted in **Casting Mode** with `finger_bore_intrusion_mm <= 0.05 mm`.

---

## 2. Five Standard Ring Cross-Section Profiles (`ShankProfile` v4)

All profiles sit on `R_in = inner_diameter / 2` with width `w` along finger axis and radial thickness `t` (`t <= 2.0 * w`).

| `ShankProfile` | 中文名 | Inside (finger contact) | Side Wall | Outside | Best Use |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `comfort` | 圆弧 | Domed (`0.25 * t` edge rise) | `max(0.50*t, t - w/2)` | Smooth dome | Default fine-jewelry halo & solitaire rings |
| `flat` | 平面 | Comfort/slightly domed | Full `1.0 * t` | Crisp flat | Architectural emerald & 3-stone rings |
| `knife` | 刀锋 | Flat/gentle comfort | `0.333 * t` | Sharp ridge | Classic Tiffany-style solitaires (`princess_knife_solitaire`) |
| `domed` | 饱满弧面 | Smooth comfort | `max(0.375*t, t - w/2)` | High full dome | Wide gold bezel bands & double-row pavé (`3.4–3.6 mm` wide) |
| `flat_rim` | 平边框 | Comfort | Full wall w/ raised side rails | Recessed flat bed | Channel-set eternity bands (`channel_baguette_eternity`) |

### Smooth Taper & Factory Minimums
- Blend smoothly from `shoulder` (`theta = 0`) to `bottom` (`theta = pi`) over `60°–75°`.
- **Minimum Wall Thickness QA Gate**: `bottom_thickness_mm >= 1.1 mm` (recommended `1.50–1.80 mm` for PT950/18K longevity); `shoulder_thickness_mm >= 1.90–2.35 mm` for micro-pavé seats so azures never breach the finger bore.

---

## 3. Three Shoulder Architectures (`ShoulderStyle` v4)

| `ShoulderStyle` | 中文名 | Geometry Strategy |
| :--- | :--- | :--- |
| `direct` | 直接连接 | Band terminates tangentially into the halo/basket under-gallery with smooth fillet blending |
| `cathedral` | 教堂肩 | Cubic Bézier arches leave band tangentially at `42°–50°` and taper smoothly (`nose = sqrt(1 - x^2)` over final `18%`) to embrace the basket |
| `split` | 分叉 | Single bottom shank splits gracefully around `50°–60°` into two diverging arms creating an airy light window flanking the head |

---

## 4. Side Stones: 4 Setting Styles, 2 Patterns, Graduated & Multi-Row Pavé

### Four Side Setting Styles (`SideSettingStyle`)
- **`pave_shared`** (微镶共爪 — default): bright-cut trough with low-profile shared domed beads (`0.38–0.44 mm`).
- **`cylinder_shared`** (圆筒共爪): sculpted individual cylindrical seat walls joined by shared beads (ideal for lace alternating bands).
- **`bead`** (起钉): classic framed bead-set bright-cut channel with corner grain beads.
- **`channel`** (槽镶): continuous parallel raised rims (`flat_rim` profile) gripping stone girdles cleanly without top beads.

### Two Side Patterns (`SidePattern`)
- **`uniform`** (同款排列): uniform round melee sequence along the shoulder arc.
- **`marquise_round`** (马眼夹圆): alternating delicate marquise-and-round lace motif (`marquise_round_lace_band`).

### Graduated Sizing & Multi-Row Pavé
- **Graduated Taper (`side_end_diameter_mm`)**: linearly interpolate stone diameter from `side_stone_diameter_mm` (near shoulder/head) down to `side_end_diameter_mm` (outer shank stop) so stones taper organically with the band.
- **Multi-Row Pavé (`side_rows: 1..3`)**: pack 1, 2, or 3 parallel staggered rows across wide `domed` shanks (`shoulder_width_mm >= rows * d + 0.65 mm`).
- **Bright-Cut Trough & Pole Rule**: Keep side rims `>= 0.25–0.30 mm` wide, rotate sphere poles `45°` off surface normal before Manifold/OCCT union, and stop stones before `105°–110°` from top for wearing comfort.

---

## 5. Computational Geometry & Ergonomic Manual Standards (v1.0)

Distilled from [jewelry_parametric_modeling_and_engineering_manual_v1.md](file:///d:/Gemini/珠宝建模设计/jewelry_parametric_modeling_and_engineering_manual_v1.md) (Ch. 1.2, 1.3 & 5.1).

### 5.1 Wang et al. (ACM TOG 2008) Double Reflection RMF (Bishop Frame)
Never sweep shanks, split arms, or curved prongs along a **Frenet-Serret frame** (undefined at straight segments $\kappa = 0$ and flips $180^\circ$ at inflection points, twisting meshes into non-manifold knots). Use the **$O(h^4)$ Double Reflection Rotation Minimizing Frame**:

Given frame $(\mathbf{t}_i, \mathbf{r}_i, \mathbf{s}_i)$ at spine point $\mathbf{x}_i$ ($\mathbf{t}_i$ unit tangent, $\mathbf{s}_i = \mathbf{t}_i \times \mathbf{r}_i$):
1. **First reflection** ($\mathbf{v}_1 = \mathbf{x}_{i+1} - \mathbf{x}_i$, $c_1 = \mathbf{v}_1 \cdot \mathbf{v}_1$):
   $$\mathbf{r}_i^L = \mathbf{r}_i - \frac{2}{c_1}(\mathbf{v}_1 \cdot \mathbf{r}_i)\mathbf{v}_1, \qquad \mathbf{t}_i^L = \mathbf{t}_i - \frac{2}{c_1}(\mathbf{v}_1 \cdot \mathbf{t}_i)\mathbf{v}_1$$
2. **Second reflection** ($\mathbf{v}_2 = \mathbf{t}_{i+1} - \mathbf{t}_i^L$, $c_2 = \mathbf{v}_2 \cdot \mathbf{v}_2$):
   $$\mathbf{r}_{i+1} = \mathbf{r}_i^L - \frac{2}{c_2}(\mathbf{v}_2 \cdot \mathbf{r}_i^L)\mathbf{v}_2, \qquad \mathbf{s}_{i+1} = \mathbf{t}_{i+1} \times \mathbf{r}_{i+1}$$
3. **Closed-loop holonomy twist correction**: For closed rings ($\mathbf{x}_N = \mathbf{x}_0$), if $\mathbf{r}_N$ diverges from $\mathbf{r}_0$ by total holonomy angle $\Delta\psi$, counter-rotate each frame linearly along arc length $s_i$ by $-(s_i / L_{\text{total}})\Delta\psi$ for seamless closure.

### 5.2 Superellipse / Lamé Profile & Cosine Tapering Law
In local cross-section coordinates $(u, v)$ with half-width $a = W/2$, total radial thickness $T$, inner bore at $v = 0$, and outer face at $v = T$:
$$\left|\frac{u}{a}\right|^m + \left|\frac{v - T/2}{T/2}\right|^m = 1$$
- **`m = 2`**: full elliptical comfort-fit court profile (`Full Court`).
- **`m ∈ [4, 8]`**: softened architectural flat profile (outer edge fillet $r_f \in [0.15, 0.30]\,\text{mm}$).
- **Knife-Edge**: symmetric quadratic Bézier walls meeting at apex with $r_{\text{tip}} \in [0.15, 0.25]\,\text{mm}$ anti-cut rounding.

Smooth circumferential taper from bottom ($\theta = 0$, 6 o'clock) to shoulder ($\theta = \pi$, 12 o'clock):
$$f(\theta) = \frac{1 - \cos(\theta)}{2} \in [0, 1], \qquad W(\theta) = W_{\text{bottom}} + (W_{\text{shoulder}} - W_{\text{bottom}}) f(\theta)^\gamma$$
$$T(\theta) = T_{\text{bottom}} + (T_{\text{shoulder}} - T_{\text{bottom}}) f(\theta)^\gamma$$
($\gamma = 1.0$: gentle linear-cosine blend; $\gamma \in [1.5, 2.5]$: uniform bottom band transitioning swiftly into pinched cathedral shoulders.)

### 5.3 Wide-Band Ergonomic Size Compensation Table (Ch. 5.1)
As band width $W$ increases, soft-tissue compression over the knuckle makes rings fit tighter. Apply inner-diameter compensation:

| Band Width `W` | Perceived Fit | CAD Inner-Diameter Offset | HK Size Adjustment |
| :--- | :--- | :---: | :--- |
| **`W <= 3.0 mm`** (Slim / Standard) | Neutral | `+0.00 mm` | Build true measured size |
| **`3.0 < W <= 5.0 mm`** (Medium-Wide) | Mildly snug | `+0.10 to +0.15 mm` | `+0.25 to +0.5` HK (comfort inner arc advised) |
| **`5.0 < W <= 8.0 mm`** (Wide Band) | Noticeably tight | `+0.20 to +0.30 mm` | `+0.5 to +1.0` HK (mandatory `comfort` inner arc) |
| **`W > 8.0 mm`** (Extra-Wide / Cigar) | Strong compression | `+0.35 to +0.50 mm` | `+1.0 to +1.5` HK (deeply scooped relief interior) |
