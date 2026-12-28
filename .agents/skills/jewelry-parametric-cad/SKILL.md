---
name: jewelry-parametric-cad
description: >-
  Fine-jewelry parametric 3D modeling, optical rendering, and factory casting
  export standards (v4) synthesized from open-source jewelry CAD engines
  (ring-creator, lilivy-jewelry-studio, jewelcraft, OpenGemCutting). Use
  whenever designing, modeling, refactoring, or auditing parametric rings,
  pendants, earrings, gemstones, halos, prongs, baskets, pavé shanks, WebGL/Three.js
  jewelry viewports, or factory casting STL/3MF/DXF/PDF/BOM/ZIP deliverables.
---

# Fine-Jewelry Parametric CAD & Manufacturing Skill (v4)

Use this skill whenever building or upgrading parametric jewelry 3D models (Python `Build123d` / `Manifold3D` / `Shapely` / `ezdxf` / `matplotlib PdfPages`, Web `Three.js` / WebGL2 / WebGPU, or `Blender Cycles`) so every piece meets **fine-jewelry aesthetic proportions**, **storefront presentation fidelity**, AND **factory casting tolerances** from the first build.

## Core Design Principles (v4 Anti-Roughness Rules)

Never generate mechanical-looking approximations. Enforce these 7 rules on every piece:

1. **Single Source of Truth (`RingSpec` v4 JSON)**: One structured spec (with deterministic `sku_code` `MJ-XXXXXXXX`, `category`, `metal_finish`: `polished | satin`) drives 3D presentation, factory casting geometry, live 2D ortho SVG dimension overlay, 2-page A4 PDF production sheet, symmetry two-tone stone map (`DXF`/`SVG`), BOM (`CSV`/`JSON`), ZIP production pack, and 3:4 storefront customization card.
2. **8 True Multi-Facet Cuts + Multi-Stone Clusters**: Build real **57-facet brilliant** (`round`), **chevron-pavilion** (`cushion`, `radiant`), **oval**, **pear**, **marquise**, **princess**, and **multi-tier step cuts** (`emerald`, `tapered_baguette`) with keel lines. Support `cluster_count` (`1`, `3`, `5`, `7` — solitaire, 3-stone, 5-stone, 7-stone) with configurable `cluster_side_ratio`, `cluster_side_cut`, and `cluster_side_gem_id`. See [references/gem-faceting-and-optics.md](./references/gem-faceting-and-optics.md).
3. **Tilted Double Halos & 5 Sculpted Filigree Baskets**:
   - Build flower-like **outward-tilted halos** (inner `tilt_deg = 14°`, outer `tilt_deg = 24°`), 4 `setting_style` modes (`shared_prong | independent_prong | bezel | petal`), and 3 `edge_style` contours (`none | scallop | quatrefoil`).
   - Support **5 sculpted open-work filigree baskets** (`shared_wire | petal_wire | cross_wire | arch_window | petal_side` — 共爪丝 / 花瓣丝 / 交叉丝 / 拱窗 / 花瓣侧托) controlled by `curve_factor` (`0.0` straight wall .. `1.0` full petal curve) and delicate lacy open-window casting seats. See [references/settings-halos-and-prongs.md](./references/settings-halos-and-prongs.md).
4. **5 Shank Profiles, HK Half-Sizes & Graduated Multi-Row Pavé**:
   - Support **HK half-sizes** (`6.0..24.0`, step `0.5`, with exact diameter, circumference, and US size mapping).
   - Provide **5 cross-section profiles** (`comfort | flat | knife | domed | flat_rim`), **3 shoulder styles** (`direct | cathedral | split`), **4 side setting styles** (`cylinder_shared | bead | pave_shared | channel`), **2 side patterns** (`uniform | marquise_round`), **graduated stone taper** (`side_end_diameter_mm`), and **multi-row pavé** (`side_rows: 1..3`). See [references/shanks-and-pave.md](./references/shanks-and-pave.md).
5. **Dual-Version Pipeline & WebGL Split-Screen Curtain ("一次设计，两个版本")**:
   - **Finished Mode**: Gems visible with flat-shaded facets + optical dispersion/TIR shader; prongs bent over crown (`claw | round | v_prong | bezel`); polished or satin metal.
   - **Casting Mode**: Gems hidden; straight extended casting prongs (`立爪`); curved seat cutters & bottom azure open-window wash-holes (`镶口 + 镂空窗格`); clean finger bore; isotropic shrinkage compensation (`+1.5%` PT950, `+1.8%` 18K, `+2.0%` S925); exact volume-based **metal weight + wax weight** (`volume_mm3 × 0.00105` g/mm³).
   - **Real-Time Viewport**: Dark burgundy showroom stage + **Scissor split-screen `成品 | 倒模` curtain compare** + light technical orthographic views (`正视/俯视/侧视/背面`) with **live SVG dimension ladder overlay** (`elevation_levels_mm`) + `2400px` product photo capture.
