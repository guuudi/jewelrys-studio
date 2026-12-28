# Gem Faceting, 8 Cuts, Multi-Stone & Optical Rendering (v4)

Synthesized from `lilivy-jewelry-studio` (`docs/gems.md`, `facets.cpp`), `nsheaps/ring-creator` (`brilliant.ts`, `step.ts`), and `yuyou-dev/OpenGemCutting` (`cut-families.md`, `optics-webgpu-reproduction.md`).

---

## 1. Supported Cut Matrix (8 Primary Cuts + Tapered Baguette)

| `CutType` | Family | Standard `L/W` | Trade Range | Facet / Outline Topology |
| :--- | :--- | :--- | :--- | :--- |
| `round` | Brilliant | `1.00` | `1.00` | True 57-facet Tolkowsky/GIA round brilliant (`table 56%`, crown `34.5°`, pav `40.75°`, girdle `3.0%`) |
| `cushion` | Brilliant / Chevron | `1.00–1.15` | `1.00–1.20` | Superellipse (`exp = 2.75–4.0`) + 2–3 tier chevron pavilion |
| `oval` | Brilliant | `1.45` | `1.30–1.66` | Ellipse outline + brilliant crown & chevron/main pavilion |
| `emerald` | Step Cut | `1.40` | `1.30–1.50` | Chamfered rectangle (`chamfer = 0.14 * W`), 3 crown + 3 pav step rows + keel |
| `pear` | Brilliant | `1.60` | `1.45–1.75` | Half-circle belly + tangent arcs to protective V-prong point |
| `radiant` | Hybrid Brilliant | `1.25–1.35` | `1.00–1.50` | Cut-corner rectangle outline + blazing chevron-brilliant pavilion |
| `marquise` | Brilliant | `2.00` | `1.75–2.25` | Symmetric boat arcs meeting at sharp dual points (`v_prong` recommended) |
| `princess` | Square Brilliant | `1.00` | `1.00–1.05` | Sharp-corner square (`v_prong` corner protection) + steep chevron pavilion |
| `tapered_baguette` | Step Cut | `1.6–2.5` | `1.5–5.0` | Radial trapezoid narrowing inward, 2–3 step rows + scaled keel |

### Multi-Stone Cluster Center (`cluster_count: 1 | 3 | 5 | 7`)
- `1`: Classic solitaire or halo center.
- `3` (三石): Center stone flanked by 2 side stones (`pear`, `round`, or `tapered_baguette`) scaled by `cluster_side_ratio` (`0.55–0.65`) and customizable `cluster_side_gem_id`.
- `5` / `7` (五石 / 七石): Arced finger-conforming row of graduated stones (`cluster_side_ratio` `0.72–0.86`) shared cleanly by sculpted `shared_wire` / `cross_wire` galleries.

---

## 2. Standard 57-Facet Round Brilliant Topology

- `k = 8` main sectors (`girdleSub m = 3` -> `N = 48` girdle points).
- Crown: Table fan (`T[i]`), Star ring (`S[i]`, slightly flatter than bezels), `k` star triangles, `k` kite bezels, `2k` upper girdle facets.
- Girdle: `Gu` (`+g/2`) to `Gl` (`-g/2`), min `0.02 mm`.
- Pavilion: `Lp[i]` lower-half tips (`80%`), `k` pavilion main kites, `2k` lower girdle facets.
- Melee / Pavé LOD (`detail='low'`): omit girdle band, `16` girdle points for crisp sparkle at low triangle count.

---

## 3. 40-Gemstone Library & 6 Color Families

`backend/cad/materials.py` supplies **40 curated gemstones** grouped into `category_zh` families (High-Fire Diamond family, Corundum/Spinel, Garnet/Beryl, Tourmaline/Quartz, Opal/Phenomenal), each with exact `SG`, `IOR`, `dispersion`, and `color_hex`.

### Key Optical Constants & Specific Gravities
- Diamond: `SG 3.52`, `IOR 2.417`, `Dispersion 0.044`
- Moissanite: `SG 3.22`, `IOR 2.650`, `Dispersion 0.104`
- Ruby / Sapphire / Padparadscha: `SG 4.00`, `IOR 1.770`, `Dispersion 0.018`
- Spinel (Red/Pink/Cobalt/Lavender): `SG 3.60`, `IOR 1.718`, `Dispersion 0.020`
- Emerald / Aquamarine: `SG 2.72 / 2.70`, `IOR 1.577`, `Dispersion 0.014`
- Paraiba / Tourmaline: `SG 3.06`, `IOR 1.624`, `Dispersion 0.017`
- Tanzanite: `SG 3.35`, `IOR 1.695`, `Dispersion 0.030`
- Tsavorite / Spessartite: `SG 3.61 / 4.15`, `IOR 1.740 / 1.800`, `Dispersion 0.028 / 0.027`

