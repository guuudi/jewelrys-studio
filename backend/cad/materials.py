"""
Gemstone (55 presets in 5 boutique categories with Monograph v2.0 optical physics constants),
Sellmeier / Cauchy RGB dispersion solver, precious metal, HK half-size ring table,
and carat estimation helpers (v4.1).

Optical constants synthesized from:
  宝石光学物理与图形学渲染底层原理手册 v2.0 (Ch. 5 & Ch. 7, pp. 12–21).
All dimensions in millimeters (mm), densities/SG in g/cm^3, wavelengths in micrometers (um).
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class GemstoneMaterial:
    id: str
    name_zh: str
    name_en: str
    category_zh: str   # 5 categories: 高火彩·钻石族, 刚玉·尖晶族, 石榴·绿柱族, 碧玺·水晶族, 欧泊族
    sg: float          # Specific gravity (g/cm^3)
    ior: float         # Principal refractive index n_D (589.3 nm)
    dispersion: float  # Gemological B-G dispersion (430.8 - 687.0 nm)
    color_hex: str     # Display hex color
    rgb: tuple[float, float, float]
    # Monograph v2.0 Ch. 7 physical optical extensions (backward-compatible defaults)
    optical_class: str = "isotropic"          # "isotropic" | "uniaxial_pos" | "uniaxial_neg" | "biaxial_pos" | "biaxial_neg" | "aggregate"
    birefringence: float = 0.0                # Exact δ (signed: '+' positive, '-' negative)
    pleochroic_hex: str = ""                  # Secondary crystal-axis absorption tint (dichroic/trichroic)
    fluorescence_hex: str = ""                # BBRRDF UV reradiation color (Cr3+, Eu2+, Pyrene, etc.)
    fluorescence_strength: float = 0.0        # Relative fluorescence intensity [0.0 .. 1.0]
    optical_effect: str = "none"              # "none" | "jardin" | "bragg_opal" | "airy_thinfilm" | "aventurescence" | "chatoyancy" | "jade_sss" | "opaque_pyrite"


@dataclass(frozen=True)
class MetalMaterial:
    id: str
    name_zh: str
    name_en: str
    density: float          # g/cm^3
    default_shrinkage_pct: float
    price_per_g_cny: float  # Editable reference price
    color_hex: str
    rgb: tuple[float, float, float]


GEMSTONE_CATEGORIES_ZH: List[str] = [
    "高火彩·钻石族",
    "刚玉·尖晶族",
    "石榴·绿柱族",
    "碧玺·水晶族",
    "欧泊族",
]


def _hex_to_rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _gem(
    gid: str,
    zh: str,
    en: str,
    cat_zh: str,
    sg: float,
    ior: float,
    disp: float,
    color_hex: str,
    *,
    optical_class: str = "isotropic",
    birefringence: float = 0.0,
    pleochroic_hex: str = "",
    fluorescence_hex: str = "",
    fluorescence_strength: float = 0.0,
    optical_effect: str = "none",
) -> GemstoneMaterial:
    return GemstoneMaterial(
        id=gid,
        name_zh=zh,
        name_en=en,
        category_zh=cat_zh,
        sg=sg,
        ior=ior,
        dispersion=disp,
        color_hex=color_hex,
        rgb=_hex_to_rgb(color_hex),
        optical_class=optical_class,
        birefringence=birefringence,
        pleochroic_hex=pleochroic_hex,
        fluorescence_hex=fluorescence_hex,
        fluorescence_strength=fluorescence_strength,
        optical_effect=optical_effect,
    )


# 55 curated jewelry gemstones organized into 5 boutique categories (exact Monograph v2.0 Ch. 7 constants)
GEMSTONES: Dict[str, GemstoneMaterial] = {g.id: g for g in [
    # 1. 高火彩·钻石族 (12)
    _gem("diamond", "白钻", "Diamond", "高火彩·钻石族", 3.52, 2.4175, 0.0444, "#F5F8FF",
         fluorescence_hex="#6FA8FF", fluorescence_strength=0.10),
    _gem("yellow_diamond", "黄钻", "Yellow Diamond", "高火彩·钻石族", 3.52, 2.4175, 0.0444, "#F7D94C"),
    _gem("pink_diamond", "粉钻", "Pink Diamond", "高火彩·钻石族", 3.52, 2.4175, 0.0444, "#F4A7C1"),
    _gem("blue_diamond", "蓝钻", "Blue Diamond", "高火彩·钻石族", 3.52, 2.4175, 0.0444, "#7AB8F5"),
    _gem("champagne_diamond", "香槟钻", "Champagne Diamond", "高火彩·钻石族", 3.52, 2.4175, 0.0444, "#D7B38A"),
    _gem("black_diamond", "黑钻", "Black Diamond", "高火彩·钻石族", 3.52, 2.4175, 0.0200, "#23252A"),
    _gem("moissanite", "莫桑钻", "Moissanite", "高火彩·钻石族", 3.22, 2.647, 0.1040, "#F0F6FF",
         optical_class="uniaxial_pos", birefringence=0.0415),
    _gem("zircon_blue", "蓝锆石", "High Blue Zircon", "高火彩·钻石族", 4.68, 1.925, 0.0386, "#36B4E0",
         optical_class="uniaxial_pos", birefringence=0.0590, pleochroic_hex="#DCEEFF"),
    _gem("demantoid", "翠榴石", "Demantoid Garnet", "高火彩·钻石族", 3.86, 1.887, 0.0565, "#23B54B"),
    _gem("sphene", "榍石", "Sphene (Titanite)", "高火彩·钻石族", 3.52, 1.905, 0.0510, "#C7D82E",
         optical_class="biaxial_pos", birefringence=0.1150, pleochroic_hex="#B56E22"),
    _gem("benitoite", "蓝锥矿", "Benitoite", "高火彩·钻石族", 3.65, 1.757, 0.0440, "#2D5BE3",
         optical_class="uniaxial_pos", birefringence=0.0470, pleochroic_hex="#E6ECFF",
         fluorescence_hex="#3596FF", fluorescence_strength=0.28),
    _gem("cz", "立方氧化锆", "Cubic Zirconia", "高火彩·钻石族", 5.80, 2.158, 0.0604, "#F7F9FF"),

    # 2. 刚玉·尖晶族 (12)
    _gem("spinel_red", "红尖晶石", "Red / Jedi Spinel", "刚玉·尖晶族", 3.60, 1.718, 0.0202, "#E0262A",
         fluorescence_hex="#FF1E32", fluorescence_strength=0.36),
    _gem("spinel_pink", "粉尖晶石", "Pink Spinel", "刚玉·尖晶族", 3.60, 1.718, 0.0202, "#EC5888",
         fluorescence_hex="#FF3B7F", fluorescence_strength=0.22),
    _gem("spinel_cobalt", "钴尖晶石", "Cobalt Spinel", "刚玉·尖晶族", 3.60, 1.720, 0.0202, "#1E4FD8",
         fluorescence_hex="#FF3850", fluorescence_strength=0.06),
    _gem("spinel_lavender", "薰衣草尖晶", "Lavender Spinel", "刚玉·尖晶族", 3.60, 1.718, 0.0202, "#A989D6"),
    _gem("ruby", "鸽血红宝石", "Ruby", "刚玉·尖晶族", 4.00, 1.770, 0.0181, "#C6102E",
         optical_class="uniaxial_neg", birefringence=-0.0081, pleochroic_hex="#E83B1E",
         fluorescence_hex="#FF143C", fluorescence_strength=0.30),
    _gem("sapphire_royal", "皇家蓝宝石", "Royal Blue Sapphire", "刚玉·尖晶族", 4.00, 1.770, 0.0181, "#1638A8",
         optical_class="uniaxial_neg", birefringence=-0.0081, pleochroic_hex="#0F528A"),
    _gem("sapphire_cornflower", "矢车菊蓝宝", "Cornflower Sapphire", "刚玉·尖晶族", 4.00, 1.769, 0.0181, "#3568E0",
         optical_class="uniaxial_neg", birefringence=-0.0081, pleochroic_hex="#0F528A"),
    _gem("sapphire_pink", "粉色蓝宝石", "Pink Sapphire", "刚玉·尖晶族", 4.00, 1.770, 0.0181, "#E86FA5",
         optical_class="uniaxial_neg", birefringence=-0.0081, pleochroic_hex="#F29E79",
         fluorescence_hex="#FF4D8A", fluorescence_strength=0.18),
    _gem("sapphire_yellow", "黄色蓝宝石", "Yellow Sapphire", "刚玉·尖晶族", 4.00, 1.770, 0.0181, "#F2BE2C",
         optical_class="uniaxial_neg", birefringence=-0.0081, pleochroic_hex="#D99B26"),
    _gem("padparadscha", "帕帕拉恰", "Padparadscha", "刚玉·尖晶族", 4.00, 1.770, 0.0181, "#F28B72",
         optical_class="uniaxial_neg", birefringence=-0.0081, pleochroic_hex="#F5B461",
         fluorescence_hex="#FF6B4A", fluorescence_strength=0.16),
    _gem("alexandrite", "亚历山大变石", "Alexandrite", "刚玉·尖晶族", 3.73, 1.746, 0.0171, "#2E8A78",
         optical_class="biaxial_pos", birefringence=0.0076, pleochroic_hex="#8C1D52",
         fluorescence_hex="#FF2E5B", fluorescence_strength=0.14),
    _gem("chrysoberyl", "金绿宝石", "Chrysoberyl", "刚玉·尖晶族", 3.73, 1.747, 0.0171, "#D9C848",
         optical_class="biaxial_pos", birefringence=0.0080, pleochroic_hex="#B3982D",
         optical_effect="chatoyancy"),

    # 3. 石榴·绿柱族 (12)
    _gem("emerald", "祖母绿", "Emerald", "石榴·绿柱族", 2.72, 1.578, 0.0140, "#0E8E52",
         optical_class="uniaxial_neg", birefringence=-0.0060, pleochroic_hex="#126B58",
         fluorescence_hex="#E03A3E", fluorescence_strength=0.08, optical_effect="jardin"),
    _gem("tsavorite", "沙弗莱石", "Tsavorite", "石榴·绿柱族", 3.61, 1.740, 0.0277, "#15A84F"),
    _gem("aquamarine", "海蓝宝", "Aquamarine", "石榴·绿柱族", 2.70, 1.577, 0.0140, "#7FD8E8",
         optical_class="uniaxial_neg", birefringence=-0.0060, pleochroic_hex="#E2F4FA"),
    _gem("morganite", "摩根石", "Morganite", "石榴·绿柱族", 2.80, 1.588, 0.0140, "#F5B8B4",
         optical_class="uniaxial_neg", birefringence=-0.0080, pleochroic_hex="#F09FB6",
         fluorescence_hex="#FF9AB0", fluorescence_strength=0.08),
    _gem("garnet_spessartite", "芬达石", "Spessartite Garnet", "石榴·绿柱族", 4.18, 1.800, 0.0267, "#EE6A1A"),
    _gem("garnet_rhodolite", "镁铝榴石", "Rhodolite Garnet", "石榴·绿柱族", 3.84, 1.760, 0.0230, "#9B1D4E"),
    _gem("garnet_malaya", "马莱亚石榴石", "Malaya Garnet", "石榴·绿柱族", 3.85, 1.765, 0.0245, "#E87A5C",
         fluorescence_hex="#FF3C4D", fluorescence_strength=0.10),
    _gem("peridot", "橄榄石", "Peridot", "石榴·绿柱族", 3.34, 1.670, 0.0198, "#8AC926",
         optical_class="biaxial_pos", birefringence=0.0360, pleochroic_hex="#A4C439"),
    _gem("jadeite", "帝王绿翡翠", "Imperial Jadeite", "石榴·绿柱族", 3.34, 1.660, 0.0080, "#1AA35B",
         optical_class="aggregate", optical_effect="jade_sss"),
    _gem("nephrite", "和田玉", "Nephrite Jade", "石榴·绿柱族", 2.98, 1.615, 0.0080, "#E8EADF",
         optical_class="aggregate", optical_effect="jade_sss"),
    _gem("turquoise", "绿松石", "Turquoise", "石榴·绿柱族", 2.72, 1.610, 0.0080, "#38B6C8",
         optical_class="aggregate", optical_effect="jade_sss"),
    _gem("lapis_lazuli", "青金石", "Lapis Lazuli", "石榴·绿柱族", 2.80, 1.500, 0.0080, "#1C3F94",
         optical_class="aggregate", optical_effect="opaque_pyrite"),

    # 4. 碧玺·水晶族 (12)
    _gem("paraiba", "帕拉伊巴碧玺", "Paraiba Tourmaline", "碧玺·水晶族", 3.06, 1.638, 0.0169, "#2CE3D6",
         optical_class="uniaxial_neg", birefringence=-0.0200, pleochroic_hex="#1EC8A5"),
    _gem("tourmaline_rubellite", "卢比莱红碧玺", "Rubellite Tourmaline", "碧玺·水晶族", 3.06, 1.639, 0.0169, "#C82258",
         optical_class="uniaxial_neg", birefringence=-0.0200, pleochroic_hex="#EB6B88"),
    _gem("tourmaline_green", "绿碧玺", "Green Tourmaline", "碧玺·水晶族", 3.08, 1.642, 0.0170, "#1A7D56",
         optical_class="uniaxial_neg", birefringence=-0.0210, pleochroic_hex="#739E2B"),
    _gem("tourmaline_indicolite", "蓝碧玺", "Indicolite", "碧玺·水晶族", 3.08, 1.642, 0.0170, "#1F6D8F",
         optical_class="uniaxial_neg", birefringence=-0.0210, pleochroic_hex="#123859"),
    _gem("tanzanite", "坦桑石", "Tanzanite", "碧玺·水晶族", 3.35, 1.694, 0.0298, "#4B3DC8",
         optical_class="biaxial_pos", birefringence=0.0120, pleochroic_hex="#7E2A9E"),
    _gem("topaz_imperial", "帝王托帕石", "Imperial Topaz", "碧玺·水晶族", 3.53, 1.619, 0.0140, "#E69535",
         optical_class="biaxial_pos", birefringence=0.0085, pleochroic_hex="#F2B872",
         fluorescence_hex="#FFB84D", fluorescence_strength=0.10),
    _gem("topaz_london_blue", "伦敦蓝托帕", "London Blue Topaz", "碧玺·水晶族", 3.53, 1.619, 0.0140, "#245C84",
         optical_class="biaxial_pos", birefringence=0.0085, pleochroic_hex="#5A88A8"),
    _gem("amethyst", "紫水晶", "Amethyst", "碧玺·水晶族", 2.65, 1.5442, 0.0133, "#8341B8",
         optical_class="uniaxial_pos", birefringence=0.0091, pleochroic_hex="#9B387C"),
    _gem("citrine", "黄水晶", "Citrine", "碧玺·水晶族", 2.65, 1.5442, 0.0133, "#E8A620",
         optical_class="uniaxial_pos", birefringence=0.0091, pleochroic_hex="#F2C864"),
    _gem("kunzite", "紫锂辉石", "Kunzite", "碧玺·水晶族", 3.18, 1.666, 0.0170, "#E3A7E8",
         optical_class="biaxial_pos", birefringence=0.0160, pleochroic_hex="#F5D0F5",
         fluorescence_hex="#FF82B8", fluorescence_strength=0.15),
    _gem("andalusite", "红柱石", "Andalusite", "碧玺·水晶族", 3.15, 1.638, 0.0158, "#8A8D3A",
         optical_class="biaxial_neg", birefringence=-0.0110, pleochroic_hex="#9E3A1E"),
    _gem("iolite", "堇青石", "Iolite (Cordierite)", "碧玺·水晶族", 2.61, 1.547, 0.0170, "#505BA3",
         optical_class="biaxial_neg", birefringence=-0.0090, pleochroic_hex="#9DA6B8"),

    # 5. 欧泊族 (7)
    _gem("opal_white", "白欧泊", "White Opal", "欧泊族", 2.10, 1.450, 0.0017, "#EDE8F5",
         optical_effect="bragg_opal"),
    _gem("opal_black", "贵黑欧泊", "Precious Black Opal", "欧泊族", 2.10, 1.450, 0.0017, "#1E2832",
         optical_effect="bragg_opal"),
    _gem("moonstone", "月光石", "Moonstone", "欧泊族", 2.58, 1.522, 0.0120, "#DCE8F7",
         optical_class="biaxial_neg", birefringence=-0.0080, optical_effect="airy_thinfilm"),
    _gem("labradorite", "拉长石", "Labradorite", "欧泊族", 2.69, 1.563, 0.0120, "#4E6878",
         optical_class="biaxial_pos", birefringence=0.0090, optical_effect="airy_thinfilm"),
    _gem("sunstone", "日光石", "Sunstone", "欧泊族", 2.65, 1.542, 0.0120, "#E07A48",
         optical_class="biaxial_pos", birefringence=0.0100, optical_effect="aventurescence"),
    _gem("pearl", "天然珍珠", "Natural Pearl", "欧泊族", 2.74, 1.580, 0.0100, "#F5EFE6",
         optical_class="aggregate", optical_effect="airy_thinfilm"),
    _gem("amber_blue", "多米尼加蓝珀", "Dominican Blue Amber", "欧泊族", 1.07, 1.540, 0.0060, "#D9922B",
         fluorescence_hex="#1CE8D0", fluorescence_strength=0.42),
]}


# ---------------------------------------------------------------------------
# Measured Sellmeier & Laurent / Cauchy RGB Dispersion Solver (Monograph Ch. 7.2)
# ---------------------------------------------------------------------------

# Each entry is list of (B_i, C_i_um2) for n^2(λ) = 1 + sum(B_i * λ^2 / (λ^2 - C_i))
_SELLMEIER_COEFFS: Dict[str, List[Tuple[float, float]]] = {
    # Diamond — Peter (1923), Z. Physik 15 (0.226 - 0.760 um)
    "diamond": [
        (0.3306, 0.030625),
        (4.3356, 0.011236),
    ],
    # Corundum (o-wave) — Malitson (1962), JOSA 52 (0.265 - 5.577 um)
    "corundum": [
        (1.4313493, 5.2799261e-3),
        (0.65054713, 1.42382647e-2),
        (5.3414021, 325.017834),
    ],
    # Spinel (MgAl2O4) — Tropf & Thomas (1991), Palik Vol. II (0.35 - 5.5 um)
    "spinel": [
        (1.8938, 9.8843e-3),
        (3.0755, 250.4623),
    ],
    # Fused Silica (SiO2) — Malitson (1965), JOSA 55 (0.21 - 3.71 um)
    "fused_silica": [
        (0.6961663, 4.679148e-3),
        (0.4079426, 1.351206e-2),
        (0.8974794, 97.93400),
    ],
}

_DIAMOND_IDS = {"diamond", "yellow_diamond", "pink_diamond", "blue_diamond", "champagne_diamond", "black_diamond"}
_CORUNDUM_IDS = {"ruby", "sapphire_royal", "sapphire_cornflower", "sapphire_pink", "sapphire_yellow", "padparadscha"}
_SPINEL_IDS = {"spinel_red", "spinel_pink", "spinel_cobalt", "spinel_lavender"}
_QUARTZ_IDS = {"amethyst", "citrine"}

# Exact RGB spectral wavelengths in micrometers (Monograph Ch. 7.2)
_LAMBDA_R_UM = 0.656   # 656 nm (C-line)
_LAMBDA_G_UM = 0.550   # 550 nm (Green peak)
_LAMBDA_B_UM = 0.450   # 450 nm (Blue peak)


def _eval_sellmeier(coeffs: List[Tuple[float, float]], lam_um: float) -> float:
    l2 = lam_um * lam_um
    n2 = 1.0
    for b_i, c_i in coeffs:
        n2 += (b_i * l2) / (l2 - c_i)
    return math.sqrt(max(1.0, n2))


def _eval_quartz_laurent_o(lam_um: float) -> float:
    """Crystalline alpha-quartz ordinary-ray Laurent polynomial (Monograph p. 21)."""
    l2 = lam_um * lam_um
    n2 = (
        2.3573
        - 0.01170 * l2
        + 0.01054 / l2
        + 1.3414e-4 / (l2 * l2)
        - 4.4537e-7 / (l2 * l2 * l2)
    )
    return math.sqrt(max(1.0, n2))


def _eval_cauchy(n_d: float, disp_bg: float, lam_um: float) -> float:
    """Exact two-term Cauchy inverse from n_D (589.3nm) and B-G dispersion (Monograph p. 21)."""
    b = max(0.0, disp_bg) / 3.27035
    a = n_d - b / (0.5893 * 0.5893)
    return a + b / (lam_um * lam_um)


def compute_sellmeier_cauchy_rgb(gem: GemstoneMaterial) -> tuple[float, float, float]:
    """
    Compute physically accurate RGB refractive indices (n_R_656nm, n_G_550nm, n_B_450nm)
    for any GemstoneMaterial using measured Sellmeier tables (Diamond, Corundum, Spinel,
    Quartz/Fused Silica) or the Monograph p. 21 two-term Cauchy inverse.
    """
    gid = gem.id
    if gid in _DIAMOND_IDS:
        coeffs = _SELLMEIER_COEFFS["diamond"]
        return (
            round(_eval_sellmeier(coeffs, _LAMBDA_R_UM), 5),
            round(_eval_sellmeier(coeffs, _LAMBDA_G_UM), 5),
            round(_eval_sellmeier(coeffs, _LAMBDA_B_UM), 5),
        )
    if gid in _CORUNDUM_IDS:
        coeffs = _SELLMEIER_COEFFS["corundum"]
        return (
            round(_eval_sellmeier(coeffs, _LAMBDA_R_UM), 5),
            round(_eval_sellmeier(coeffs, _LAMBDA_G_UM), 5),
            round(_eval_sellmeier(coeffs, _LAMBDA_B_UM), 5),
        )
    if gid in _SPINEL_IDS:
        coeffs = _SELLMEIER_COEFFS["spinel"]
        return (
            round(_eval_sellmeier(coeffs, _LAMBDA_R_UM), 5),
            round(_eval_sellmeier(coeffs, _LAMBDA_G_UM), 5),
            round(_eval_sellmeier(coeffs, _LAMBDA_B_UM), 5),
        )
    if gid in _QUARTZ_IDS:
        return (
            round(_eval_quartz_laurent_o(_LAMBDA_R_UM), 5),
            round(_eval_quartz_laurent_o(_LAMBDA_G_UM), 5),
            round(_eval_quartz_laurent_o(_LAMBDA_B_UM), 5),
        )
    if gid == "fused_silica":
        coeffs = _SELLMEIER_COEFFS["fused_silica"]
        return (
            round(_eval_sellmeier(coeffs, _LAMBDA_R_UM), 5),
            round(_eval_sellmeier(coeffs, _LAMBDA_G_UM), 5),
            round(_eval_sellmeier(coeffs, _LAMBDA_B_UM), 5),
        )
    # Two-term Cauchy inverse from measured n_D and B-G dispersion
    return (
        round(_eval_cauchy(gem.ior, gem.dispersion, _LAMBDA_R_UM), 5),
        round(_eval_cauchy(gem.ior, gem.dispersion, _LAMBDA_G_UM), 5),
        round(_eval_cauchy(gem.ior, gem.dispersion, _LAMBDA_B_UM), 5),
    )


METALS: Dict[str, MetalMaterial] = {m.id: m for m in [
    MetalMaterial("PT950", "PT950 铂金", "Platinum 950", 20.1, 1.5, 420.0, "#E3E7EC", _hex_to_rgb("#E3E7EC")),
    MetalMaterial("AU750_W", "18K 白金", "18K White Gold", 15.5, 1.8, 560.0, "#ECEEF2", _hex_to_rgb("#ECEEF2")),
    MetalMaterial("AU750_Y", "18K 黄金", "18K Yellow Gold", 15.5, 1.8, 560.0, "#E7C47B", _hex_to_rgb("#E7C47B")),
    MetalMaterial("AU750_R", "18K 玫瑰金", "18K Rose Gold", 15.1, 1.8, 560.0, "#E5A692", _hex_to_rgb("#E5A692")),
    MetalMaterial("AG925", "S925 纯银", "925 Sterling Silver", 10.36, 2.0, 15.0, "#DDE1E6", _hex_to_rgb("#DDE1E6")),
]}


# Anchors: (hk_size, diameter_mm, circumference_mm, us_size)
_HK_ANCHORS: List[tuple[float, float, float, float]] = [
    (6.0, 14.00, 44.0, 3.0),
    (8.0, 14.70, 46.2, 4.0),
    (10.0, 15.40, 48.4, 4.75),
    (12.0, 16.12, 50.6, 5.5),
    (14.0, 16.84, 52.9, 6.5),
    (15.5, 17.40, 54.5, 7.0),
    (17.0, 17.95, 56.4, 7.75),
    (19.0, 18.68, 58.7, 8.75),
    (21.0, 19.42, 61.0, 9.5),
    (24.0, 20.52, 64.5, 11.0),
]


def _interp_anchor(hk: float, col: int) -> float:
    if hk <= _HK_ANCHORS[0][0]:
        a0, a1 = _HK_ANCHORS[0], _HK_ANCHORS[1]
        t = (hk - a0[0]) / (a1[0] - a0[0])
        return a0[col] + t * (a1[col] - a0[col])
    if hk >= _HK_ANCHORS[-1][0]:
        a0, a1 = _HK_ANCHORS[-2], _HK_ANCHORS[-1]
        t = (hk - a0[0]) / (a1[0] - a0[0])
        return a0[col] + t * (a1[col] - a0[col])
    for i in range(len(_HK_ANCHORS) - 1):
        a0, a1 = _HK_ANCHORS[i], _HK_ANCHORS[i + 1]
        if a0[0] <= hk <= a1[0]:
            t = (hk - a0[0]) / (a1[0] - a0[0])
            return a0[col] + t * (a1[col] - a0[col])
    return _HK_ANCHORS[4][col]


def _hk_key(hk: float) -> str:
    return str(int(hk)) if abs(hk - round(hk)) < 1e-6 else f"{hk:.1f}"


# Half-size Hong Kong / China standard ring size table (6.0 .. 24.0 step 0.5)
HK_RING_SIZES_INFO: Dict[str, dict] = {}
for _half_idx in range(12, 49):
    _hk = _half_idx * 0.5
    _d = round(_interp_anchor(_hk, 1), 2)
    _circ = round(_interp_anchor(_hk, 2), 1)
    _us_raw = _interp_anchor(_hk, 3)
    _us = round(_us_raw * 4.0) / 4.0
    HK_RING_SIZES_INFO[_hk_key(_hk)] = {
        "hk": float(_hk),
        "diameter_mm": _d,
        "circumference_mm": _circ,
        "us": _us,
    }

# Backward-compatible integer HK ring size -> inner diameter (mm)
HK_RING_SIZES_MM: Dict[int, float] = {
    int(v["hk"]): float(v["diameter_mm"])
    for v in HK_RING_SIZES_INFO.values()
    if abs(v["hk"] - round(v["hk"])) < 1e-6
}


def get_hk_size_info(hk_size: float) -> dict:
    """Lookup HK ring size info supporting half-sizes (e.g. 14.0, 14.5, 15.5) with smooth fallback."""
    hk = float(hk_size)
    key = _hk_key(hk)
    if key in HK_RING_SIZES_INFO:
        return dict(HK_RING_SIZES_INFO[key])
    key_half = _hk_key(round(hk * 2.0) * 0.5)
    if abs(hk - round(hk * 2.0) * 0.5) < 1e-4 and key_half in HK_RING_SIZES_INFO:
        return dict(HK_RING_SIZES_INFO[key_half])
    d = round(_interp_anchor(hk, 1), 2)
    circ = round(math.pi * d, 1)
    us = round(_interp_anchor(hk, 3) * 4.0) / 4.0
    return {"hk": hk, "diameter_mm": d, "circumference_mm": circ, "us": us}


# Shape factors for diamond (SG=3.52): ct = L * W * D * (SG / 3.52) * factor
CUT_WEIGHT_FACTORS: Dict[str, float] = {
    "round": 0.0061,
    "cushion": 0.0079,
    "oval": 0.0062,
    "emerald": 0.0084,
    "pear": 0.0059,
    "radiant": 0.0078,
    "marquise": 0.0058,
    "princess": 0.0083,
    "tapered_baguette": 0.0080,
    "cabochon": 0.0091,
}


def estimate_carat_weight(
    cut: str,
    length_mm: float,
    width_mm: float,
    depth_mm: float,
    gem_id: str = "diamond",
    width_inner_mm: float | None = None,
    width_outer_mm: float | None = None,
) -> float:
    """Estimate gemstone carat weight from mm dimensions, cut factor, and SG."""
    gem = GEMSTONES.get(gem_id, GEMSTONES["diamond"])
    factor = CUT_WEIGHT_FACTORS.get(cut, 0.0065)
    eff_w = width_mm
    if cut == "tapered_baguette" and width_inner_mm is not None and width_outer_mm is not None:
        eff_w = 0.5 * (width_inner_mm + width_outer_mm)
    ct = length_mm * eff_w * depth_mm * (gem.sg / 3.52) * factor
    return round(max(ct, 0.001), 4)


def ring_inner_diameter_mm(hk_size: float) -> float:
    return float(get_hk_size_info(hk_size)["diameter_mm"])
