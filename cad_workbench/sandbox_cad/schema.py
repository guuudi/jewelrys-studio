"""
Single Source of Truth parametric schema (RingSpec v4) shared across:
- Parametric layout solver (Shapely)
- Dual-version B-Rep CAD builder (Manifold3D: finished + casting)
- 2D numbered stone map & A4 two-page production sheet exporter
- React + Three.js Web workbench frontend
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
import json
from typing import Any, Dict, List, Literal, Optional


CutType = Literal[
    "round",
    "cushion",
    "oval",
    "emerald",
    "pear",
    "radiant",
    "marquise",
    "princess",
    "tapered_baguette",
    "cabochon",
]
ProngStyle = Literal["claw", "round", "v_prong", "bezel"]
HaloStyle = Literal["round", "tapered_baguette"]
HaloSettingStyle = Literal["shared_prong", "independent_prong", "bezel", "petal"]
HaloEdgeStyle = Literal["none", "scallop", "quatrefoil"]
BasketStyle = Literal["shared_wire", "petal_wire", "cross_wire", "arch_window", "petal_side"]
ShankProfile = Literal["comfort", "flat", "knife", "domed", "flat_rim"]
ShoulderStyle = Literal["direct", "cathedral", "split"]
SideSettingStyle = Literal["cylinder_shared", "bead", "pave_shared", "channel"]
SidePattern = Literal["uniform", "marquise_round"]
PresetCategory = Literal["halo", "three_five_stone", "solitaire", "band_pave"]
MetalFinish = Literal["polished", "satin"]


_LEGACY_BASKET_MAP: Dict[str, str] = {
    "open_gallery": "petal_wire",
    "cathedral_rail": "shared_wire",
    "tulip": "arch_window",
}


def normalize_basket_style(value: str | None) -> BasketStyle:
    raw = str(value or "petal_wire")
    mapped = _LEGACY_BASKET_MAP.get(raw, raw)
    valid = ("shared_wire", "petal_wire", "cross_wire", "arch_window", "petal_side")
    return mapped if mapped in valid else "petal_wire"  # type: ignore[return-value]


def _filter_kwargs(cls_type: type, raw: Dict[str, Any] | None) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    allowed = {f.name for f in fields(cls_type)}
    return {k: v for k, v in raw.items() if k in allowed}


@dataclass
class MainStoneSpec:
    gem_id: str = "spinel_red"
    cut: CutType = "cushion"
    width_x_mm: float = 7.0            # Across ring hoop (X)
    length_y_mm: float = 8.0           # Along finger axis (Y)
    depth_mm: float = 4.6              # Total depth (table to culet)
    elevation_mm: float = 4.2          # Main stone girdle height above inner finger circle top (+Z)
    prong_count: int = 4               # 4, 5, 6, or 8
    prong_diameter_mm: float = 0.95
    prong_style: ProngStyle = "claw"
    cluster_count: int = 1             # 1=single, 3=three-stone, 5=five-stone, 7=seven-stone
    cluster_side_ratio: float = 0.62   # Ratio of adjacent side stone width vs main stone width
    cluster_side_cut: str = "round"    # Side stone cut for 3/5/7-stone designs
    cluster_side_gem_id: str = "diamond"


@dataclass
class HaloLayerSpec:
    enabled: bool = True
    label_prefix: str = "B"                  # "B" inner halo, "D" outer halo
    gem_id: str = "diamond"
    style: HaloStyle = "tapered_baguette"
    stone_diameter_mm: float = 1.35          # Used for round melee
    baguette_length_mm: float = 2.20         # Radial length for tapered_baguette
    baguette_target_width_mm: float = 1.35   # Target center-arc width for tapered_baguette
    stone_gap_mm: float = 0.16               # Tangential gap between adjacent halo stones
    radial_gap_mm: float = 0.35              # Gap from previous boundary (main stone or inner halo)
    z_drop_mm: float = 0.38                  # Drop below main stone girdle (tiered halo look)
    deck_thickness_mm: float = 1.20          # Halo metal plate thickness
    prong_diameter_mm: float = 0.44          # Shared bead prong diameter
    setting_style: HaloSettingStyle = "shared_prong"
    tilt_deg: float = 14.0                   # Outward flower tilt angle in degrees
    edge_style: HaloEdgeStyle = "none"
    stone_count_override: Optional[int] = None


@dataclass
class BasketSpec:
    style: BasketStyle = "petal_wire"
    gallery_rail_thickness_mm: float = 0.95
    gallery_rail_width_mm: float = 0.90
    gallery_drop_mm: float = 2.6             # Distance from main girdle to lower gallery rail
    curve_factor: float = 0.55               # 0.0 straight .. 1.0 lush petal curve
    edge_style: HaloEdgeStyle = "none"

    def __post_init__(self) -> None:
        self.style = normalize_basket_style(self.style)
        self.curve_factor = max(0.0, min(1.0, float(self.curve_factor)))


@dataclass
class ShankSpec:
    hk_size: float = 14.0                    # Supports half-sizes e.g. 14.0, 14.5, 15.5
    bottom_thickness_mm: float = 1.50
    shoulder_thickness_mm: float = 1.75
    bottom_width_mm: float = 2.00
    shoulder_width_mm: float = 2.05
    side_stone_count_per_side: int = 7
    side_stone_gem_id: str = "diamond"
    side_stone_diameter_mm: float = 1.50
    side_stone_gap_mm: float = 0.18
    side_prong_diameter_mm: float = 0.48
    profile: ShankProfile = "comfort"
    shoulder_style: ShoulderStyle = "direct"
    side_setting_style: SideSettingStyle = "pave_shared"
    side_pattern: SidePattern = "uniform"
    side_end_diameter_mm: float = 1.40       # End stone diameter (graduated pavé)
    side_rows: int = 1                       # 1..3 parallel rows

    def __post_init__(self) -> None:
        self.hk_size = float(self.hk_size)
        self.side_rows = max(1, min(3, int(self.side_rows)))


@dataclass
class CastingSpec:
    shrinkage_pct: float = 1.5               # 1.5% wax/metal casting compensation
    casting_prong_extra_height_mm: float = 0.55  # Taller unbent prongs for setter
    seat_cut_radial_oversize_mm: float = 0.04
    azure_hole_ratio: float = 0.66           # Bottom light-hole ratio of stone diameter
    min_wall_warning_mm: float = 0.85


@dataclass
class RingSpec:
    preset_id: str = "spinel_double_halo_7x8"
    name_zh: str = "尖晶石枕形双层围镶戒"
    metal_id: str = "PT950"
    main_stone: MainStoneSpec = field(default_factory=MainStoneSpec)
    halos: List[HaloLayerSpec] = field(default_factory=lambda: [
        HaloLayerSpec(
            enabled=True,
            label_prefix="B",
            gem_id="diamond",
            style="tapered_baguette",
            baguette_length_mm=2.00,
            baguette_target_width_mm=1.35,
            stone_gap_mm=0.12,
            radial_gap_mm=0.35,
            z_drop_mm=0.38,
            deck_thickness_mm=1.20,
            prong_diameter_mm=0.44,
            setting_style="shared_prong",
            tilt_deg=14.0,
            edge_style="none",
        ),
        HaloLayerSpec(
            enabled=True,
            label_prefix="D",
            gem_id="diamond",
            style="round",
            stone_diameter_mm=1.35,
            stone_gap_mm=0.16,
            radial_gap_mm=0.32,
            z_drop_mm=1.05,
            deck_thickness_mm=1.15,
            prong_diameter_mm=0.44,
            setting_style="shared_prong",
            tilt_deg=24.0,
            edge_style="none",
        ),
    ])
    basket: BasketSpec = field(default_factory=BasketSpec)
    shank: ShankSpec = field(default_factory=ShankSpec)
    casting: CastingSpec = field(default_factory=CastingSpec)
    category: PresetCategory = "halo"
    sku_code: str = ""
    metal_finish: MetalFinish = "polished"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RingSpec":
        if not isinstance(data, dict):
            return cls()
        ms_kwargs = _filter_kwargs(MainStoneSpec, data.get("main_stone"))
        basket_kwargs = _filter_kwargs(BasketSpec, data.get("basket"))
        if "style" in basket_kwargs:
            basket_kwargs["style"] = normalize_basket_style(basket_kwargs["style"])
        shank_kwargs = _filter_kwargs(ShankSpec, data.get("shank"))
        casting_kwargs = _filter_kwargs(CastingSpec, data.get("casting"))

        raw_halos = data.get("halos")
        if isinstance(raw_halos, list):
            halos: List[HaloLayerSpec] = []
            for h in raw_halos:
                hk = _filter_kwargs(HaloLayerSpec, h)
                halos.append(HaloLayerSpec(**hk))
        else:
            halos = []

        cat = data.get("category", "halo")
        if cat not in ("halo", "three_five_stone", "solitaire", "band_pave"):
            cat = "halo"
        finish = data.get("metal_finish", "polished")
        if finish not in ("polished", "satin"):
            finish = "polished"

        return cls(
            preset_id=data.get("preset_id", "custom"),
            name_zh=data.get("name_zh", "定制戒指"),
            metal_id=data.get("metal_id", "PT950"),
            main_stone=MainStoneSpec(**ms_kwargs),
            halos=halos,
            basket=BasketSpec(**basket_kwargs),
            shank=ShankSpec(**shank_kwargs),
            casting=CastingSpec(**casting_kwargs),
            category=cat,  # type: ignore[arg-type]
            sku_code=str(data.get("sku_code", "") or ""),
            metal_finish=finish,  # type: ignore[arg-type]
        )


@dataclass
class StoneInstance:
    """Resolved 3D/2D placement for a single gemstone."""
    stone_id: str          # "A", "A2", "B1", ..., "D1", ..., "S1", ...
    group: str             # "main", "cluster", "halo_1", "halo_2", "shank_right", "shank_left"
    gem_id: str
    cut: CutType
    setting_type: str      # "4爪镶", "梯方轨道/共爪镶", "微钉/共爪围镶", "戒臂排镶"
    center: tuple[float, float, float]       # (x, y, z) girdle center in mm
    normal: tuple[float, float, float]       # Unit table normal vector
    angle_deg: float       # In-plane orientation angle (deg, CCW from +X)
    width_mm: float        # Local X dimension (or diameter for round)
    length_mm: float       # Local Y dimension (or radial length for baguette)
    depth_mm: float
    carat: float
    width_inner_mm: Optional[float] = None   # Tapered baguette inner edge width
    width_outer_mm: Optional[float] = None   # Tapered baguette outer edge width
    polygon_2d: List[tuple[float, float]] = field(default_factory=list)  # Top-view XY outline


@dataclass
class HaloRingGeometry2D:
    layer_index: int
    label_prefix: str
    inner_contour: List[tuple[float, float]]
    outer_contour: List[tuple[float, float]]
    z_girdle: float
    deck_thickness_mm: float
    prong_points: List[tuple[float, float, float]]  # (x, y, z_girdle)
    prong_diameter_mm: float
    tilt_deg: float = 0.0
    setting_style: str = "shared_prong"
    edge_style: str = "none"
    style: str = "round"
    stone_normals: List[tuple[float, float, float]] = field(default_factory=list)
    stone_centers_3d: List[tuple[float, float, float]] = field(default_factory=list)


@dataclass
class LayoutResult:
    spec: RingSpec
    inner_radius_mm: float
    main_girdle_z_mm: float
    main_contour_2d: List[tuple[float, float]]
    main_prong_points: List[tuple[float, float, float]]
    halo_layers: List[HaloRingGeometry2D]
    stones: List[StoneInstance]
    shank_prong_points: List[tuple[float, float, float, float]]  # (x, y, z, angle_rad_from_top)
    total_stone_count: int
    total_carat: float
    halo_max_x_mm: float
    halo_max_y_mm: float
    warnings: List[str] = field(default_factory=list)
    cluster_heads: List[Dict[str, Any]] = field(default_factory=list)


def preset_spinel_double_halo() -> RingSpec:
    """Hero preset matching the v4 video 7x8mm Cushion Spinel Double-Halo ring."""
    return RingSpec()


def preset_sapphire_single_halo() -> RingSpec:
    """Secondary preset: 6x8mm Oval Royal Blue Sapphire Single-Halo ring."""
    return RingSpec(
        preset_id="sapphire_single_halo_6x8",
        name_zh="皇家蓝宝石椭圆单层围镶戒",
        metal_id="AU750_W",
        main_stone=MainStoneSpec(
            gem_id="sapphire_royal",
            cut="oval",
            width_x_mm=6.0,
            length_y_mm=8.0,
            depth_mm=4.4,
            elevation_mm=3.8,
            prong_count=4,
            prong_diameter_mm=0.90,
            prong_style="claw",
        ),
        halos=[
            HaloLayerSpec(
                enabled=True,
                label_prefix="B",
                gem_id="diamond",
                style="round",
                stone_diameter_mm=1.40,
                stone_gap_mm=0.16,
                radial_gap_mm=0.35,
                z_drop_mm=0.45,
                deck_thickness_mm=1.15,
                prong_diameter_mm=0.46,
                setting_style="shared_prong",
                tilt_deg=12.0,
            )
        ],
        basket=BasketSpec(style="petal_wire", curve_factor=0.50),
        shank=ShankSpec(
            hk_size=12.0,
            bottom_thickness_mm=1.55,
            shoulder_thickness_mm=1.90,
            bottom_width_mm=1.95,
            shoulder_width_mm=2.20,
            side_stone_count_per_side=6,
            side_stone_diameter_mm=1.35,
        ),
    )