### Accurate Carat Estimation
1. **Closed Mesh Volume (Preferred)**: `carat = (volume_mm3 * SG / 1000.0) * 5.0`
2. **Dimension Fallback**: `carat = L * W * D * (SG / 3.52) * k_cut` (`round: 0.0061`, `oval: 0.0062`, `cushion: 0.0079`, `emerald: 0.0084`, `tapered_baguette: 0.0080`).

---

## 4. Dual-Studio Rendering Rules (WebGL & Blender Cycles 5.3)

### Clean Boutique Catalog vs. Luxury Velvet Hero
1. **Catalog Thumbnails (`thumb.png`, `420×420`, `#EAECEF` light-gray studio)**:
   - Used for the 24-preset left catalog cards matching a crisp high-jewelry e-commerce look.
   - Bright softbox key/fill + narrow overhead strip lights (`20` OptiX adaptive samples) + controlled mid-gray world reflectance so platinum/gold metals stay gleaming with rich contrast and subtle contact shadows.
2. **Hero & Dual-Compare (`blender_hero_render.png` / `blender_dual_compare.png`, `1200×900`)**:
   - Iconic **dark burgundy velvet** cyclorama (`#0A0203` linear base), tight crisp strip kickers, and dramatic rim light highlighting prong tips and facet fire.

### Optical Shaders
- **Always flat-shade gemstones** (never smooth-shade!).
- **High-Contrast Light-Tent IBL (WebGL)**: Vertical grey sweep + hard-edged blazing strips + **pure black contrast flags** between lights.
- **Blender Cycles 5.3 Optical Shaders**:
  - Dynamically load all 40 gemstone colors, `IOR`, and `dispersion` from `cad.materials` (longest-ID-first mesh-name matching so multi-stone rings assign distinct shaders to main + halo + side gems).
  - **Diamond / Moissanite (`IOR >= 2.40`)**: 3-band RGB Glass BSDF dispersion (`IOR - disp*0.6`, `IOR`, `IOR + disp*0.9`, `Roughness=0.003`) mixed via exact `ShaderNodeFresnel(IOR)` with mirror `Glossy BSDF(0.003)`.
  - **Zircon (`IOR ~1.93`)**: 3-band RGB dispersion + blue-tinted body + `Fresnel(IOR=1.93)` sub-adamantine crispness.
  - **Corundum / Spinel (`IOR 1.71–1.78`)**: `Glass(0.005)` + `Fresnel(IOR)` glossy + rich Beer-Lambert `VolumeAbsorption`.
  - **Tourmaline / Paraiba (`IOR ~1.62`)**: `Glass(0.012)` + softer gloss (`0.016`) + medium-density `VolumeAbsorption`.
  - **Emerald (`IOR ~1.577`)**: `Glass(0.016)` + `VolumeAbsorption` added to `VolumeScatter` (`density=14.0`, `anisotropy=0.45`) for authentic internal `jardin` light scattering.
  - **Quartz / Amethyst / Citrine (`IOR ~1.544`)**: lower `Fresnel(IOR=1.544)` reflection + clean transparent `VolumeAbsorption` (`density=65`).
  - **Opal (`IOR ~1.45`)**: waxy-vitreous (`Roughness=0.055`, `Fresnel(IOR=1.45)`) + subtle `LayerWeight -> ColorRamp` rainbow play-of-color emission.
  - **Jadeite / Moonstone**: waxy translucent `Principled BSDF` (`Subsurface Weight=0.65`, `IOR=1.66 / 1.52`, `Roughness=0.08 / 0.06`).
  - **Black Diamond**: low-roughness glossy dark crystal (`Roughness=0.03`, `Coat Weight=1.0`).
  - Metals: `rough = 0.055` (`polished`) or `0.18` (`satin`).
- **GLB Normals Rule**: Always call `deleteAttribute('normal'); computeVertexNormals();` on loaded Manifold3D/Trimesh GLB metal meshes in Three.js.

---

## 5. Physical Gemstone Optics: Fresnel `R0`, TIR Critical Angle & Special Phenomena

### Exact Optical Equations
- **Normal-Incidence Fresnel Reflectance (`R0` / PBR `F0`)**:
  $$R_0 = \left(\frac{n - 1}{n + 1}\right)^2$$