6. **2-Page A4 PDF Production Sheet, Two-Tone Symmetry Map & 1-Click ZIP**:
   - **Page 1**: 5-view engineering layout + crisp dimension arrows + `MJ-xxxxx` title block (finished / casting metal weight + wax weight).
   - **Page 2**: Left-faded **symmetry two-tone stone map** (inner halo light blue baguettes, outer halo light green rounds, red axis centerline) + side-shank stone strip + grouped BOM table.
   - Bundle PDF + STL + 3MF + DXF + CSV + JSON into a single `production_pack.zip`. See [references/factory-casting-and-export.md](./references/factory-casting-and-export.md).
7. **24-Preset Categorized Library & Project-Local Isolation**: Organize 24 curated presets across 4 categories (`halo`, `three_five_stone`, `solitaire`, `band_pave`) with clean light-gray `#EAECEF` Cycles studio thumbnails + dark burgundy velvet hero renders. Keep `.venv`, `node_modules`, and `.cache` strictly inside the workspace folder (never pollute `C:\`).

## Standard Execution Workflow

1. **Confirm / Update Parametric Spec (`RingSpec` v4)**: Set `category`, `metal_id`/`metal_finish`, `main_stone` (8 cuts + `cluster_count`), `halos` (tilt/setting/edge), `basket` (5 filigree styles + `curve_factor`), `shank` (HK half-size, 5 profiles, 3 shoulders, graduated/multi-row pavé), and `casting` shrinkage.
2. **Solve Layout First (Pure Math / 2D-3D Constraints)**:
   - Compute girdle contours, tilted halo chord packing (4-way/2-way symmetry, clockwise `A`, `B1..Bn`, `D1..Dn`, `S1..Sk`), prong tangent sites, multi-stone cluster spacing, and halo-to-shank clearance.
   - Populate `elevation_levels_mm` (`main_table`, `metal_rim`, `inner_halo_table`, `outer_halo_table`, `bore_ref: 0.0`, `culet_offset`, `total_width_mm`, `total_height_mm`, `shank_thickness_side_mm`).
3. **Build Geometry & Run Non-Destructive Topology Polish**:
   - **Web Preview (`Three.js`)**: Flat-faceted stones + smooth-normal swept metal + light-tent HDRI + TIR/dispersion shader + split-screen `成品 | 倒模` curtain + live SVG dimension overlay.
   - **Factory B-Rep / Casting (`Build123d` + `Manifold3D`)**: Exact solids, guaranteed-watertight Manifold CSG, scale by `1 + shrinkage_pct / 100`, export `.stl`, `.3mf`, `.step`, `.glb`.
   - **Blender Cycles Polish**: Check `nm_before == 0` before calling `remove_doubles` so Manifold3D topology stays zero-defect; render light-gray `#EAECEF` catalog thumbnails + dark burgundy hero/dual-compare shots using all 40 gemstone optical materials.
4. **Generate Factory & Storefront Package**:
   - Export 2-page A4 `production_sheet.pdf`, dual-page PNGs, layered `.dxf` + symmetry two-tone `.svg`, grouped UTF-8-SIG `.csv` BOM, `production_pack.zip`, and 3:4 storefront card.
5. **Mandatory 8-Item QA Verification Gate**:
   - Assert ALL 8 checks pass: `watertight`, `single_component`, `non_manifold`, `stone_clipping`, `finger_bore`, `min_wall >= 1.1 mm`, `prong_ratio`, and `shrinkage` (`0–3%`).

## Reference Manuals (Read On Demand)

- [Gem Faceting, 8 Cuts, Multi-Stone, Internal Volume Scattering & Phenomenal Cabochon Optics](./references/gem-faceting-and-optics.md)
- [Prong Heads, 5 Filigree Baskets, Tilted Halos & Seat Cutters](./references/settings-halos-and-prongs.md)
- [5 Ring Profiles, HK Half-Sizes, Shoulders & Multi-Row Pavé](./references/shanks-and-pave.md)
- [Dual-Version Casting, 2-Page A4 PDF, Two-Tone Maps, ZIP & 8-Item QA](./references/factory-casting-and-export.md)
