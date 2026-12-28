export type CutType =
  | 'round'
  | 'cushion'
  | 'oval'
  | 'emerald'
  | 'pear'
  | 'radiant'
  | 'marquise'
  | 'princess'
  | 'tapered_baguette'
  | 'cabochon';

export type ProngStyle = 'claw' | 'round' | 'v_prong' | 'bezel';
export type HaloStyle = 'round' | 'tapered_baguette';
export type HaloSettingStyle = 'shared_prong' | 'independent_prong' | 'bezel' | 'petal';
export type HaloEdgeStyle = 'none' | 'scallop' | 'quatrefoil';
export type BasketStyle =
  | 'shared_wire'
  | 'petal_wire'
  | 'cross_wire'
  | 'arch_window'
  | 'petal_side';
export type ShankProfile = 'comfort' | 'flat' | 'knife' | 'domed' | 'flat_rim';
export type ShoulderStyle = 'direct' | 'cathedral' | 'split';
export type SideSettingStyle = 'cylinder_shared' | 'bead' | 'pave_shared' | 'channel';
export type SidePattern = 'uniform' | 'marquise_round';
export type PresetCategory = 'halo' | 'three_five_stone' | 'solitaire' | 'band_pave';
export type MetalFinish = 'polished' | 'satin';

export interface MainStoneSpec {
  gem_id: string;
  cut: CutType;
  width_x_mm: number;
  length_y_mm: number;
  depth_mm: number;
  elevation_mm: number;
  prong_count: number;
  prong_diameter_mm: number;
  prong_style?: ProngStyle;
  cluster_count?: number;
  cluster_side_ratio?: number;
  cluster_side_cut?: string;
  cluster_side_gem_id?: string;
}

export interface HaloLayerSpec {
  enabled: boolean;
  label_prefix: string;
  gem_id: string;
  style: HaloStyle;
  stone_diameter_mm: number;
  baguette_length_mm: number;
  baguette_target_width_mm: number;
  stone_gap_mm: number;
  radial_gap_mm: number;
  z_drop_mm: number;
  deck_thickness_mm: number;
  prong_diameter_mm: number;
  setting_style?: HaloSettingStyle;
  tilt_deg?: number;
  edge_style?: HaloEdgeStyle;
  stone_count_override?: number | null;
}

export interface BasketSpec {
  style: BasketStyle;
  gallery_rail_thickness_mm: number;
  gallery_rail_width_mm: number;
  gallery_drop_mm: number;
  curve_factor?: number;
  edge_style?: HaloEdgeStyle;
}

export interface ShankSpec {
  hk_size: number;
  bottom_thickness_mm: number;
  shoulder_thickness_mm: number;
  bottom_width_mm: number;
  shoulder_width_mm: number;
  side_stone_count_per_side: number;
  side_stone_gem_id: string;
  side_stone_diameter_mm: number;
  side_stone_gap_mm: number;
  side_prong_diameter_mm: number;
  profile?: ShankProfile;
  shoulder_style?: ShoulderStyle;
  side_setting_style?: SideSettingStyle;
  side_pattern?: SidePattern;
  side_end_diameter_mm?: number;
  side_rows?: number;
}

export interface CastingSpec {
  shrinkage_pct: number;
  casting_prong_extra_height_mm: number;
  seat_cut_radial_oversize_mm: number;
  azure_hole_ratio: number;
  min_wall_warning_mm: number;
}

export interface RingSpec {
  preset_id: string;
  name_zh: string;
  metal_id: string;
  main_stone: MainStoneSpec;
  halos: HaloLayerSpec[];
  basket: BasketSpec;
  shank: ShankSpec;
  casting: CastingSpec;
  category?: PresetCategory;
  sku_code?: string;
  metal_finish?: MetalFinish;
}

export interface GemstoneInfo {
  id: string;
  name_zh: string;
  name_en: string;
  sg: number;
  ior: number;
  dispersion: number;
  color_hex: string;
  rgb: [number, number, number];
  category_zh?: string;
}

export interface MetalInfo {
  id: string;
  name_zh: string;
  name_en: string;
  density: number;
  default_shrinkage_pct: number;
  price_per_g_cny: number;
  color_hex: string;
  rgb: [number, number, number];
}

export interface HkSizeInfo {
  hk: number;
  diameter_mm: number;
  circumference_mm: number;
  us: number;
}

export interface CatalogResponse {
  presets: RingSpec[];
  preset_thumbs?: Record<string, string>;
  gemstones: GemstoneInfo[];
  metals: MetalInfo[];
  hk_sizes: Record<string, number>;
  hk_size_table?: Record<string, HkSizeInfo>;
  blender_available: boolean;
  showcase_video_url: string | null;
}

export interface GroupedStoneRow {
  group: string;
  gem_name_zh: string;
  cut: string;
  setting_type: string;
  id_range: string;
  count: number;
  total_carat: number;
  spec_mm: string;
}

export interface AuditCheckItem {
  id: string;
  label_zh: string;
  passed: boolean;
  value: string;
  target: string;
}

export interface MeshAuditReport {
  passed: boolean;
  is_watertight: boolean;
  connected_components: number;
  non_manifold_edges: number;
  stone_clipping_pairs: number;
  clipping_details: string[];
  finger_bore_intrusion_mm: number;
  max_bead_gap_error_mm: number;
  notes: string[];
  checks?: AuditCheckItem[];
}

export interface BuildReport {
  preset_id: string;
  name_zh: string;
  sku_code?: string;
  elevation_levels_mm?: Record<string, number>;
  casting_weight_g?: number;
  wax_weight_g?: number;
  summary: {
    total_stone_count: number;
    total_carat: number;
    metal_name_zh: string;
    metal_weight_g: number;
    casting_weight_g?: number;
    wax_weight_g?: number;
    casting_shrinkage_pct: number;
    casting_is_watertight: boolean;
    hk_ring_size: number;
    inner_diameter_mm: number;
    circumference_mm?: number;
    us_size?: number;
    prong_diameter_mm?: number;
    top_height_mm: number;
    bottom_thickness_mm: number;
    shoulder_width_mm: number;
    overall_bbox_mm: [number, number, number];
    elevation_levels_mm?: Record<string, number>;
  };
  grouped_stones: GroupedStoneRow[];
  reference_cost_cny: {
    metal_with_loss: number;
    setting_labor: number;
    cad_and_wax: number;
    note: string;
  };
  warnings: string[];
  audit?: MeshAuditReport | null;
}

export interface BuildResponse {
  job_id: string;
  sku_code?: string;
  build_ms: number;
  spec: RingSpec;
  report: BuildReport;
  files: Record<string, string>;
  stone_map_svg: string;
}

export interface SavedScheme {
  id: string;
  name: string;
  saved_at: string;
  spec: RingSpec;
  sku_code?: string;
  thumbnail?: string;
}