- **Total Internal Reflection (TIR) Critical Angle (`θc`)**:
  $$\theta_c = \arcsin\left(\frac{1}{n}\right)$$
  Rays hitting an internal pavilion facet at incidence angle $\theta_i > \theta_c$ undergo 100% lossless internal reflection back toward the crown (fire & brilliance); rays hitting below $\theta_c$ leak out the back (**windowing / 漏底效应**).

### 8-Family Gemstone IOR / `R0` / `θc` Reference Table

| Gemstone Family | `IOR (n)` | `R0 = ((n-1)/(n+1))²` | `θc = asin(1/n)` | Dispersion (`B–G`) | Luster & Cycles Shader Profile |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Diamond / Moissanite** | `2.417` / `2.650` | **`17.2%`** / `20.4%` | **`24.4°`** / `22.2°` | `0.044` / `0.104` | **Adamantine**: 3-band RGB dispersion (`0.003`), crisp mirror `Fresnel` |
| **Zircon** | `1.925` (`~1.93`) | **`10.0%`** (`10.1%`) | **`31.3°`** | `0.039` | **Sub-adamantine**: 3-band RGB dispersion + blue-tint body (`0.004`) |
| **Corundum (Ruby / Sapphire / Padparadscha)** | `1.770` | **`7.7%`** | **`34.4°`** | `0.018` | **Vitreous-adamantine**: crisp `Glass(0.005)` + rich `VolumeAbsorption` |
| **Spinel (Red / Pink / Cobalt / Lavender)** | `1.718` | **`7.0%`** | **`35.6°`** | `0.020` | **Vitreous-high**: clean isotropic crispness `Glass(0.005)` + absorption |
| **Tourmaline / Paraiba** | `1.624` | **`5.7%`** | **`38.0°`** | `0.017` | **Vitreous**: `Glass(0.012)` + softer gloss + medium absorption |
| **Emerald** | `1.577` | **`5.0%`** | **`39.4°`** | `0.014` | **Vitreous (`jardin`)**: `Glass(0.016)` + `VolumeAbsorption` + `VolumeScatter(14, 0.45)` |
| **Quartz (Amethyst / Citrine)** | `1.544` | **`4.6%`** | **`40.4°`** | `0.013` | **Vitreous-clean**: low `Fresnel` reflection + transparent absorption (`65`) |
| **Opal** | `1.450` | **`3.4%`** | **`43.6°`** | `0.010` | **Waxy-vitreous**: `Roughness=0.055` + `LayerWeight → ColorRamp` play-of-color |

*(Waxy translucent pheno-gems: **Jadeite** `n=1.66, R0=6.2%` & **Moonstone** `n=1.52, R0=4.3%` — `Subsurface Weight=0.65`, `Roughness=0.06–0.08`.)*

### PBR `F0` Calibration Rules
- In dielectric `Principled BSDF` / WebGL PBR shaders, **never leave default `IOR=1.50` (`F0=0.04`) on high-index gems**. Either pass the exact physical `IOR` directly (`ShaderNodeFresnel` / `MeshPhysicalMaterial.ior`) or encode `specularIntensity` / `F0 = R0` so a diamond flashes **`4×` brighter** surface glints than quartz at normal incidence (`17.2%` vs. `4.6%`)!
- Avoid over-darkening `Base Color` for transparent gems; drive deep jewel richness via Beer-Lambert `VolumeAbsorption` (path-length dependent), not dark surface tint.

### Preventing TIR Windowing ("漏底 / 窗效应")
- **Minimum Pavilion Angle**: For a ray entering perpendicular to the table, it hits a pavilion main at angle $\theta_p$ relative to the normal; to keep $\theta_p > \theta_c$ for **full TIR bounce**, cut pavilion mains **above `θc`**:
  - Diamond (`θc = 24.4°`): ideal `40.75°` (generous tilt tolerance before leakage!).
  - Corundum / Spinel (`θc = 34.4–35.6°`): keep pavilion angles **`40°–43°`**; shallow `< 36°` cuts wash out pale ("windowed") straight through to the finger/setting!
  - Emerald / Quartz (`θc = 39.3–40.4°`): require deeper **`41°–44°`** pavilions (or 3-tier step-cut keel closure) so light returns to the eye instead of leaking through the bottom azure.
- **Avoid Shallow Flat Backs**: Ensure custom CAD faceted meshes never collapse pavilion rows below `38°` on colored gems with `IOR < 1.70`.

### Micro-Normal & Internal Microstructure Phenomena (Special Optical Effects)
> **Anti-Defect Rule (Phenomenal Cabochons)**: NEVER fake moonstone adularescence, cat's-eye chatoyancy, or star asterism using outer-surface normal $\mathbf{N}$ Fresnel / `LayerWeight(Facing)` rim glow — that pins the glow to the outer shell like a "neon plastic ball". Always refract $\mathbf{V}$ and $\mathbf{L}$ into the cabochon interior first and evaluate oriented internal microstructures against $\mathbf{h}_{\text{int}}$ (see **Section 8** below).
- **Play-of-Color (Precious Opal)**: 3D Voronoi silica-sphere diffraction domains + view-gated modified Bragg law (Section 6.5) blended under a waxy-vitreous coat (`IOR=1.45`, `Roughness=0.055`).
- **Adularescence / Chatoyancy / Asterism**: Follow **Section 8** (Snell-refracted $\mathbf{h}_{\text{int}}$ + internal lamellae / oriented rutile needle cones + mandatory single-point key spot light).

---

## 6. Computational Gemology Monograph v2.0 Authoritative Models & Constants

Distilled from [宝石光学物理与图形学渲染底层原理手册_v2.docx](file:///d:/Gemini/珠宝建模设计/宝石光学物理与图形学渲染底层原理手册_v2.docx) (23 pages, 58-gemstone database).

### 6.1 Exact Sellmeier Oscillator Coefficients & Cauchy Inverse
Standard form ($\lambda$ in vacuum $\mu\text{m}$, $C_i$ in $\mu\text{m}^2$):
$$n^2(\lambda) = 1 + \sum_i \frac{B_i \lambda^2}{\lambda^2 - C_i}$$

| Crystal / Mode | $B_1$ | $C_1\ (\mu\text{m}^2)$ | $B_2$ | $C_2\ (\mu\text{m}^2)$ | $B_3$ | $C_3\ (\mu\text{m}^2)$ | Source |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Diamond (C)** | `0.3306` | `0.030625` | `4.3356` | `0.011236` | — | — | Peter (1923) |
| **Corundum (o-wave)** | `1.43134930` | `5.2799261e-3` | `0.65054713` | `1.42382647e-2` | `5.3414021` | `325.017834` | Malitson (1962) |
| **Corundum (e-wave)** | `1.5039759` | `5.48041129e-3` | `0.55069141` | `1.47994281e-2` | `6.5927379` | `402.89514` | Malitson & Dodge (1972) |
| **Spinel ($\text{MgAl}_2\text{O}_4$)** | `1.8938` | `9.8843e-3` | `3.0755` | `250.4623` | — | — | Tropf & Thomas (1991) |
| **Fused Silica ($\text{SiO}_2$)** | `0.6961663` | `4.679148e-3` | `0.4079426` | `1.351206e-2` | `0.8974794` | `97.93400` | Malitson (1965) |

- **$\alpha$-Quartz Exact Laurent Dispersion** ($\lambda$ in $\mu\text{m}$):
  $$n_o^2(\lambda) = 2.3573 - 0.01170\lambda^2 + 0.01054\lambda^{-2} + 1.3414\times 10^{-4}\lambda^{-4} - 4.4537\times 10^{-7}\lambda^{-6}$$
  $$n_e^2(\lambda) = 2.3849 - 0.01259\lambda^2 + 0.01079\lambda^{-2} + 1.6518\times 10^{-4}\lambda^{-4} - 1.9474\times 10^{-6}\lambda^{-6}$$
- **Cauchy Inverse** (for rare colored stones without multi-oscillator Sellmeier fits, evaluated at RGB `656 nm / 550 nm / 450 nm`):
  $$B = \frac{\text{Dispersion}(B - G)}{0.4308^{-2} - 0.6870^{-2}} \approx \frac{\text{Dispersion}(B - G)}{3.27035}, \qquad A = n_D - \frac{B}{0.5893^2}$$
  (accurate to $10^{-4}$ across `400–700 nm`).

### 6.2 Exact Unpolarized Fresnel, Brewster Angle & Stokes-Mueller Polarization
- Complex amplitude coefficients for s/p polarization: $r_s = (\tilde{n}_1\cos\theta_i - \tilde{n}_2\cos\theta_t)/(\tilde{n}_1\cos\theta_i + \tilde{n}_2\cos\theta_t)$, $r_p = (\tilde{n}_2\cos\theta_i - \tilde{n}_1\cos\theta_t)/(\tilde{n}_2\cos\theta_i + \tilde{n}_1\cos\theta_t)$; unpolarized power reflectance $R = (|r_s|^2 + |r_p|^2)/2$.
- **Brewster Angle**: $\theta_B = \arctan(n_2 / n_1)$ (e.g., Diamond `67.5°`), where $r_p = 0$ and reflected light is 100% s-polarized.
- **TIR Phase Retardation**: Above $\theta_c$, $|r_s| = |r_p| = 1$ with $\delta_s \neq \delta_p$, coupling linear ($U$) and circular ($V$) polarization inside the 4×4 Stokes-Mueller chain across 4–10 internal facet bounces.

### 6.3 Cr³⁺ BBRRDF Fluorescence Reradiation Matrix (Jung et al., EGSR 2018)
- Analytic fluorescent + elastic reflection model:
  $$f_r(\lambda_i, \omega_i, \omega_o, \lambda_o) = \frac{\delta(\lambda_i - \lambda_o)(1 - c \cdot a(\lambda_i))r(\lambda_i) + c \cdot a(\lambda_i) \cdot Q \cdot e(\lambda_o)}{\pi}$$
- Discrete reradiation matrix: $\mathbf{M} = \mathbf{R} + c \cdot Q \cdot \mathbf{a}\mathbf{e}^T$ (strictly lower-triangular cross-wavelength energy transfer: shortwave UV/blue excites longwave red!).
- In Cycles (`polish_all_presets.py` / `render_dynamic.py`), represent the unmistakable inner glow of **Jedi Red Spinel (`685 nm`)**, **Pigeon Blood Ruby (`694 nm`)**, **Pink Spinel**, **Padparadscha**, **Blue Amber**, and **Benitoite** with a balanced `ShaderNodeEmission` (`strength 0.18–0.30`) inside `AddShader` alongside `VolumeAbsorption` so highlights never blow out.

### 6.4 Anisotropic Absorption, Pleochroism & Birefringent Walk-Off (Weidlich & Wilkie, ACM TOG 2008)
- **Uniaxial Dichroism**: $T_o(\lambda, L) = e^{-\sigma_o L}$, $T_e(\lambda, \theta, L) = e^{-[\sigma_o\cos^2\theta + \sigma_e\sin^2\theta]L}$; unpolarized total transmittance $\frac{1}{2}(T_o + T_e) \neq e^{-(\sigma_o + \sigma_e)L/2}$ (critical for "closed c-axis" dark tourmaline).
- **Biaxial Trichroism**: $\sigma_{\text{eff}}(\lambda) = l^2\sigma_\alpha + m^2\sigma_\beta + n^2\sigma_\gamma$ (tanzanite, andalusite, iolite, alexandrite dual-window shift between D65 `6500K` and Illuminant A `2856K`).
- **Poynting Walk-Off & Mode Splitting**: In anisotropic crystals ($\mathbf{E} = [\varepsilon]^{-1}\mathbf{D} \nparallel \mathbf{D}$), energy propagates along $\mathbf{S} = \mathbf{E} \times \mathbf{H}$ rather than wave normal $\mathbf{s}$, causing doubling of back facets in zircon (`+0.059`), peridot (`+0.036`), moissanite (`+0.042`), and sphene (`+0.105–0.135`). Each internal reflection splits `o -> o + e` and `e -> o + e`.

### 6.5 Thin-Film Airy Interference, Opal Bragg Diffraction & Micro-Flakes
- **Thin-Film Frequency-Domain Anti-Aliasing (Belcour & Barla, SIGGRAPH 2017)**: Expand Airy reflectance as a Fourier cosine series $R(\nu) = C_0 + \sum_{m=1}^\infty C_m \cos(m(2\pi\nu D + \varphi_2))$ and apply Parseval's theorem against CIE sensitivity Fourier transforms $\hat{S}_j(\pm mD)$ (basis of `KHR_materials_iridescence`; models **labradorite**, **moonstone**, and **pearl** nacre orient). Truncate at `m = 2..3`.
- **Modified Bragg's Law for Precious Opal**:
  $$\lambda_{\max} = 2\,d_{111}\sqrt{n_{\text{eff}}^2 - \sin^2\theta_i}, \qquad d_{111} = \sqrt{\tfrac{2}{3}}\,D_{\text{sphere}} \approx 0.8165\,D_{\text{sphere}}$$
  (`n_eff ≈ 1.44–1.46`, `f ≈ 0.74`). Black opal's dark charcoal body absorbs incoherent stray light, drastically boosting diffraction saturation.
- **Procedural Micro-Flakes (Aventurescence)**: Voronoi/cellular metallic inclusions (`sunstone` copper/hematite plates, `lapis_lazuli` pyrite $\text{FeS}_2$ specks).

### 6.6 Offline & Real-Time Rendering Algorithm References
- **Real-Time Facet Tracing**: Guy & Soler (SIGGRAPH 2004) convex half-space slab intersection `t_min = min((d_i - n_i·o)/(n_i·r))` (`O(N)`, zero triangle leak); Völker & Hamann (2012) polygon-clipped beam tracing.
- **Hero Wavelength Spectral Sampling — HWSS (Wilkie et al., EGSR 2014)**: Sample 1 hero $\lambda_h$ + $C-1$ equidistant rotated wavelengths (`C = 4`) with Balance Heuristic MIS weights; gives 4× noise reduction in non-dispersive regions and exact unbiased Dirac-delta collapse at dispersive refraction interfaces.
- **Specular Manifold Sampling — SMS (Zeltner, Georgiev & Jakob, SIGGRAPH 2020)**: Implicit constraint $C_i(\mathbf{x}_{i-1}, \mathbf{x}_i, \mathbf{x}_{i+1}) = [\mathbf{s}_i \cdot \mathbf{h}_i,\ \mathbf{t}_i \cdot \mathbf{h}_i]^T = 0$, $O(k)$ block-tridiagonal Jacobian Newton solver + unbiased Bernoulli basin probability estimator for high-frequency glints and `L S+ D E` caustics.

---

## 7. Internal Specular + Participating-Media Volume Scattering Coupling

Distilled from [gemstone_internal_optics_papers_and_oss_v1.md](file:///d:/Gemini/珠宝建模设计/gemstone_internal_optics_papers_and_oss_v1.md). Real gemstones are rarely pure specular or pure diffuse; softness, velvet glow, and milky translucency arise from **participating-media volume scattering** off internal inclusions (rutile silk, liquid/crystal inclusions, grain boundaries) coupled with TIR specular paths.

### 7.1 Radiative Transfer Equation (RTE) & Henyey-Greenstein Phase Function
- Extinction coefficient $\sigma_t = \sigma_a + \sigma_s$; single-scattering albedo $\omega_0 = \sigma_s / (\sigma_s + \sigma_a)$.
- **Henyey-Greenstein Phase Function**:
  $$P(\cos\theta, g) = \frac{1 - g^2}{4\pi (1 + g^2 - 2g\cos\theta)^{3/2}}$$
  - **$g \approx 0$**: Isotropic diffuse scatter (white opal matrix, milky chalcedony).
  - **$g \in (0.5, 0.9)$**: Strong forward scatter (high-clarity moonstone, icy jadeite "起胶 / 起莹").
  - **$g < 0$**: Backward scatter (Kashmir cornflower sapphire velvet glow — light bounces softly back toward the observer off micro-silk).

### 7.2 Real-Time WebGL Energy-Conserving Spec + Volume-Diffuse Coupling
$$L_{\text{out}} = F(\theta_i)\cdot L_{\text{spec\_coat}} + \big(1 - F(\theta_i)\big)\cdot\Big[(1 - \alpha_{\text{scat}})\cdot L_{\text{TIR}}(\lambda, L) + \alpha_{\text{scat}}\cdot L_{\text{volume\_diffuse}}\Big]$$

| Gemstone Category | Internal Specular ($L_{\text{TIR}}$) | Internal Volume Scatter ($L_{\text{volume\_diffuse}}$) | Wave Optics / Special Term |
| :--- | :--- | :--- | :--- |
| **Diamond / Moissanite** | Extreme (6–8 TIR bounces + strong dispersion) | Near `0` | High-contrast black-flag studio IBL |
| **Ruby / Spinel** | High (mm-scale Beer-Lambert absorption) | Trace (prevents dead-black extinction) | Optional single-Gaussian red fluorescence (Belcour, Fichet & Barla 2025, `arXiv:2505.19672`) |
| **Emerald / Kashmir Sapphire** | Medium-High (crisp step/cushion contrast) | **Low-Medium** (isotropic/backscatter silk breaks "glassy" look) | Soft internal velvet halo |
| **Precious Black / White Opal** | Surface glossy clearcoat only | **High** (dark low-albedo charcoal vs. milky high-albedo SSS) | 3D Voronoi domains + view-gated Bragg roll flash |
| **Moonstone / Labradorite** | Low-roughness wet clearcoat (`r ≈ 0.03`) | **High** (forward scatter $g > 0.6$, milky/blue-gray body) | Internal-refraction Belcour & Barla thin-film adularescence (Section 8) |

### 7.3 Real-Time WebGL Anti-Defect Engineering Standards
- **Zero Facet Truncation (`DataTexture`)**: Never pack convex facet planes into fixed 128-element uniform arrays (truncates complex cuts like Cushion `223` facets). Store planes in an **`RGBA32F` `DataTexture`** (`MAX_GEM_PLANES >= 256–512`) sorted by facet area descending.
- **Continuous Spectral Integration (`5–7` Bands)**: Replace 3-channel RGB dispersion sampling on colored gems with **5–7 wavelength bands** (e.g., `660, 615, 575, 540, 505, 470, 435 nm`, D65-normalized CIE-1931→linear-sRGB weights; Sun et al. 2000) to eliminate hard red/yellow/blue chromatic striping on large bright facets.
- **Open-Source Reference Benchmarks**:
  - Real-time GPU: `piellardj/diamond-webgl` (convex tracing + **ASET** cut diagnostics), Three.js `MeshPhysicalMaterial` (`iridescence_pars_fragment`), `Apress/ray-tracing-gems`.
  - Offline Ground Truth: **LuxCoreRender** (`BiDir + MLT` spectral caustics), **Mitsuba 3** (full spectral + polarization + differentiable $\sigma_a/\sigma_s$ fitting), **PBRT-v4** (`DielectricBxDF` + `VolPathIntegrator` + HWSS).
- **Key Literature**: Guy & Soler (SIGGRAPH 2004), Weidlich & Wilkie (TOG 2008), Sun et al. (2000), Jensen et al. Dipole BSSRDF (SIGGRAPH 2001), Dorsey et al. Weathered Stone MC SSS (SIGGRAPH 1999), Kautz et al. (PG 2003), Belcour & Barla (SIGGRAPH 2017), Belcour, Fichet & Barla (2025).

---

## 8. Phenomenal Cabochon Optics: Adularescence, Chatoyancy & Asterism

Distilled from [gemstone_phenomenal_optics_spec_v1.md](file:///d:/Gemini/珠宝建模设计/gemstone_phenomenal_optics_spec_v1.md). Applies to glassy/creamy moonstone, labradorite, chrysoberyl cat's-eye, 6-ray star sapphire/ruby, and 4-ray star diopside.

### 8.1 Mandatory Step 1: Cabochon Convex-Lens Internal Refraction
Never evaluate internal phenomena against exterior surface normal $\mathbf{N}$ or exterior half-vector $\mathbf{H}$. First refract view $\mathbf{V}$ and key directional light $\mathbf{L}$ into the cabochon by Snell's Law (index $n$):
$$\mathbf{v}_{\text{int}} = \text{refract}\!\left(-\mathbf{V}, \mathbf{N}, \frac{1}{n}\right), \qquad \mathbf{l}_{\text{int}} = \text{refract}\!\left(-\mathbf{L}, \mathbf{N}, \frac{1}{n}\right), \qquad \mathbf{h}_{\text{int}} = \text{normalize}\big(-\mathbf{v}_{\text{int}} - \mathbf{l}_{\text{int}}\big)$$
Evaluating microstructure orientation against $\mathbf{h}_{\text{int}}$ produces authentic **convex-lens focusing and depth parallax**, making the sheen/eye/star glide **beneath** the glassy clearcoat dome as the stone tilts.

### 8.2 Adularescence (Moonstone & Labradorite)
Based on Weidlich & Wilkie (2009), Guillén et al. (SIGGRAPH Asia 2020), and Belcour & Barla (SIGGRAPH 2017):
- **Unified Internal Exsolution Lamellae Normal** $\mathbf{n}_{\text{lam}}$: Constant across the stone (independent of cabochon curvature), tilted $5^\circ\text{--}12^\circ$ from the base plane plus subtle FBM growth-ripple perturbation.
- **Gliding Sheen Envelope** (angular width $\alpha \in [0.22, 0.35]$):
  $$I_{\text{adul}}(\mathbf{h}_{\text{int}}) = \exp\!\left(-\frac{1 - (\mathbf{h}_{\text{int}} \cdot \mathbf{n}_{\text{lam}})^2}{2\alpha^2}\right)$$
- **Multilayer Interference + Rayleigh Blue Shift**: Phase $\Delta\phi(\lambda) = 4\pi n_f d \cos\theta_t / \lambda$. With lamellae index $n_f \approx 1.56$, mean thickness $d \approx 60\text{--}80\text{ nm}$ (calibrated moonstone default $67.5\text{ nm}$), and thickness variance $\sigma \approx 25\text{--}35\text{ nm}$ ($32.0\text{ nm}$), sharp rainbow labradorescence softens into Rayleigh-boosted ($\lambda^{-4}$) icy-blue/white center fading smoothly to violet-gray blue.
- **Energy-Conserving Layered Synthesis** ($n_{\text{coat}} \approx 1.52$, clearcoat roughness $r \approx 0.03$):
  $$L_{\text{moonstone}} = F(\mathbf{N}\cdot\mathbf{V}, n_{\text{coat}})\cdot L_{\text{clearcoat}} + (1 - F)\cdot\Big(L_{\text{SSS\_base}} + \kappa_{\text{adul}}\cdot I_{\text{adul}}\cdot \mathbf{C}_{\text{irid}}(\theta_t)\Big)$$

### 8.3 Chatoyancy (Cat's-Eye) & Asterism (4/6-Ray Star)
Based on Yokoi et al. (1986), Wüthrich & Weibel (1981), Killingback (2015), and Gauthier, Bui & Fereire (2025):
- **Single Oriented Needle Bundle Band** (brightest where $\mathbf{h}_{\text{int}} \perp \mathbf{a}_k$, sharpness $\sigma_{\text{sharp}} \in [0.025, 0.08]$):
  $$I_{\text{ray}, k} = \exp\!\left(-\frac{(\mathbf{h}_{\text{int}} \cdot \mathbf{a}_k)^2}{2\sigma_{\text{sharp}}^2}\right) \cdot \text{smoothstep}(0.0, 0.35, \mathbf{N}\cdot\mathbf{V})$$
- **Chrysoberyl Cat's-Eye ($K = 1$) & "Milk & Honey" Split-Zone Scattering**:
  - Single needle axis $\mathbf{a}_1 = (1, 0, 0)$ yields a razor-sharp eye band across the dome.
  - **Milk & Honey ("半蜜半奶")**: Compute tangent-light sign $s = \text{dot}(\mathbf{N}, \mathbf{L}_{\text{tangent}})$ and blend $w = \text{smoothstep}(-0.35, 0.35, s)$ between low-scatter translucent honey-gold $\mathbf{C}_{\text{honey}}$ (lit half) and high-scatter opaque milky-yellow $\mathbf{C}_{\text{milk}}$ (shadowed half).
- **Asterism ($K = 2$ or $K = 3$)**:
  - **6-Ray Star Corundum (Sapphire / Ruby)**: $K = 3$ horizontal axes at $60^\circ$ intervals: $\mathbf{a}_k = (\cos(\phi_0 + k\pi/3), \sin(\phi_0 + k\pi/3), 0)$, $k \in \{0, 1, 2\}$.
  - **4-Ray Star Diopside / Garnet**: $K = 2$ axes at $90^\circ$ (or diopside-specific $73^\circ / 107^\circ$).
  - **Non-Blowout Star Blending** (multiplied by fine procedural rutile silk noise over velvet SSS base):
    $$I_{\text{star}} = 1 - \prod_{k=1}^{K}\big(1 - I_{\text{ray}, k}\big)$$

### 8.4 Hard Studio Lighting Constraint & Default Presets
- **Mandatory Single-Point Strong Key Spot Light**: Uniform softbox light tents **destroy** chatoyancy and asterism (smearing reflection cones into featureless white haze). `jewelryStudio.ts` MUST expose at least **1 high-intensity narrow-angle Key Point/Spot Light** and pass its live world direction uniform `uKeyLightDir` to `gemMaterials.ts`, paired with high-contrast dark charcoal or dark burgundy backdrops.

| Phenomenal Preset | IOR $n$ | Key Microstructure Params | Matrix Volume Scattering |
| :--- | :---: | :--- | :--- |
| **Glassy Blue Moonstone** | `1.52` | $\alpha = 0.26$, $d = 67.5\text{ nm}$, $\sigma = 32\text{ nm}$ | Low-turbidity translucent milky white, strong floating icy-blue sheen |
| **Chrysoberyl Cat's-Eye** | `1.746` | $K = 1$, $\sigma_{\text{sharp}} = 0.032$ | "Milk & Honey" dual-zone volume scatter split |
| **6-Ray Star Sapphire** | `1.768` | $K = 3$ ($60^\circ$), $\sigma_{\text{sharp}} = 0.042$ | Cornflower / royal-blue velvet backscatter ($g < 0$) |
| **4-Ray Black Star Diopside** | `1.68` | $K = 2$ ($73^\circ$), $\sigma_{\text{sharp}} = 0.038$ | Near-black deep green high absorption, crisp silver-white 4-ray star |

- **Open-Source Reference Repos**: `JakeKurtz/Multilayer-Thinfilm-OSL` (calibrated Moonstone preset $n=1.56, d=67.5\text{ nm}, \sigma=32.0\text{ nm}$), `DerSchmale/threejs-thin-film-iridescence` (`ThinFilmFresnelMap` LUT, MIT), `kinakomoti-321/TFI_LUTCreator` (offline reference LUT verification), `gokayfem/glsl-studies` (Case 11: 6-ray star sapphire fragment shader).
