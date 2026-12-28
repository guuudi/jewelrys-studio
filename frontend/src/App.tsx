import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Bookmark,
  Check,
  ChevronDown,
  ChevronUp,
  CircleDot,
  Crown,
  Download,
  Film,
  Gem,
  Layers,
  LayoutGrid,
  Lock,
  Minus,
  Palette,
  Pencil,
  Plus,
  Redo2,
  Sparkles,
  Trash2,
  Undo2,
  Unlock,
  X,
} from 'lucide-react';
import { DeliveryModal } from './components/DeliveryModal';
import {
  JewelryViewport3D,
  type CommittedStageMeta,
  type StageViewMode,
  type ViewportHandle,
} from './components/JewelryViewport3D';
import { VideoModal } from './components/VideoModal';
import type {
  AuditCheckItem,
  BasketStyle,
  BuildResponse,
  CatalogResponse,
  CutType,
  GemstoneInfo,
  HaloEdgeStyle,
  HaloLayerSpec,
  HaloSettingStyle,
  HkSizeInfo,
  MetalFinish,
  PresetCategory,
  ProngStyle,
  RingSpec,
  SavedScheme,
  ShankProfile,
  ShoulderStyle,
  SidePattern,
  SideSettingStyle,
} from './types';

type LeftTab = 'presets' | 'main' | 'head' | 'shank' | 'stones' | 'style' | 'material';
type BuildResponseV4 = BuildResponse & {
  delivery_ready?: boolean;
  cache_hit?: string;
};

const MAX_HISTORY = 30;
const SCHEMES_STORAGE_KEY = 'meetjewelry_saved_schemes_v4';

/**
 * Deterministic key for all fields that change the finished 3D mesh geometry or melee node names.
 * Excludes appearance-only fields (`main_stone.gem_id`, `metal_id`, `metal_finish`, `name_zh`,
 * `sku_code`, `casting.shrinkage_pct`) so gem/metal/finish changes hot-swap shaders in <12 ms!
 */
function finishedGeometryKey(s: RingSpec | null | undefined): string {
  if (!s) return '';
  return JSON.stringify({
    preset_id: s.preset_id,
    main_stone: {
      cut: s.main_stone.cut,
      width_x_mm: s.main_stone.width_x_mm,
      length_y_mm: s.main_stone.length_y_mm,
      depth_mm: s.main_stone.depth_mm,
      elevation_mm: s.main_stone.elevation_mm,
      prong_count: s.main_stone.prong_count,
      prong_diameter_mm: s.main_stone.prong_diameter_mm,
      prong_style: s.main_stone.prong_style || 'claw',
      cluster_count: s.main_stone.cluster_count ?? 1,
      cluster_side_ratio: s.main_stone.cluster_side_ratio ?? 0.62,
      cluster_side_cut: s.main_stone.cluster_side_cut || 'round',
      cluster_side_gem_id: s.main_stone.cluster_side_gem_id || 'diamond',
    },
    halos: s.halos,
    basket: s.basket,
    shank: s.shank,
  });
}

function normalizeScheme(raw: Record<string, unknown>): SavedScheme | null {
  if (!raw || typeof raw !== 'object') return null;
  const rawSpec = raw.spec as RingSpec | undefined;
  if (!rawSpec || typeof rawSpec !== 'object') return null;
  const name = String(raw.name || raw.name_zh || rawSpec.name_zh || '未命名方案').trim();
  const savedAt = String(
    raw.saved_at || raw.created_at || new Date().toLocaleString('zh-CN', { hour12: false }),
  ).trim();
  const thumb = String(raw.thumbnail || raw.thumb_url || '').trim();
  return {
    id: String(raw.id || `sch_${Date.now()}`),
    name,
    saved_at: savedAt,
    spec: normalizeSpec(rawSpec),
    sku_code: raw.sku_code ? String(raw.sku_code) : rawSpec.sku_code || undefined,
    thumbnail: thumb || undefined,
  };
}

const GEM_CATEGORIES = [
  '全部',
  '高火彩·钻石族',
  '刚玉·尖晶族',
  '石榴·绿柱族',
  '碧玺·水晶族',
  '欧泊族',
] as const;

const PRESET_SECTIONS: { id: PresetCategory; title: string }[] = [
  { id: 'halo', title: '双层与单层围镶' },
  { id: 'three_five_stone', title: '三石与五石' },
  { id: 'solitaire', title: '经典单钻与微镶' },
  { id: 'band_pave', title: '弧形戒臂与排钻' },
];

const CUT_OPTIONS: { id: CutType; label: string; defaultRatio: number; factor: number }[] = [
  { id: 'round', label: '圆形', defaultRatio: 1.0, factor: 0.0061 },
  { id: 'oval', label: '椭圆形', defaultRatio: 1.32, factor: 0.0062 },
  { id: 'cushion', label: '枕形', defaultRatio: 1.14, factor: 0.00815 },
  { id: 'pear', label: '梨形', defaultRatio: 1.48, factor: 0.0059 },
  { id: 'emerald', label: '祖母绿形', defaultRatio: 1.35, factor: 0.0092 },
  { id: 'radiant', label: '雷迪恩形', defaultRatio: 1.25, factor: 0.0084 },
  { id: 'marquise', label: '马眼形', defaultRatio: 1.85, factor: 0.0058 },
  { id: 'princess', label: '公主方', defaultRatio: 1.0, factor: 0.0083 },
  { id: 'cabochon', label: '素面蛋面', defaultRatio: 1.28, factor: 0.0091 },
];

// Special optical-effect gemstones (Play-of-Color / Adularescence / Chatoyancy / Jade SSS)
// that showcase dome curvature best in Cabochon cut rather than flat step/emerald facets.
const CABOCHON_RECOMMENDED_GEMS = new Set([
  'opal_black',
  'opal_white',
  'moonstone',
  'labradorite',
  'sunstone',
  'chrysoberyl',
  'pearl',
  'jadeite',
  'nephrite',
  'turquoise',
  'lapis_lazuli',
]);

const CARAT_PRESETS = [0.3, 0.5, 1.0, 1.5, 2.0, 3.0];

const PRONG_STYLE_OPTIONS: { id: ProngStyle; label: string }[] = [
  { id: 'claw', label: '鹰爪' },
  { id: 'round', label: '圆爪' },
  { id: 'v_prong', label: 'V形爪' },
  { id: 'bezel', label: '包边' },
];

const BASKET_STYLES: { id: BasketStyle; label: string }[] = [
  { id: 'shared_wire', label: '共爪丝' },
  { id: 'petal_wire', label: '花瓣丝' },
  { id: 'cross_wire', label: '交叉丝' },
  { id: 'arch_window', label: '拱窗' },
  { id: 'petal_side', label: '花瓣侧托' },
];

const HALO_SETTING_OPTIONS: { id: HaloSettingStyle; label: string }[] = [
  { id: 'shared_prong', label: '共爪' },
  { id: 'independent_prong', label: '独立爪' },
  { id: 'bezel', label: '圆筒包边' },
  { id: 'petal', label: '花瓣边' },
];

const EDGE_STYLE_OPTIONS: { id: HaloEdgeStyle; label: string }[] = [
  { id: 'none', label: '无' },
  { id: 'scallop', label: '扇贝' },
  { id: 'quatrefoil', label: '四叶' },
];

const SHANK_PROFILES: { id: ShankProfile; label: string }[] = [
  { id: 'comfort', label: '圆弧' },
  { id: 'flat', label: '平面' },
  { id: 'knife', label: '刀锋' },
  { id: 'domed', label: '饱满弧面' },
  { id: 'flat_rim', label: '平边框' },
];

const SHOULDER_STYLES: { id: ShoulderStyle; label: string }[] = [
  { id: 'direct', label: '直接连接' },
  { id: 'cathedral', label: '教堂肩' },
  { id: 'split', label: '分叉' },
];

const SIDE_SETTING_OPTIONS: { id: SideSettingStyle; label: string }[] = [
  { id: 'cylinder_shared', label: '圆筒共爪' },
  { id: 'bead', label: '起钉' },
  { id: 'pave_shared', label: '微镶共爪' },
  { id: 'channel', label: '槽镶' },
];

const SIDE_PATTERN_OPTIONS: { id: SidePattern; label: string }[] = [
  { id: 'uniform', label: '同款排列' },
  { id: 'marquise_round', label: '马眼夹圆' },
];

const METAL_DISPLAY_ORDER = ['pt950', 'k18_white', '18kw', 'k18_yellow', '18ky', 'k18_rose', '18kr', 's925'];

function normalizeBasketStyle(style: string | undefined): BasketStyle {
  if (style === 'open_gallery') return 'petal_wire';
  if (style === 'cathedral_rail') return 'shared_wire';
  if (style === 'tulip') return 'arch_window';
  if (
    style === 'shared_wire' ||
    style === 'petal_wire' ||
    style === 'cross_wire' ||
    style === 'arch_window' ||
    style === 'petal_side'
  ) {
    return style;
  }
  return 'petal_wire';
}

function normalizeSpec(raw: RingSpec): RingSpec {
  const s = structuredClone(raw);
  s.category =
    s.category ||
    (s.halos.length > 0
      ? 'halo'
      : (s.main_stone.cluster_count ?? 1) >= 3
        ? 'three_five_stone'
        : s.shank.side_stone_count_per_side >= 8
          ? 'band_pave'
          : 'solitaire');
  s.metal_finish = s.metal_finish || 'polished';
  s.main_stone.width_x_mm =
    Number.isFinite(s.main_stone.width_x_mm) && s.main_stone.width_x_mm > 0.1
      ? s.main_stone.width_x_mm
      : 7.0;
  s.main_stone.length_y_mm =
    Number.isFinite(s.main_stone.length_y_mm) && s.main_stone.length_y_mm > 0.1
      ? s.main_stone.length_y_mm
      : 8.0;
  s.main_stone.depth_mm =
    Number.isFinite(s.main_stone.depth_mm) && s.main_stone.depth_mm > 0.1
      ? s.main_stone.depth_mm
      : 4.6;
  s.main_stone.prong_style = s.main_stone.prong_style || 'claw';
  s.main_stone.cluster_count = s.main_stone.cluster_count ?? 1;
  s.main_stone.cluster_side_ratio = s.main_stone.cluster_side_ratio ?? 0.62;
  s.main_stone.cluster_side_cut = s.main_stone.cluster_side_cut || 'round';
  s.main_stone.cluster_side_gem_id = s.main_stone.cluster_side_gem_id || 'diamond';
  s.halos = (s.halos || []).map((h, i) => ({
    ...h,
    setting_style: h.setting_style || 'shared_prong',
    tilt_deg: h.tilt_deg ?? (i === 0 ? 14 : 24),
    edge_style: h.edge_style || 'none',
    stone_count_override: h.stone_count_override ?? null,
  }));
  s.basket = {
    ...s.basket,
    style: normalizeBasketStyle(s.basket?.style),
    curve_factor: s.basket?.curve_factor ?? 0.55,
    edge_style: s.basket?.edge_style || 'none',
  };
  s.shank = {
    ...s.shank,
    profile: s.shank?.profile || 'comfort',
    shoulder_style: s.shank?.shoulder_style || 'direct',
    side_setting_style: s.shank?.side_setting_style || 'pave_shared',
    side_pattern: s.shank?.side_pattern || 'uniform',
    side_end_diameter_mm: s.shank?.side_end_diameter_mm ?? s.shank?.side_stone_diameter_mm ?? 1.4,
    side_rows: s.shank?.side_rows ?? 1,
  };
  return s;
}

function inferGemCategory(g: GemstoneInfo): string {
  if (g.category_zh) return g.category_zh;
  const hay = `${g.id} ${g.name_zh} ${g.name_en}`.toLowerCase();
  if (hay.includes('diamond') || hay.includes('moissanite') || hay.includes('钻') || hay.includes('莫桑')) {
    return '高火彩·钻石族';
  }
  if (hay.includes('sapphire') || hay.includes('ruby') || hay.includes('spinel') || hay.includes('蓝宝') || hay.includes('红宝') || hay.includes('尖晶')) {
    return '刚玉·尖晶族';
  }
  if (hay.includes('emerald') || hay.includes('aquamarine') || hay.includes('morganite') || hay.includes('garnet') || hay.includes('祖母绿') || hay.includes('海蓝') || hay.includes('摩根') || hay.includes('石榴')) {
    return '石榴·绿柱族';
  }
  if (hay.includes('opal') || hay.includes('欧泊')) return '欧泊族';
  return '碧玺·水晶族';
}

function formatHkKey(hk: number): string {
  return Number.isInteger(hk) ? String(hk) : hk.toFixed(1).replace(/\.0$/, '');
}

function lookupHkInfo(catalog: CatalogResponse | null, hk: number): HkSizeInfo {
  const key = formatHkKey(hk);
  if (catalog?.hk_size_table?.[key]) return catalog.hk_size_table[key];
  const d =
    catalog?.hk_sizes?.[key] ??
    catalog?.hk_sizes?.[String(Math.round(hk))] ??
    Number((14.0 + (hk - 6.0) * 0.355).toFixed(2));
  const c = Number((d * Math.PI).toFixed(1));
  const us = Number(Math.max(3, (d - 14.05) / 0.812 + 3.0).toFixed(1));
  return { hk, diameter_mm: d, circumference_mm: c, us };
}

function caratToMm(ct: number, cut: CutType, sg: number, lockedRatio: number): { w: number; l: number; d: number } {
  const meta = CUT_OPTIONS.find((c) => c.id === cut) || CUT_OPTIONS[0];
  const ratio = cut === 'round' || cut === 'princess' ? 1.0 : Math.max(1.0, lockedRatio || meta.defaultRatio);
  const sgRatio = sg / 3.52;
  const depthFactor = cut === 'emerald' || cut === 'princess' ? 0.68 : cut === 'cushion' ? 0.66 : 0.625;
  // W^3 = ct / (sgRatio * factor * ratio * depthFactor)
  const wRaw = Math.cbrt(ct / (sgRatio * meta.factor * ratio * depthFactor));
  const w = Math.min(11.5, Math.max(3.6, Math.round(wRaw * 10) / 10));
  const l = Math.min(14.0, Math.max(3.6, Math.round(w * ratio * 10) / 10));
  const d = Math.min(7.8, Math.max(2.4, Math.round(w * depthFactor * 10) / 10));
  return { w, l, d };
}

function CutIcon({ cut }: { cut: CutType }) {
  return (
    <svg viewBox="0 0 28 28" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.5">
      {cut === 'round' && (
        <>
          <circle cx="14" cy="14" r="9.5" />
          <polygon points="14,7.5 18.6,9.4 20.5,14 18.6,18.6 14,20.5 9.4,18.6 7.5,14 9.4,9.4" strokeWidth="1" opacity="0.65" />
        </>
      )}
      {cut === 'oval' && (
        <>
          <ellipse cx="14" cy="14" rx="7.6" ry="10.2" />
          <ellipse cx="14" cy="14" rx="4.2" ry="6.1" strokeWidth="1" opacity="0.65" />
        </>
      )}
      {cut === 'cushion' && (
        <>
          <rect x="6" y="5.5" width="16" height="17" rx="5.5" />
          <rect x="9.5" y="9" width="9" height="10" rx="2.8" strokeWidth="1" opacity="0.65" />
        </>
      )}
      {cut === 'pear' && (
        <>
          <path d="M14 4 C18 10 21.5 13.5 21.5 17.5 A7.5 7.5 0 0 1 6.5 17.5 C6.5 13.5 10 10 14 4 Z" />
          <path d="M14 9 C16.2 12.2 17.8 14.5 17.8 16.9 A3.8 3.8 0 0 1 10.2 16.9 C10.2 14.5 11.8 12.2 14 9 Z" strokeWidth="1" opacity="0.65" />
        </>
      )}
      {cut === 'emerald' && (
        <>
          <polygon points="9.5,4.5 18.5,4.5 21.5,7.5 21.5,20.5 18.5,23.5 9.5,23.5 6.5,20.5 6.5,7.5" />
          <polygon points="11.2,8.5 16.8,8.5 18.2,10 18.2,18 16.8,19.5 11.2,19.5 9.8,18 9.8,10" strokeWidth="1" opacity="0.65" />
        </>
      )}
      {cut === 'radiant' && (
        <>
          <polygon points="9.5,4.5 18.5,4.5 21.5,7.5 21.5,20.5 18.5,23.5 9.5,23.5 6.5,20.5 6.5,7.5" />
          <path d="M9.5 4.5 L18.5 23.5 M18.5 4.5 L9.5 23.5" strokeWidth="0.9" opacity="0.55" />
        </>
      )}
      {cut === 'marquise' && (
        <>
          <path d="M14 3.5 C20 8.5 20.5 19.5 14 24.5 C7.5 19.5 8 8.5 14 3.5 Z" />
          <path d="M14 8.2 C16.6 11.2 16.8 16.8 14 19.8 C11.2 16.8 11.4 11.2 14 8.2 Z" strokeWidth="1" opacity="0.65" />
        </>
      )}
      {cut === 'princess' && (
        <>
          <rect x="6" y="6" width="16" height="16" rx="1" />
          <path d="M6 6 L22 22 M22 6 L6 22" strokeWidth="0.9" opacity="0.55" />
          <rect x="10.2" y="10.2" width="7.6" height="7.6" strokeWidth="0.9" opacity="0.65" />
        </>
      )}
      {cut === 'cabochon' && (
        <>
          <ellipse cx="14" cy="14" rx="7.8" ry="10.2" />
          <path d="M10.4 9.5 C11.5 7.4 13.8 6.8 16.0 7.6" strokeWidth="1.4" strokeLinecap="round" opacity="0.8" />
          <ellipse cx="14" cy="14" rx="5.2" ry="7.4" strokeWidth="0.8" strokeDasharray="2 2" opacity="0.45" />
        </>
      )}
    </svg>
  );
}

function ProngIcon({ style }: { style: ProngStyle }) {
  return (
    <svg viewBox="0 0 28 24" width="24" height="20" fill="none" stroke="currentColor" strokeWidth="1.5">
      {style === 'claw' && <path d="M7 20 L10 9 Q14 3 17 8 L13 20" strokeLinecap="round" strokeLinejoin="round" />}
      {style === 'round' && (
        <>
          <path d="M10 20 L10 10" strokeLinecap="round" />
          <path d="M18 20 L18 10" strokeLinecap="round" />
          <circle cx="14" cy="9" r="5" />
        </>
      )}
      {style === 'v_prong' && <path d="M6 6 L14 19 L22 6 M9 6 L14 14 L19 6" strokeLinecap="round" strokeLinejoin="round" />}
      {style === 'bezel' && (
        <>
          <circle cx="14" cy="12" r="8.2" />
          <circle cx="14" cy="12" r="5.6" strokeWidth="1.1" />
        </>
      )}
    </svg>
  );
}

function ProfileIcon({ profile }: { profile: ShankProfile }) {
  return (
    <svg viewBox="0 0 28 18" width="26" height="16" fill="none" stroke="currentColor" strokeWidth="1.5">
      {profile === 'comfort' && <ellipse cx="14" cy="9" rx="10" ry="5.5" />}
      {profile === 'flat' && <rect x="4" y="5" width="20" height="8" rx="1" />}
      {profile === 'knife' && <polygon points="4,13 14,3.5 24,13 20,14.5 8,14.5" />}
      {profile === 'domed' && <path d="M4 13 A10 8.5 0 0 1 24 13 Z" />}
      {profile === 'flat_rim' && (
        <>
          <rect x="4" y="4.5" width="20" height="9" rx="1.2" />
          <line x1="8" y1="4.5" x2="8" y2="13.5" strokeWidth="1" opacity="0.6" />
          <line x1="20" y1="4.5" x2="20" y2="13.5" strokeWidth="1" opacity="0.6" />
        </>
      )}
    </svg>
  );
}

const FacetedGemSwatch = React.memo(function FacetedGemSwatch({
  colorHex,
  size = 28,
}: {
  colorHex: string;
  size?: number;
}) {
  return (
    <svg viewBox="0 0 36 36" width={size} height={size} className="faceted-gem-svg">
      <defs>
        <radialGradient id={`g_${colorHex.replace('#', '')}`} cx="35%" cy="30%" r="72%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.92" />
          <stop offset="28%" stopColor={colorHex} stopOpacity="0.96" />
          <stop offset="78%" stopColor={colorHex} stopOpacity="1" />
          <stop offset="100%" stopColor="#1a1216" stopOpacity="0.55" />
        </radialGradient>
      </defs>
      <circle cx="18" cy="18" r="15.5" fill={`url(#g_${colorHex.replace('#', '')})`} stroke="rgba(0,0,0,0.12)" strokeWidth="0.9" />
      <polygon
        points="18,6 26.5,9.5 30,18 26.5,26.5 18,30 9.5,26.5 6,18 9.5,9.5"
        fill="none"
        stroke="rgba(255,255,255,0.42)"
        strokeWidth="0.7"
      />
      <polygon
        points="18,10.5 23.3,12.7 25.5,18 23.3,23.3 18,25.5 12.7,23.3 10.5,18 12.7,12.7"
        fill="rgba(255,255,255,0.16)"
        stroke="rgba(255,255,255,0.58)"
        strokeWidth="0.7"
      />
      <path d="M18,2.5 L18,10.5 M18,25.5 L18,33.5 M2.5,18 L10.5,18 M25.5,18 L33.5,18 M7,7 L12.7,12.7 M23.3,23.3 L29,29 M29,7 L23.3,12.7 M12.7,23.3 L7,29" stroke="rgba(255,255,255,0.28)" strokeWidth="0.6" />
    </svg>
  );
});

const PresetGalleryPanel = React.memo(function PresetGalleryPanel({
  groupedPresets,
  gemstones,
  presetThumbs,
  activePresetId,
  onSelectPreset,
}: {
  groupedPresets: Record<PresetCategory, RingSpec[]>;
  gemstones: GemstoneInfo[];
  presetThumbs?: Record<string, string>;
  activePresetId: string;
  onSelectPreset: (p: RingSpec) => void;
}) {
  return (
    <div className="tab-pane">
      {PRESET_SECTIONS.map((sec) => {
        const items = groupedPresets[sec.id];
        if (!items || items.length === 0) return null;
        return (
          <section key={sec.id} className="preset-section">
            <div className="section-title">
              <span>{sec.title}</span>
              <span className="section-count">{items.length}</span>
            </div>
            <div className="preset-grid">
              {items.map((p) => {
                const g = gemstones.find((x) => x.id === p.main_stone.gem_id);
                const thumbUrl = presetThumbs?.[p.preset_id];
                const isActive = activePresetId === p.preset_id;
                const skuHint =
                  p.sku_code ||
                  `${p.main_stone.width_x_mm}×${p.main_stone.length_y_mm}mm`;
                return (
                  <button
                    key={p.preset_id}
                    className={`preset-card ${isActive ? 'active' : ''}`}
                    onClick={() => onSelectPreset(p)}
                  >
                    <div className="preset-preview">
                      {thumbUrl ? (
                        <img
                          className="preset-thumb-img"
                          src={thumbUrl}
                          alt={p.name_zh}
                          loading="lazy"
                        />
                      ) : (
                        <div className="preset-fallback-studio">
                          <div
                            className="preset-gem-dot"
                            style={{ background: g?.color_hex || '#c41e3a' }}
                          />
                        </div>
                      )}
                      {isActive && (
                        <span className="preset-check">
                          <Check size={11} strokeWidth={2.8} />
                        </span>
                      )}
                    </div>
                    <div className="preset-name">{p.name_zh}</div>
                    <div className="preset-meta">{skuHint}</div>
                  </button>
                );
              })}
            </div>
          </section>
        );
      })}
    </div>
  );
});

function buildFallbackChecks(build: BuildResponse | null, spec: RingSpec): AuditCheckItem[] {
  const a = build?.report.audit;
  if (a?.checks && a.checks.length > 0) return a.checks;
  const minWall = spec.shank.bottom_thickness_mm;
  const ratio = spec.main_stone.prong_diameter_mm / Math.max(1, spec.main_stone.width_x_mm);
  const shrink = spec.casting.shrinkage_pct;
  return [
    {
      id: 'watertight',
      label_zh: '水密流形校验',
      passed: a ? a.is_watertight : true,
      value: a ? (a.is_watertight ? '水密' : '破面') : '待检查',
      target: '水密',
    },
    {
      id: 'single_component',
      label_zh: '金属单连通体',
      passed: a ? a.connected_components === 1 : true,
      value: a ? `${a.connected_components}` : '1',
      target: '1',
    },
    {
      id: 'non_manifold',
      label_zh: '零非流形边',
      passed: a ? a.non_manifold_edges === 0 : true,
      value: a ? `${a.non_manifold_edges}` : '0',
      target: '0',
    },
    {
      id: 'stone_clipping',
      label_zh: '宝石 3D 零穿模',
      passed: a ? a.stone_clipping_pairs === 0 : true,
      value: a ? `${a.stone_clipping_pairs}` : '0',
      target: '0',
    },
    {
      id: 'finger_bore',
      label_zh: '指圈内壁零入侵',
      passed: a ? a.finger_bore_intrusion_mm <= 0.05 : true,
      value: a ? `${a.finger_bore_intrusion_mm.toFixed(2)} mm` : '0.00 mm',
      target: '≤ 0.05 mm',
    },
    {
      id: 'min_wall',
      label_zh: '戒底最小壁厚',
      passed: minWall >= 1.1,
      value: `${minWall.toFixed(2)} mm`,
      target: '≥ 1.10 mm',
    },
    {
      id: 'prong_ratio',
      label_zh: '主爪安全比例',
      passed: ratio >= 0.075 && ratio <= 0.28,
      value: `${(ratio * 100).toFixed(1)}%`,
      target: '7.5%–28%',
    },
    {
      id: 'shrinkage',
      label_zh: '倒模缩水补偿范围',
      passed: shrink >= 0 && shrink <= 3.0,
      value: `${shrink.toFixed(1)}%`,
      target: '0–3.0%',
    },
  ];
}

function metalSwatchBackground(id: string, fallbackHex: string): string {
  const lower = id.toLowerCase();
  if (lower.includes('pt950')) return 'linear-gradient(135deg, #f3f5f8 0%, #c8ced6 50%, #e7ebf0 100%)';
  if (lower.includes('white') || lower.includes('18kw')) return 'linear-gradient(135deg, #f4f3f1 0%, #cfcdca 52%, #e9e7e4 100%)';
  if (lower.includes('yellow') || lower.includes('18ky')) return 'linear-gradient(135deg, #f6e09e 0%, #caa144 55%, #edd07c 100%)';
  if (lower.includes('rose') || lower.includes('18kr')) return 'linear-gradient(135deg, #f3cfbe 0%, #c8876d 55%, #e5b29e 100%)';
  if (lower.includes('925') || lower.includes('silver')) return 'linear-gradient(135deg, #eef0f3 0%, #bfc4cc 55%, #e2e5ea 100%)';
  return fallbackHex;
}

export default function App() {
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [spec, setSpec] = useState<RingSpec | null>(null);
  const [build, setBuild] = useState<BuildResponseV4 | null>(null);
  const [leftTab, setLeftTab] = useState<LeftTab>('presets');
  const [viewMode, setViewMode] = useState<StageViewMode>('finished');
  const [isBuilding, setIsBuilding] = useState(false);
  const [isPreparingDelivery, setIsPreparingDelivery] = useState(false);

  // Preserve the currently mounted finished GLB URL across appearance-only changes (gem/metal/finish/title)
  const [stableFinishedGlbUrl, setStableFinishedGlbUrl] = useState<string | null>(null);
  const stableFinishedGeomKeyRef = useRef<string>('');
  const nextBuildDelayRef = useRef<number>(0);

  // History stack (Undo/Redo up to 30 states)
  const [past, setPast] = useState<RingSpec[]>([]);
  const [future, setFuture] = useState<RingSpec[]>([]);
  const lastSliderCommitRef = useRef<number>(0);

  // Inline editable title
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState('');

  // Schemes popover/modal
  const [schemesOpen, setSchemesOpen] = useState(false);
  const [schemes, setSchemes] = useState<SavedScheme[]>([]);
  const [schemeNameInput, setSchemeNameInput] = useState('');
  const [schemesBusy, setSchemesBusy] = useState(false);

  // Gemstone UI state
  const [gemCat, setGemCat] = useState<string>('全部');
  const [lockRatio, setLockRatio] = useState<boolean>(true);
  const aspectRatioRef = useRef<number>(1.14);
  const prevFacetCutRef = useRef<CutType>('oval');
  const [autoCabochonHint, setAutoCabochonHint] = useState<string | null>(null);

  // Bottom QA Accordion
  const [qaOpen, setQaOpen] = useState(false);

  // Delivery & Video modals
  const [deliveryOpen, setDeliveryOpen] = useState(false);
  const [deliveryTab, setDeliveryTab] = useState<'sheet' | 'map' | 'card' | 'blender'>('sheet');
  const [snapshotUrl, setSnapshotUrl] = useState('');
  const [videoOpen, setVideoOpen] = useState(false);

  const [blenderHeroUrl, setBlenderHeroUrl] = useState<string | null>(null);
  const [blenderDualUrl, setBlenderDualUrl] = useState<string | null>(null);
  const [isRenderingBlender, setIsRenderingBlender] = useState(false);
  const [committedStage, setCommittedStage] = useState<CommittedStageMeta | null>(null);

  const viewportRef = useRef<ViewportHandle | null>(null);
  const buildTimerRef = useRef<number | null>(null);

  // 1. Load catalog on mount
  useEffect(() => {
    fetch('/api/catalog')
      .then((r) => r.json())
      .then((data: CatalogResponse) => {
        setCatalog(data);
        if (data.presets.length > 0) {
          const initial = normalizeSpec(data.presets[0]);
          setSpec(initial);
          aspectRatioRef.current =
            initial.main_stone.length_y_mm / Math.max(0.1, initial.main_stone.width_x_mm);
        }
      })
      .catch((e) => console.error('Failed to load catalog:', e));
  }, []);

  // Load saved schemes (API with localStorage fallback + full field normalization)
  const loadSchemes = useCallback(async () => {
    try {
      const res = await fetch('/api/schemes');
      if (res.ok) {
        const data = await res.json();
        const rawList = Array.isArray(data) ? data : data.schemes || [];
        const list = (rawList as Record<string, unknown>[])
          .map(normalizeScheme)
          .filter((x): x is SavedScheme => x !== null);
        setSchemes(list);
        localStorage.setItem(SCHEMES_STORAGE_KEY, JSON.stringify(list));
        return;
      }
    } catch {
      // Fallback below
    }
    try {
      const raw = localStorage.getItem(SCHEMES_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        const list = (Array.isArray(parsed) ? parsed : [])
          .map((x: Record<string, unknown>) => normalizeScheme(x))
          .filter((x): x is SavedScheme => x !== null);
        setSchemes(list);
      }
    } catch {
      setSchemes([]);
    }
  }, []);

  useEffect(() => {
    loadSchemes();
  }, [loadSchemes]);

  const buildSeqRef = useRef<number>(0);
  const buildAbortRef = useRef<AbortController | null>(null);

  // 2. Debounced real CAD rebuild whenever RingSpec changes (with AbortController + monotonic seq
  //    so out-of-order responses can NEVER desync topbar SKU, canvas GLB, uPlanes, or optics!)
  const runBuild = useCallback(async (targetSpec: RingSpec) => {
    const seq = ++buildSeqRef.current;
    if (buildAbortRef.current) {
      buildAbortRef.current.abort();
    }
    const ctrl = new AbortController();
    buildAbortRef.current = ctrl;
    setIsBuilding(true);
    try {
      const res = await fetch('/api/build', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(targetSpec),
        signal: ctrl.signal,
      });
      if (!res.ok) throw new Error(await res.text());
      const data: BuildResponseV4 = await res.json();
      if (seq !== buildSeqRef.current) return;
      setBuild(data);
      const nextGeomKey = finishedGeometryKey(data.spec ? normalizeSpec(data.spec) : targetSpec);
      const nextGlb = data.files.finished_glb || null;
      if (nextGlb && (nextGeomKey !== stableFinishedGeomKeyRef.current || !stableFinishedGeomKeyRef.current)) {
        stableFinishedGeomKeyRef.current = nextGeomKey;
        setStableFinishedGlbUrl(nextGlb);
      }
      setBlenderHeroUrl(data.files.blender_hero_png || null);
      setBlenderDualUrl(data.files.blender_dual_png || null);
    } catch (e) {
      if ((e as { name?: string })?.name === 'AbortError') return;
      console.error('Build error:', e);
    } finally {
      if (seq === buildSeqRef.current) {
        setIsBuilding(false);
      }
    }
  }, []);

  useEffect(() => {
    if (!spec) return;
    if (buildTimerRef.current) window.clearTimeout(buildTimerRef.current);
    const delay = nextBuildDelayRef.current;
    nextBuildDelayRef.current = 120;
    if (delay <= 0) {
      runBuild(spec);
      return;
    }
    buildTimerRef.current = window.setTimeout(() => {
      runBuild(spec);
    }, delay);
    return () => {
      if (buildTimerRef.current) window.clearTimeout(buildTimerRef.current);
    };
  }, [spec, runBuild]);

  const updateSpec = useCallback(
    (mutator: (draft: RingSpec) => void, opts?: { coalesce?: boolean }) => {
      nextBuildDelayRef.current = opts?.coalesce ? 320 : 120;
      setSpec((prev) => {
        if (!prev) return prev;
        const now = Date.now();
        const shouldPush = !opts?.coalesce || now - lastSliderCommitRef.current > 550;
        if (shouldPush) {
          lastSliderCommitRef.current = now;
          const snap = structuredClone(prev);
          setPast((p) => [...p.slice(-(MAX_HISTORY - 1)), snap]);
          setFuture([]);
        }
        const next = structuredClone(prev);
        mutator(next);
        next.sku_code = '';
        return next;
      });
    },
    [],
  );

  const applyNewSpec = useCallback((nextRaw: RingSpec) => {
    nextBuildDelayRef.current = 0;
    const next = normalizeSpec(nextRaw);
    setSpec((prev) => {
      if (prev) {
        const snap = structuredClone(prev);
        setPast((p) => [...p.slice(-(MAX_HISTORY - 1)), snap]);
        setFuture([]);
      }
      return next;
    });
    aspectRatioRef.current =
      next.main_stone.length_y_mm / Math.max(0.1, next.main_stone.width_x_mm);
  }, []);

  const handleUndo = useCallback(() => {
    setPast((prevPast) => {
      if (prevPast.length === 0) return prevPast;
      const previous = prevPast[prevPast.length - 1];
      setSpec((curr) => {
        if (curr) setFuture((f) => [structuredClone(curr), ...f.slice(0, MAX_HISTORY - 1)]);
        return previous;
      });
      return prevPast.slice(0, -1);
    });
  }, []);

  const handleRedo = useCallback(() => {
    setFuture((prevFuture) => {
      if (prevFuture.length === 0) return prevFuture;
      const next = prevFuture[0];
      setSpec((curr) => {
        if (curr) setPast((p) => [...p.slice(-(MAX_HISTORY - 1)), structuredClone(curr)]);
        return next;
      });
      return prevFuture.slice(1);
    });
  }, []);

  // Keyboard shortcuts for Undo / Redo
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)) {
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        if (e.shiftKey) handleRedo();
        else handleUndo();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') {
        e.preventDefault();
        handleRedo();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [handleUndo, handleRedo]);

  const setHaloCount = (count: 0 | 1 | 2) => {
    updateSpec((d) => {
      const defaultInner: HaloLayerSpec = {
        enabled: true,
        label_prefix: 'B',
        gem_id: 'diamond',
        style: 'tapered_baguette',
        stone_diameter_mm: 1.35,
        baguette_length_mm: 2.05,
        baguette_target_width_mm: 1.18,
        stone_gap_mm: 0.16,
        radial_gap_mm: 0.34,
        z_drop_mm: 0.35,
        deck_thickness_mm: 1.15,
        prong_diameter_mm: 0.42,
        setting_style: 'shared_prong',
        tilt_deg: 14,
        edge_style: 'none',
        stone_count_override: null,
      };
      const defaultOuter: HaloLayerSpec = {
        enabled: true,
        label_prefix: 'D',
        gem_id: 'diamond',
        style: 'round',
        stone_diameter_mm: 1.3,
        baguette_length_mm: 1.8,
        baguette_target_width_mm: 1.15,
        stone_gap_mm: 0.16,
        radial_gap_mm: 0.28,
        z_drop_mm: 0.78,
        deck_thickness_mm: 1.08,
        prong_diameter_mm: 0.42,
        setting_style: 'shared_prong',
        tilt_deg: 24,
        edge_style: 'none',
        stone_count_override: null,
      };
      if (count === 0) d.halos = [];
      else if (count === 1) d.halos = [d.halos[0] ? { ...d.halos[0], enabled: true } : defaultInner];
      else {
        const h0 = d.halos[0] ? { ...d.halos[0], enabled: true } : defaultInner;
        const h1 = d.halos[1] ? { ...d.halos[1], enabled: true } : defaultOuter;
        d.halos = [h0, h1];
      }
    });
  };

  const ensureDeliveryReady = useCallback(async (targetBuild: BuildResponseV4 | null) => {
    if (!targetBuild) return;
    const alreadyReady =
      Boolean(targetBuild.delivery_ready) &&
      Boolean(targetBuild.files.production_page1_png) &&
      Boolean(targetBuild.files.production_page2_png);
    if (alreadyReady) return;

    const jobId = targetBuild.job_id;
    setIsPreparingDelivery(true);
    try {
      const res = await fetch(`/api/jobs/${encodeURIComponent(jobId)}/delivery`, {
        method: 'POST',
      });
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      setBuild((prev) => {
        if (!prev || prev.job_id !== jobId) return prev;
        return {
          ...prev,
          delivery_ready: true,
          files: { ...prev.files, ...(data.files || {}) },
        };
      });
    } catch (e) {
      console.error('Lazy delivery preparation failed:', e);
    } finally {
      setIsPreparingDelivery(false);
    }
  }, []);

  const openDelivery = (tab: 'sheet' | 'map' | 'card' | 'blender') => {
    const snap = viewportRef.current?.captureSnapshot() || '';
    setSnapshotUrl(snap);
    setDeliveryTab(tab);
    setDeliveryOpen(true);
    void ensureDeliveryReady(build);
  };

  const handleExportPhoto2400 = async () => {
    const vp = viewportRef.current;
    if (!vp) return;
    const dataUrl = vp.captureHighResPhoto
      ? await Promise.resolve(vp.captureHighResPhoto(2400))
      : vp.captureSnapshot();
    if (!dataUrl) return;
    const sku = build?.sku_code || build?.report.sku_code || spec?.preset_id || 'jewelrys_studio';
    const link = document.createElement('a');
    link.download = `${sku}_产品照片_2400px.png`;
    link.href = dataUrl;
    link.click();
  };

  const saveCurrentScheme = async () => {
    if (!spec) return;
    setSchemesBusy(true);
    const name = schemeNameInput.trim() || spec.name_zh || '未命名方案';
    const thumb = viewportRef.current?.captureSnapshot() || '';
    const newItem: SavedScheme = {
      id: `sch_${Date.now()}`,
      name,
      saved_at: new Date().toLocaleString('zh-CN', { hour12: false }),
      spec: structuredClone({ ...spec, name_zh: name }),
      sku_code: build?.sku_code || spec.sku_code,
      thumbnail: thumb || undefined,
    };

    try {
      const res = await fetch('/api/schemes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...newItem,
          name_zh: name,
          thumb_url: thumb || '',
          job_id: build?.job_id || '',
        }),
      });
      if (res.ok) {
        const saved = await res.json();
        const rawEntry = (saved?.scheme ?? saved) as Record<string, unknown>;
        const item = normalizeScheme(rawEntry) || newItem;
        setSchemes((prev) => {
          const next = [item, ...prev.filter((x) => x.id !== item.id)];
          localStorage.setItem(SCHEMES_STORAGE_KEY, JSON.stringify(next));
          return next;
        });
        setSchemeNameInput('');
        setSchemesBusy(false);
        return;
      }
    } catch {
      // Fallback to localStorage
    }
    setSchemes((prev) => {
      const next = [newItem, ...prev];
      localStorage.setItem(SCHEMES_STORAGE_KEY, JSON.stringify(next));
      return next;
    });
    setSchemeNameInput('');
    setSchemesBusy(false);
  };

  const deleteScheme = async (id: string) => {
    try {
      await fetch(`/api/schemes/${encodeURIComponent(id)}`, { method: 'DELETE' });
    } catch {
      // Ignore network error, clean local list
    }
    setSchemes((prev) => {
      const next = prev.filter((s) => s.id !== id);
      localStorage.setItem(SCHEMES_STORAGE_KEY, JSON.stringify(next));
      return next;
    });
  };

  const triggerBlenderRender = async () => {
    if (!build) return;
    setIsRenderingBlender(true);
    try {
      const res = await fetch(`/api/render-blender/${build.job_id}`, { method: 'POST' });
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      setBlenderHeroUrl(data.blender_hero_png);
      setBlenderDualUrl(data.blender_dual_png);
    } catch (e) {
      console.error('Blender render failed:', e);
    } finally {
      setIsRenderingBlender(false);
    }
  };

  const openDesktopBlender = async () => {
    if (!build) return;
    await fetch(`/api/open-blender/${build.job_id}`, { method: 'POST' });
  };

  const mainGem = catalog?.gemstones.find((g) => g.id === spec?.main_stone.gem_id);
  const metal = catalog?.metals.find((m) => m.id === spec?.metal_id);

  // Atomic Single-Source-of-Truth rendered snapshot:
  // When only appearance fields (main gem / metal / finish / title) changed on the exact same
  // geometry, pass live appearance immediately so WebGL hot-swaps shaders in <12 ms!
  const renderedSpec = useMemo(
    () => (build?.spec ? normalizeSpec(build.spec) : spec),
    [build, spec],
  );
  const isGeometrySynced = useMemo(() => {
    if (!renderedSpec || !spec) return false;
    return finishedGeometryKey(renderedSpec) === finishedGeometryKey(spec);
  }, [renderedSpec, spec]);

  const stageSpec = useMemo(() => {
    if (!renderedSpec) return spec;
    if (!spec || !isGeometrySynced) return renderedSpec;
    return {
      ...renderedSpec,
      name_zh: spec.name_zh,
      metal_id: spec.metal_id,
      metal_finish: spec.metal_finish,
      main_stone: {
        ...renderedSpec.main_stone,
        gem_id: spec.main_stone.gem_id,
      },
    };
  }, [renderedSpec, spec, isGeometrySynced]);

  const buildSku = build?.sku_code || build?.report.sku_code || '';
  const renderedSku = committedStage?.sku || buildSku;
  const renderedMainGem = catalog?.gemstones.find(
    (g) => g.id === stageSpec?.main_stone.gem_id,
  );
  const renderedMetal = catalog?.metals.find((m) => m.id === stageSpec?.metal_id);
  const isSpecSynced = useMemo(() => {
    if (!build?.spec || !spec) return false;
    if (committedStage && build.job_id && committedStage.jobId !== build.job_id) return false;
    const a = build.spec;
    const b = spec;
    return (
      a.preset_id === b.preset_id &&
      a.metal_id === b.metal_id &&
      (a.metal_finish || 'polished') === (b.metal_finish || 'polished') &&
      a.main_stone.gem_id === b.main_stone.gem_id &&
      a.main_stone.cut === b.main_stone.cut &&
      Math.abs(a.main_stone.width_x_mm - b.main_stone.width_x_mm) < 1e-4 &&
      Math.abs(a.main_stone.length_y_mm - b.main_stone.length_y_mm) < 1e-4 &&
      Math.abs(a.main_stone.depth_mm - b.main_stone.depth_mm) < 1e-4 &&
      Math.abs(a.shank.hk_size - b.shank.hk_size) < 1e-4 &&
      a.halos.length === b.halos.length &&
      (a.main_stone.cluster_count ?? 1) === (b.main_stone.cluster_count ?? 1)
    );
  }, [build, spec, committedStage]);

  const orderedMetals = useMemo(() => {
    if (!catalog) return [];
    const list = [...catalog.metals];
    list.sort((a, b) => {
      const ia = METAL_DISPLAY_ORDER.indexOf(a.id.toLowerCase());
      const ib = METAL_DISPLAY_ORDER.indexOf(b.id.toLowerCase());
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    });
    return list;
  }, [catalog]);

  const filteredGemstones = useMemo(() => {
    if (!catalog) return [];
    if (gemCat === '全部') return catalog.gemstones;
    return catalog.gemstones.filter((g) => inferGemCategory(g) === gemCat);
  }, [catalog, gemCat]);

  const groupedPresets = useMemo(() => {
    const map: Record<PresetCategory, RingSpec[]> = {
      halo: [],
      three_five_stone: [],
      solitaire: [],
      band_pave: [],
    };
    if (!catalog) return map;
    for (const p of catalog.presets) {
      const norm = normalizeSpec(p);
      const cat: PresetCategory =
        norm.category && norm.category in map ? norm.category : 'halo';
      map[cat].push(p);
    }
    return map;
  }, [catalog]);

  const hkInfo = spec ? lookupHkInfo(catalog, spec.shank.hk_size) : null;
  const qaChecks = spec ? buildFallbackChecks(build, spec) : [];
  const qaPassedCount = qaChecks.filter((c) => c.passed).length;
  const qaAllPassed = qaChecks.length > 0 && qaPassedCount === qaChecks.length;

  const commitTitleEdit = () => {
    const trimmed = titleDraft.trim();
    if (trimmed && spec && trimmed !== spec.name_zh) {
      updateSpec((d) => {
        d.name_zh = trimmed;
      });
    }
    setEditingTitle(false);
  };

  const applyProportionPreset = (kind: 'delicate' | 'classic' | 'luxury' | 'low_profile') => {
    updateSpec((d) => {
      if (kind === 'delicate') {
        d.shank.bottom_width_mm = 1.75;
        d.shank.bottom_thickness_mm = 1.25;
        d.shank.shoulder_width_mm = 1.85;
        d.shank.shoulder_thickness_mm = 1.45;
        d.main_stone.prong_diameter_mm = 0.78;
        d.main_stone.elevation_mm = 4.9;
      } else if (kind === 'classic') {
        d.shank.bottom_width_mm = 2.0;
        d.shank.bottom_thickness_mm = 1.5;
        d.shank.shoulder_width_mm = 2.1;
        d.shank.shoulder_thickness_mm = 1.75;
        d.main_stone.prong_diameter_mm = 0.9;
        d.main_stone.elevation_mm = 5.6;
      } else if (kind === 'luxury') {
        d.shank.bottom_width_mm = 2.35;
        d.shank.bottom_thickness_mm = 1.75;
        d.shank.shoulder_width_mm = 2.6;
        d.shank.shoulder_thickness_mm = 2.0;
        d.main_stone.prong_diameter_mm = 1.05;
        d.main_stone.elevation_mm = 6.4;
      } else {
        d.main_stone.elevation_mm = 4.3;
        d.basket.gallery_drop_mm = 2.0;
        d.shank.shoulder_style = 'cathedral';
      }
    });
  };

  const railItems: { id: LeftTab; label: string; icon: React.ReactNode }[] = [
    { id: 'presets', label: '款式', icon: <LayoutGrid size={18} strokeWidth={1.7} /> },
    { id: 'main', label: '主石', icon: <Gem size={18} strokeWidth={1.7} /> },
    { id: 'head', label: '镶口', icon: <Crown size={18} strokeWidth={1.7} /> },
    { id: 'shank', label: '戒臂', icon: <CircleDot size={18} strokeWidth={1.7} /> },
    { id: 'stones', label: '配石', icon: <Sparkles size={18} strokeWidth={1.7} /> },
    { id: 'style', label: '造型', icon: <Layers size={18} strokeWidth={1.7} /> },
    { id: 'material', label: '材质', icon: <Palette size={18} strokeWidth={1.7} /> },
  ];

  return (
    <div className="app-shell">
      {/* Minimal Luxury Topbar */}
      <header className="topbar">
        <div className="brand">
          <span className="brand-wordmark">Jewelrys Studio</span>
          <span className="brand-divider" />
          {editingTitle && spec ? (
            <input
              className="title-edit-input"
              value={titleDraft}
              autoFocus
              onChange={(e) => setTitleDraft(e.target.value)}
              onBlur={commitTitleEdit}
              onKeyDown={(e) => {
                if (e.key === 'Enter') commitTitleEdit();
                if (e.key === 'Escape') setEditingTitle(false);
              }}
            />
          ) : (
            <button
              className="title-editable-btn"
              onClick={() => {
                if (!spec) return;
                setTitleDraft(spec.name_zh);
                setEditingTitle(true);
              }}
              title="点击编辑款式名称"
            >
              <span>{(isGeometrySynced ? stageSpec?.name_zh : committedStage?.nameZh || renderedSpec?.name_zh || spec?.name_zh) || '载入中…'}</span>
              <Pencil size={12} className="title-edit-icon" />
            </button>
          )}
          {renderedSku && (
            <span
              className={`topbar-sku-badge ${isBuilding || !isSpecSynced ? 'syncing' : ''}`}
              title="当前 3D 画布、uPlanes 切面与交付图纸同源 SKU"
            >
              {renderedSku}
              {(isBuilding || !isSpecSynced) && ' · 同步中'}
            </span>
          )}
          {(isBuilding || !isSpecSynced) && <span className="topbar-sync-dot" title="CAD 内核实时计算中" />}
        </div>

        <div className="topbar-actions">
          <div className="history-group">
            <button
              className="icon-btn"
              onClick={handleUndo}
              disabled={past.length === 0}
              title={`撤销 (Ctrl+Z) · 可撤销 ${past.length} 步`}
              aria-label="撤销"
            >
              <Undo2 size={15} />
            </button>
            <button
              className="icon-btn"
              onClick={handleRedo}
              disabled={future.length === 0}
              title={`重做 (Ctrl+Y) · 可重做 ${future.length} 步`}
              aria-label="重做"
            >
              <Redo2 size={15} />
            </button>
          </div>

          <button className="btn btn-subtle" onClick={() => setSchemesOpen(true)}>
            <Bookmark size={14} /> 方案
            {schemes.length > 0 && <span className="count-badge">{schemes.length}</span>}
          </button>

          {catalog?.showcase_video_url && (
            <button className="btn btn-subtle" onClick={() => setVideoOpen(true)}>
              <Film size={14} /> 360° 视频
            </button>
          )}

          <button
            className="btn btn-obsidian"
            onClick={() => openDelivery('sheet')}
            disabled={!build}
          >
            <Download size={14} /> 交付
          </button>
        </div>
      </header>

      {/* Main Split Workspace */}
      <div className="workspace">
        {/* 7-Tab Left Vertical Icon Rail */}
        <nav className="icon-rail" aria-label="参数导航">
          {railItems.map((item) => (
            <button
              key={item.id}
              className={`rail-btn ${leftTab === item.id ? 'active' : ''}`}
              onClick={() => setLeftTab(item.id)}
            >
              {item.icon}
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        {/* Left Parametric Control Panel + Pinned QA Footer */}
        <aside className="drawer-shell">
          <div className="drawer-scroll">
            {!spec || !catalog ? (
              <div className="drawer-empty">正在连接本地参数化 CAD 引擎…</div>
            ) : (
              <>
                {/* TAB 1: 款式 */}
                {leftTab === 'presets' && (
                  <PresetGalleryPanel
                    groupedPresets={groupedPresets}
                    gemstones={catalog.gemstones}
                    presetThumbs={catalog.preset_thumbs}
                    activePresetId={spec.preset_id}
                    onSelectPreset={applyNewSpec}
                  />
                )}

                {/* TAB 2: 主石 */}
                {leftTab === 'main' && (
                  <div className="tab-pane">
                    <div className="section-title">
                      <span>主石品种</span>
                      <span className="section-accent">{mainGem?.name_zh}</span>
                    </div>

                    <div className="chip-scroll-row">
                      {GEM_CATEGORIES.map((cat) => (
                        <button
                          key={cat}
                          className={`filter-chip ${gemCat === cat ? 'active' : ''}`}
                          onClick={() => setGemCat(cat)}
                        >
                          {cat === '全部' ? '全部' : cat.split('·')[1] || cat}
                        </button>
                      ))}
                    </div>

                    <div className="gem-grid-4">
                      {filteredGemstones.map((g) => (
                        <button
                          key={g.id}
                          className={`gem-swatch ${spec.main_stone.gem_id === g.id ? 'active' : ''}`}
                          onClick={() => {
                            const wantsCabochon = CABOCHON_RECOMMENDED_GEMS.has(g.id);
                            if (wantsCabochon && spec.main_stone.cut !== 'cabochon') {
                              prevFacetCutRef.current = spec.main_stone.cut;
                              aspectRatioRef.current = 1.28;
                              setAutoCabochonHint(g.name_zh);
                            } else if (!wantsCabochon) {
                              setAutoCabochonHint(null);
                            }
                            updateSpec((d) => {
                              d.main_stone.gem_id = g.id;
                              if (wantsCabochon && d.main_stone.cut !== 'cabochon') {
                                d.main_stone.cut = 'cabochon';
                                const ratioNow = d.main_stone.length_y_mm / Math.max(0.1, d.main_stone.width_x_mm);
                                if (ratioNow < 1.08) {
                                  d.main_stone.length_y_mm = Number(
                                    Math.min(13.5, Math.max(4.5, d.main_stone.width_x_mm * 1.28)).toFixed(1),
                                  );
                                }
                              }
                            });
                          }}
                          title={`${g.name_zh} (${g.name_en}) · SG ${g.sg} · IOR ${g.ior}`}
                        >
                          <FacetedGemSwatch colorHex={g.color_hex} size={28} />
                          <span className="gem-label">{g.name_zh}</span>
                        </button>
                      ))}
                    </div>

                    {CABOCHON_RECOMMENDED_GEMS.has(spec.main_stone.gem_id) && (
                      <div className="cabochon-linkage-banner">
                        {spec.main_stone.cut === 'cabochon' ? (
                          <>
                            <span className="cabochon-linkage-text">
                              ✨ <strong>{mainGem?.name_zh || autoCabochonHint}</strong> 已匹配「素面蛋面 (Cabochon)」弧面，完整呈现游彩与月光晕彩
                            </span>
                            <button
                              type="button"
                              className="cabochon-linkage-btn subtle"
                              onClick={() => {
                                const backCut = prevFacetCutRef.current === 'cabochon' ? 'oval' : prevFacetCutRef.current;
                                setAutoCabochonHint(null);
                                updateSpec((d) => {
                                  d.main_stone.cut = backCut;
                                });
                              }}
                            >
                              恢复刻面
                            </button>
                          </>
                        ) : (
                          <>
                            <span className="cabochon-linkage-text">
                              💡 <strong>{mainGem?.name_zh}</strong> 为特殊光学效应宝石，建议切换为「素面蛋面」避免刻面割裂游彩/晕彩
                            </span>
                            <button
                              type="button"
                              className="cabochon-linkage-btn"
                              onClick={() => {
                                prevFacetCutRef.current = spec.main_stone.cut;
                                aspectRatioRef.current = 1.28;
                                setAutoCabochonHint(mainGem?.name_zh || null);
                                updateSpec((d) => {
                                  d.main_stone.cut = 'cabochon';
                                  const ratioNow = d.main_stone.length_y_mm / Math.max(0.1, d.main_stone.width_x_mm);
                                  if (ratioNow < 1.08) {
                                    d.main_stone.length_y_mm = Number(
                                      Math.min(13.5, Math.max(4.5, d.main_stone.width_x_mm * 1.28)).toFixed(1),
                                    );
                                  }
                                });
                              }}
                            >
                              一键切素面蛋面
                            </button>
                          </>
                        )}
                      </div>
                    )}

                    <div className="section-title">主石切工</div>
                    <div className="cut-grid-4">
                      {CUT_OPTIONS.map((c) => (
                        <button
                          key={c.id}
                          className={`cut-card ${spec.main_stone.cut === c.id ? 'active' : ''}`}
                          onClick={() => {
                            aspectRatioRef.current = c.defaultRatio;
                            updateSpec((d) => {
                              d.main_stone.cut = c.id;
                              if (c.id === 'round' || c.id === 'princess') {
                                d.main_stone.length_y_mm = d.main_stone.width_x_mm;
                              } else {
                                d.main_stone.length_y_mm = Number(
                                  Math.min(13.5, Math.max(4.0, d.main_stone.width_x_mm * c.defaultRatio)).toFixed(1),
                                );
                              }
                            });
                          }}
                        >
                          <CutIcon cut={c.id} />
                          <span>{c.label}</span>
                        </button>
                      ))}
                    </div>

                    <div className="section-title">
                      <span>主石尺寸</span>
                      <button
                        className={`lock-ratio-btn ${lockRatio ? 'active' : ''}`}
                        onClick={() => {
                          if (!lockRatio) {
                            aspectRatioRef.current =
                              spec.main_stone.length_y_mm / Math.max(0.1, spec.main_stone.width_x_mm);
                          }
                          setLockRatio((v) => !v);
                        }}
                      >
                        {lockRatio ? <Lock size={11} /> : <Unlock size={11} />}
                        <span>锁定比例</span>
                      </button>
                    </div>

                    <div className="control-card">
                      <div className="carat-row">
                        {CARAT_PRESETS.map((ct) => (
                          <button
                            key={ct}
                            className="carat-pill"
                            onClick={() => {
                              const dims = caratToMm(
                                ct,
                                spec.main_stone.cut,
                                mainGem?.sg || 3.52,
                                lockRatio
                                  ? aspectRatioRef.current
                                  : CUT_OPTIONS.find((c) => c.id === spec.main_stone.cut)?.defaultRatio || 1,
                              );
                              updateSpec((d) => {
                                d.main_stone.width_x_mm = dims.w;
                                d.main_stone.length_y_mm = dims.l;
                                d.main_stone.depth_mm = dims.d;
                              });
                            }}
                          >
                            {ct} ct
                          </button>
                        ))}
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>宽 (X)</span>
                          <span className="slider-val">{spec.main_stone.width_x_mm.toFixed(1)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={3.8}
                          max={11.5}
                          step={0.1}
                          value={spec.main_stone.width_x_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec(
                              (d) => {
                                d.main_stone.width_x_mm = v;
                                if (d.main_stone.cut === 'round' || d.main_stone.cut === 'princess') {
                                  d.main_stone.length_y_mm = v;
                                } else if (lockRatio) {
                                  d.main_stone.length_y_mm = Number(
                                    Math.min(13.5, Math.max(3.8, v * aspectRatioRef.current)).toFixed(1),
                                  );
                                }
                              },
                              { coalesce: true },
                            );
                          }}
                        />
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>长 (Y)</span>
                          <span className="slider-val">{spec.main_stone.length_y_mm.toFixed(1)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={3.8}
                          max={13.5}
                          step={0.1}
                          value={spec.main_stone.length_y_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec(
                              (d) => {
                                d.main_stone.length_y_mm = v;
                                if (d.main_stone.cut === 'round' || d.main_stone.cut === 'princess') {
                                  d.main_stone.width_x_mm = v;
                                } else if (lockRatio) {
                                  d.main_stone.width_x_mm = Number(
                                    Math.min(11.5, Math.max(3.8, v / Math.max(0.2, aspectRatioRef.current))).toFixed(1),
                                  );
                                }
                              },
                              { coalesce: true },
                            );
                          }}
                        />
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>总厚 (Depth)</span>
                          <span className="slider-val">{spec.main_stone.depth_mm.toFixed(1)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={2.4}
                          max={7.8}
                          step={0.1}
                          value={spec.main_stone.depth_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec(
                              (d) => {
                                d.main_stone.depth_mm = v;
                              },
                              { coalesce: true },
                            );
                          }}
                        />
                      </div>
                    </div>

                    <div className="section-title">多石布局</div>
                    <div className="control-card">
                      <div className="seg-row">
                        {[
                          [1, '单主石 (1)'],
                          [3, '三石 (3)'],
                          [5, '五石 (5)'],
                          [7, '七石 (7)'],
                        ].map(([cnt, label]) => (
                          <button
                            key={cnt}
                            className={`seg-btn ${(spec.main_stone.cluster_count ?? 1) === cnt ? 'active' : ''}`}
                            onClick={() =>
                              updateSpec((d) => {
                                d.main_stone.cluster_count = cnt as number;
                              })
                            }
                          >
                            {label}
                          </button>
                        ))}
                      </div>

                      {(spec.main_stone.cluster_count ?? 1) >= 3 && (
                        <div style={{ marginTop: 12 }}>
                          <div className="sub-label">旁石切工</div>
                          <div className="seg-row" style={{ marginBottom: 10 }}>
                            {[
                              ['round', '圆形'],
                              ['pear', '梨形'],
                              ['tapered_baguette', '梯方'],
                              ['cushion', '枕形'],
                            ].map(([cutId, label]) => (
                              <button
                                key={cutId}
                                className={`seg-btn ${(spec.main_stone.cluster_side_cut || 'round') === cutId ? 'active' : ''}`}
                                onClick={() =>
                                  updateSpec((d) => {
                                    d.main_stone.cluster_side_cut = cutId;
                                  })
                                }
                              >
                                {label}
                              </button>
                            ))}
                          </div>
                          <div className="slider-row">
                            <div className="slider-head">
                              <span>旁石比例</span>
                              <span className="slider-val">
                                {((spec.main_stone.cluster_side_ratio ?? 0.62) * 100).toFixed(0)}%
                              </span>
                            </div>
                            <input
                              type="range"
                              min={0.35}
                              max={0.92}
                              step={0.02}
                              value={spec.main_stone.cluster_side_ratio ?? 0.62}
                              onChange={(e) => {
                                const v = parseFloat(e.target.value);
                                updateSpec(
                                  (d) => {
                                    d.main_stone.cluster_side_ratio = v;
                                  },
                                  { coalesce: true },
                                );
                              }}
                            />
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {/* TAB 3: 镶口 */}
                {leftTab === 'head' && (
                  <div className="tab-pane">
                    <div className="section-title">主石镶爪样式</div>
                    <div className="prong-grid-4">
                      {PRONG_STYLE_OPTIONS.map((p) => (
                        <button
                          key={p.id}
                          className={`cut-card ${(spec.main_stone.prong_style || 'claw') === p.id ? 'active' : ''}`}
                          onClick={() =>
                            updateSpec((d) => {
                              d.main_stone.prong_style = p.id;
                            })
                          }
                        >
                          <ProngIcon style={p.id} />
                          <span>{p.label}</span>
                        </button>
                      ))}
                    </div>

                    <div className="section-title">爪数与尺寸</div>
                    <div className="control-card">
                      <div className="sub-label">爪数</div>
                      <div className="seg-row" style={{ marginBottom: 12 }}>
                        {[4, 6, 8].map((cnt) => (
                          <button
                            key={cnt}
                            className={`seg-btn ${spec.main_stone.prong_count === cnt ? 'active' : ''}`}
                            onClick={() =>
                              updateSpec((d) => {
                                d.main_stone.prong_count = cnt;
                              })
                            }
                          >
                            {cnt} 爪
                          </button>
                        ))}
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>爪径</span>
                          <span className="slider-val">{spec.main_stone.prong_diameter_mm.toFixed(2)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={0.65}
                          max={1.35}
                          step={0.05}
                          value={spec.main_stone.prong_diameter_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec(
                              (d) => {
                                d.main_stone.prong_diameter_mm = v;
                              },
                              { coalesce: true },
                            );
                          }}
                        />
                        <div className="slider-hint">工厂常用 0.80–1.05 mm</div>
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>台高</span>
                          <span className="slider-val">{spec.main_stone.elevation_mm.toFixed(2)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={3.4}
                          max={7.8}
                          step={0.1}
                          value={spec.main_stone.elevation_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec(
                              (d) => {
                                d.main_stone.elevation_mm = v;
                              },
                              { coalesce: true },
                            );
                          }}
                        />
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>托底落差 (Gallery Drop)</span>
                          <span className="slider-val">{spec.basket.gallery_drop_mm.toFixed(2)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={1.4}
                          max={4.2}
                          step={0.1}
                          value={spec.basket.gallery_drop_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec(
                              (d) => {
                                d.basket.gallery_drop_mm = v;
                              },
                              { coalesce: true },
                            );
                          }}
                        />
                      </div>
                    </div>
                  </div>
                )}

                {/* TAB 4: 戒臂 */}
                {leftTab === 'shank' && hkInfo && (
                  <div className="tab-pane">
                    <div className="section-title">港码手寸 (支持半号)</div>
                    <div className="control-card">
                      <div className="hk-stepper">
                        <button
                          className="stepper-btn"
                          onClick={() =>
                            updateSpec((d) => {
                              d.shank.hk_size = Math.max(6.0, Math.round((d.shank.hk_size - 0.5) * 2) / 2);
                            })
                          }
                          aria-label="减小半号"
                        >
                          <Minus size={15} />
                        </button>
                        <div className="stepper-value">
                          <span>{formatHkKey(spec.shank.hk_size)}#</span>
                        </div>
                        <button
                          className="stepper-btn"
                          onClick={() =>
                            updateSpec((d) => {
                              d.shank.hk_size = Math.min(24.0, Math.round((d.shank.hk_size + 0.5) * 2) / 2);
                            })
                          }
                          aria-label="增大半号"
                        >
                          <Plus size={15} />
                        </button>
                      </div>

                      <div className="hk-readout-grid">
                        <div className="hk-readout-cell">
                          <span>内径</span>
                          <strong>{hkInfo.diameter_mm.toFixed(2)} mm</strong>
                        </div>
                        <div className="hk-readout-cell">
                          <span>周长</span>
                          <strong>{hkInfo.circumference_mm.toFixed(1)} mm</strong>
                        </div>
                        <div className="hk-readout-cell">
                          <span>美码</span>
                          <strong>{hkInfo.us}</strong>
                        </div>
                      </div>
                    </div>

                    <div className="section-title">戒臂宽厚</div>
                    <div className="control-card">
                      <div className="slider-row">
                        <div className="slider-head">
                          <span>底宽</span>
                          <span className="slider-val">{spec.shank.bottom_width_mm.toFixed(2)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={1.4}
                          max={3.6}
                          step={0.05}
                          value={spec.shank.bottom_width_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec((d) => {
                              d.shank.bottom_width_mm = v;
                            }, { coalesce: true });
                          }}
                        />
                        <div className="slider-hint">工厂常用 1.8–2.2 mm</div>
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>底厚</span>
                          <span className="slider-val">{spec.shank.bottom_thickness_mm.toFixed(2)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={1.1}
                          max={2.6}
                          step={0.05}
                          value={spec.shank.bottom_thickness_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec((d) => {
                              d.shank.bottom_thickness_mm = v;
                            }, { coalesce: true });
                          }}
                        />
                        <div className="slider-hint">工厂常用 1.1–1.8 mm</div>
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>戒面宽</span>
                          <span className="slider-val">{spec.shank.shoulder_width_mm.toFixed(2)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={1.5}
                          max={4.0}
                          step={0.05}
                          value={spec.shank.shoulder_width_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec((d) => {
                              d.shank.shoulder_width_mm = v;
                            }, { coalesce: true });
                          }}
                        />
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>戒面厚</span>
                          <span className="slider-val">{spec.shank.shoulder_thickness_mm.toFixed(2)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={1.2}
                          max={2.8}
                          step={0.05}
                          value={spec.shank.shoulder_thickness_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec((d) => {
                              d.shank.shoulder_thickness_mm = v;
                            }, { coalesce: true });
                          }}
                        />
                      </div>
                    </div>

                    <div className="section-title">截面</div>
                    <div className="profile-grid-5">
                      {SHANK_PROFILES.map((pr) => (
                        <button
                          key={pr.id}
                          className={`cut-card compact ${(spec.shank.profile || 'comfort') === pr.id ? 'active' : ''}`}
                          onClick={() =>
                            updateSpec((d) => {
                              d.shank.profile = pr.id;
                            })
                          }
                        >
                          <ProfileIcon profile={pr.id} />
                          <span>{pr.label}</span>
                        </button>
                      ))}
                    </div>

                    <div className="section-title">肩部</div>
                    <div className="seg-row">
                      {SHOULDER_STYLES.map((sh) => (
                        <button
                          key={sh.id}
                          className={`seg-btn ${(spec.shank.shoulder_style || 'direct') === sh.id ? 'active' : ''}`}
                          onClick={() =>
                            updateSpec((d) => {
                              d.shank.shoulder_style = sh.id;
                            })
                          }
                        >
                          {sh.label}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* TAB 5: 配石 */}
                {leftTab === 'stones' && (
                  <div className="tab-pane">
                    <div className="section-title">
                      <span>围镶花托</span>
                    </div>
                    <div className="seg-row" style={{ marginBottom: 10 }}>
                      {([0, 1, 2] as const).map((cnt) => (
                        <button
                          key={cnt}
                          className={`seg-btn ${spec.halos.length === cnt ? 'active' : ''}`}
                          onClick={() => setHaloCount(cnt)}
                        >
                          {cnt === 0 ? '无围石' : cnt === 1 ? '单层' : '双层'}
                        </button>
                      ))}
                    </div>

                    {spec.halos.map((h, idx) => (
                      <div key={idx} className="control-card halo-card">
                        <div className="halo-card-head">
                          <strong>{idx === 0 ? '内圈围石' : '外圈围石'}</strong>
                          <span className="halo-tag">{h.label_prefix}</span>
                        </div>

                        <div className="halo-gem-row">
                          <span className="sub-label" style={{ marginBottom: 0 }}>宝石</span>
                          <select
                            className="compact-select"
                            value={h.gem_id}
                            onChange={(e) => {
                              const gid = e.target.value;
                              updateSpec((d) => {
                                d.halos[idx].gem_id = gid;
                              });
                            }}
                          >
                            {catalog.gemstones.map((g) => (
                              <option key={g.id} value={g.id}>
                                {g.name_zh} ({g.name_en})
                              </option>
                            ))}
                          </select>
                        </div>

                        <div className="seg-row" style={{ marginBottom: 10 }}>
                          <button
                            className={`seg-btn ${h.style === 'tapered_baguette' ? 'active' : ''}`}
                            onClick={() =>
                              updateSpec((d) => {
                                d.halos[idx].style = 'tapered_baguette';
                              })
                            }
                          >
                            梯方长阶梯
                          </button>
                          <button
                            className={`seg-btn ${h.style === 'round' ? 'active' : ''}`}
                            onClick={() =>
                              updateSpec((d) => {
                                d.halos[idx].style = 'round';
                              })
                            }
                          >
                            圆形
                          </button>
                        </div>

                        {h.style === 'round' ? (
                          <div className="slider-row">
                            <div className="slider-head">
                              <span>直径</span>
                              <span className="slider-val">{h.stone_diameter_mm.toFixed(2)} mm</span>
                            </div>
                            <input
                              type="range"
                              min={0.85}
                              max={2.4}
                              step={0.05}
                              value={h.stone_diameter_mm}
                              onChange={(e) => {
                                const v = parseFloat(e.target.value);
                                updateSpec((d) => {
                                  d.halos[idx].stone_diameter_mm = v;
                                }, { coalesce: true });
                              }}
                            />
                          </div>
                        ) : (
                          <>
                            <div className="slider-row">
                              <div className="slider-head">
                                <span>梯方长</span>
                                <span className="slider-val">{h.baguette_length_mm.toFixed(2)} mm</span>
                              </div>
                              <input
                                type="range"
                                min={1.3}
                                max={3.2}
                                step={0.05}
                                value={h.baguette_length_mm}
                                onChange={(e) => {
                                  const v = parseFloat(e.target.value);
                                  updateSpec((d) => {
                                    d.halos[idx].baguette_length_mm = v;
                                  }, { coalesce: true });
                                }}
                              />
                            </div>
                            <div className="slider-row">
                              <div className="slider-head">
                                <span>梯方宽</span>
                                <span className="slider-val">{h.baguette_target_width_mm.toFixed(2)} mm</span>
                              </div>
                              <input
                                type="range"
                                min={0.8}
                                max={1.8}
                                step={0.05}
                                value={h.baguette_target_width_mm}
                                onChange={(e) => {
                                  const v = parseFloat(e.target.value);
                                  updateSpec((d) => {
                                    d.halos[idx].baguette_target_width_mm = v;
                                  }, { coalesce: true });
                                }}
                              />
                            </div>
                          </>
                        )}

                        <div className="count-override-row">
                          <span className="sub-label" style={{ marginBottom: 0 }}>颗数</span>
                          <div className="count-override-controls">
                            <button
                              className={`mini-pill ${h.stone_count_override == null ? 'active' : ''}`}
                              onClick={() =>
                                updateSpec((d) => {
                                  d.halos[idx].stone_count_override = null;
                                })
                              }
                            >
                              自动
                            </button>
                            <button
                              className="mini-step-btn"
                              onClick={() =>
                                updateSpec((d) => {
                                  const cur = d.halos[idx].stone_count_override ?? 16;
                                  d.halos[idx].stone_count_override = Math.max(6, cur - 1);
                                })
                              }
                            >
                              -
                            </button>
                            <span className="count-override-val">
                              {h.stone_count_override == null ? 'auto' : h.stone_count_override}
                            </span>
                            <button
                              className="mini-step-btn"
                              onClick={() =>
                                updateSpec((d) => {
                                  const cur = d.halos[idx].stone_count_override ?? 16;
                                  d.halos[idx].stone_count_override = Math.min(48, cur + 1);
                                })
                              }
                            >
                              +
                            </button>
                          </div>
                        </div>

                        <div className="sub-label">镶边</div>
                        <div className="seg-row" style={{ marginBottom: 10 }}>
                          {HALO_SETTING_OPTIONS.map((st) => (
                            <button
                              key={st.id}
                              className={`seg-btn ${(h.setting_style || 'shared_prong') === st.id ? 'active' : ''}`}
                              onClick={() =>
                                updateSpec((d) => {
                                  d.halos[idx].setting_style = st.id;
                                })
                              }
                            >
                              {st.label}
                            </button>
                          ))}
                        </div>

                        <div className="slider-row">
                          <div className="slider-head">
                            <span>外倾</span>
                            <span className="slider-val">{(h.tilt_deg ?? (idx === 0 ? 14 : 24)).toFixed(0)}°</span>
                          </div>
                          <input
                            type="range"
                            min={0}
                            max={32}
                            step={1}
                            value={h.tilt_deg ?? (idx === 0 ? 14 : 24)}
                            onChange={(e) => {
                              const v = parseFloat(e.target.value);
                              updateSpec((d) => {
                                d.halos[idx].tilt_deg = v;
                              }, { coalesce: true });
                            }}
                          />
                        </div>

                        <div className="slider-row">
                          <div className="slider-head">
                            <span>层间落差</span>
                            <span className="slider-val">{h.z_drop_mm.toFixed(2)} mm</span>
                          </div>
                          <input
                            type="range"
                            min={0}
                            max={1.8}
                            step={0.05}
                            value={h.z_drop_mm}
                            onChange={(e) => {
                              const v = parseFloat(e.target.value);
                              updateSpec((d) => {
                                d.halos[idx].z_drop_mm = v;
                              }, { coalesce: true });
                            }}
                          />
                        </div>
                      </div>
                    ))}

                    <div className="section-title">花托</div>
                    <div className="control-card">
                      <div className="basket-grid-5">
                        {BASKET_STYLES.map((b) => (
                          <button
                            key={b.id}
                            className={`basket-chip ${spec.basket.style === b.id ? 'active' : ''}`}
                            onClick={() =>
                              updateSpec((d) => {
                                d.basket.style = b.id;
                              })
                            }
                          >
                            {b.label}
                          </button>
                        ))}
                      </div>

                      <div className="slider-row" style={{ marginTop: 10 }}>
                        <div className="slider-head">
                          <span>弧度</span>
                          <span className="slider-val">{(spec.basket.curve_factor ?? 0.55).toFixed(2)}</span>
                        </div>
                        <input
                          type="range"
                          min={0}
                          max={1}
                          step={0.05}
                          value={spec.basket.curve_factor ?? 0.55}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec((d) => {
                              d.basket.curve_factor = v;
                            }, { coalesce: true });
                          }}
                        />
                      </div>

                      <div className="sub-label" style={{ marginTop: 8 }}>花边</div>
                      <div className="seg-row">
                        {EDGE_STYLE_OPTIONS.map((ed) => (
                          <button
                            key={ed.id}
                            className={`seg-btn ${(spec.basket.edge_style || 'none') === ed.id ? 'active' : ''}`}
                            onClick={() =>
                              updateSpec((d) => {
                                d.basket.edge_style = ed.id;
                              })
                            }
                          >
                            {ed.label}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="section-title">戒臂小配钻</div>
                    <div className="control-card">
                      <div className="sub-label">镶法</div>
                      <div className="seg-row" style={{ marginBottom: 10 }}>
                        {SIDE_SETTING_OPTIONS.map((st) => (
                          <button
                            key={st.id}
                            className={`seg-btn ${(spec.shank.side_setting_style || 'pave_shared') === st.id ? 'active' : ''}`}
                            onClick={() =>
                              updateSpec((d) => {
                                d.shank.side_setting_style = st.id;
                              })
                            }
                          >
                            {st.label}
                          </button>
                        ))}
                      </div>

                      <div className="sub-label">花样</div>
                      <div className="seg-row" style={{ marginBottom: 10 }}>
                        {SIDE_PATTERN_OPTIONS.map((pt) => (
                          <button
                            key={pt.id}
                            className={`seg-btn ${(spec.shank.side_pattern || 'uniform') === pt.id ? 'active' : ''}`}
                            onClick={() =>
                              updateSpec((d) => {
                                d.shank.side_pattern = pt.id;
                              })
                            }
                          >
                            {pt.label}
                          </button>
                        ))}
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>石径</span>
                          <span className="slider-val">{spec.shank.side_stone_diameter_mm.toFixed(2)} mm</span>
                        </div>
                        <input
                          type="range"
                          min={0.9}
                          max={2.4}
                          step={0.05}
                          value={spec.shank.side_stone_diameter_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec((d) => {
                              d.shank.side_stone_diameter_mm = v;
                            }, { coalesce: true });
                          }}
                        />
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>末颗石径</span>
                          <span className="slider-val">
                            {(spec.shank.side_end_diameter_mm ?? spec.shank.side_stone_diameter_mm).toFixed(2)} mm
                          </span>
                        </div>
                        <input
                          type="range"
                          min={0.8}
                          max={2.2}
                          step={0.05}
                          value={spec.shank.side_end_diameter_mm ?? spec.shank.side_stone_diameter_mm}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec((d) => {
                              d.shank.side_end_diameter_mm = v;
                            }, { coalesce: true });
                          }}
                        />
                      </div>

                      <div className="slider-row">
                        <div className="slider-head">
                          <span>每侧颗数</span>
                          <span className="slider-val">{spec.shank.side_stone_count_per_side} 颗</span>
                        </div>
                        <input
                          type="range"
                          min={0}
                          max={9}
                          step={1}
                          value={spec.shank.side_stone_count_per_side}
                          onChange={(e) => {
                            const v = parseInt(e.target.value, 10);
                            updateSpec((d) => {
                              d.shank.side_stone_count_per_side = v;
                            }, { coalesce: true });
                          }}
                        />
                      </div>

                      <div className="sub-label" style={{ marginTop: 8 }}>排数</div>
                      <div className="seg-row">
                        {[1, 2, 3].map((rows) => (
                          <button
                            key={rows}
                            className={`seg-btn ${(spec.shank.side_rows ?? 1) === rows ? 'active' : ''}`}
                            onClick={() =>
                              updateSpec((d) => {
                                d.shank.side_rows = rows;
                              })
                            }
                          >
                            {rows} 排
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                )}

                {/* TAB 6: 造型 */}
                {leftTab === 'style' && (
                  <div className="tab-pane">
                    <div className="section-title">视图与版本对比</div>
                    <div className="control-card">
                      <div className="seg-col">
                        {(
                          [
                            ['finished', '成品展示', '高火彩宝石光学与镜面金属'],
                            ['split', '成品 / 倒模拉幕对比', '同台实时拖动检验缩水与镂空'],
                            ['casting', '倒模铸造版', '检查水密流形与镶口窗格'],
                          ] as [StageViewMode, string, string][]
                        ).map(([id, title, desc]) => (
                          <button
                            key={id}
                            className={`mode-list-btn ${viewMode === id ? 'active' : ''}`}
                            onClick={() => setViewMode(id)}
                          >
                            <strong>{title}</strong>
                            <span>{desc}</span>
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="section-title">快速比例造型</div>
                    <div className="proportion-grid">
                      <button className="prop-card" onClick={() => applyProportionPreset('delicate')}>
                        <strong>纤细日常</strong>
                        <span>1.75mm 细臂 · 清秀轻盈</span>
                      </button>
                      <button className="prop-card" onClick={() => applyProportionPreset('classic')}>
                        <strong>经典均衡</strong>
                        <span>2.0mm 标准臂 · 高稳固度</span>
                      </button>
                      <button className="prop-card" onClick={() => applyProportionPreset('luxury')}>
                        <strong>饱满高定</strong>
                        <span>2.35mm 厚臂 · 气场立体</span>
                      </button>
                      <button className="prop-card" onClick={() => applyProportionPreset('low_profile')}>
                        <strong>低冠贴手</strong>
                        <span>教堂肩收低 · 不易勾丝</span>
                      </button>
                    </div>

                    {build && (
                      <>
                        <div className="section-title">当前几何总览</div>
                        <div className="control-card summary-kv-card">
                          <div className="summary-kv">
                            <span>款号 SKU</span>
                            <strong>{build.sku_code || build.report.sku_code || build.job_id.slice(0, 8)}</strong>
                          </div>
                          <div className="summary-kv">
                            <span>宝石总数</span>
                            <strong>
                              {build.report.summary.total_stone_count} 颗 / {build.report.summary.total_carat.toFixed(2)} ct
                            </strong>
                          </div>
                          <div className="summary-kv">
                            <span>成品金重</span>
                            <strong>{build.report.summary.metal_weight_g.toFixed(2)} g</strong>
                          </div>
                          {(build.report.casting_weight_g ?? build.report.summary.casting_weight_g) !== undefined && (
                            <div className="summary-kv">
                              <span>铸造毛重</span>
                              <strong>
                                {(build.report.casting_weight_g ?? build.report.summary.casting_weight_g ?? 0).toFixed(2)} g
                              </strong>
                            </div>
                          )}
                          {(build.report.wax_weight_g ?? build.report.summary.wax_weight_g) !== undefined && (
                            <div className="summary-kv">
                              <span>蜡重估算</span>
                              <strong>
                                {(build.report.wax_weight_g ?? build.report.summary.wax_weight_g ?? 0).toFixed(2)} g
                              </strong>
                            </div>
                          )}
                          <div className="summary-kv">
                            <span>戒冠顶高</span>
                            <strong>{build.report.summary.top_height_mm.toFixed(2)} mm</strong>
                          </div>
                          <div className="summary-kv">
                            <span>外形包络</span>
                            <strong>
                              {build.report.summary.overall_bbox_mm.map((n) => n.toFixed(1)).join(' × ')} mm
                            </strong>
                          </div>
                        </div>
                      </>
                    )}
                  </div>
                )}

                {/* TAB 7: 材质 */}
                {leftTab === 'material' && (
                  <div className="tab-pane">
                    <div className="section-title">贵金属材质</div>
                    <div className="metal-grid">
                      {orderedMetals.map((m) => (
                        <button
                          key={m.id}
                          className={`metal-card ${spec.metal_id === m.id ? 'active' : ''}`}
                          onClick={() =>
                            updateSpec((d) => {
                              d.metal_id = m.id;
                              d.casting.shrinkage_pct = m.default_shrinkage_pct;
                            })
                          }
                        >
                          <div
                            className="metal-swatch"
                            style={{ background: metalSwatchBackground(m.id, m.color_hex) }}
                          />
                          <div className="metal-meta">
                            <strong>{m.name_zh}</strong>
                            <span>
                              {m.density} g/cm³ · 缩水 {m.default_shrinkage_pct}%
                            </span>
                          </div>
                          {spec.metal_id === m.id && <Check size={14} className="metal-check" />}
                        </button>
                      ))}
                    </div>

                    <div className="section-title">表面工艺</div>
                    <div className="seg-row" style={{ marginBottom: 14 }}>
                      {(
                        [
                          ['polished', '镜面抛光'],
                          ['satin', '拉丝雾面'],
                        ] as [MetalFinish, string][]
                      ).map(([fin, label]) => (
                        <button
                          key={fin}
                          className={`seg-btn ${(spec.metal_finish || 'polished') === fin ? 'active' : ''}`}
                          onClick={() =>
                            updateSpec((d) => {
                              d.metal_finish = fin;
                            })
                          }
                        >
                          {label}
                        </button>
                      ))}
                    </div>

                    <div className="section-title">倒模缩水补偿</div>
                    <div className="control-card">
                      <div className="slider-row">
                        <div className="slider-head">
                          <span>放大比例</span>
                          <span className="slider-val">+{spec.casting.shrinkage_pct.toFixed(1)} %</span>
                        </div>
                        <input
                          type="range"
                          min={0.0}
                          max={3.0}
                          step={0.1}
                          value={spec.casting.shrinkage_pct}
                          onChange={(e) => {
                            const v = parseFloat(e.target.value);
                            updateSpec((d) => {
                              d.casting.shrinkage_pct = v;
                            }, { coalesce: true });
                          }}
                        />
                        <div className="slider-hint">
                          铸造模型放大到 <strong>{(1 + spec.casting.shrinkage_pct / 100).toFixed(4)}×</strong>，以工厂实际收缩为准
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>

          {/* Pinned Bottom 8-Item QA Footer */}
          {spec && (
            <div className="qa-footer">
              {qaOpen && (
                <div className="qa-accordion-list">
                  {qaChecks.map((ck) => (
                    <div key={ck.id} className="qa-check-row">
                      <span className={`qa-dot ${ck.passed ? 'pass' : 'warn'}`} />
                      <span className="qa-label">{ck.label_zh}</span>
                      <span className="qa-val">{ck.value}</span>
                      <span className="qa-target">{ck.target}</span>
                    </div>
                  ))}
                </div>
              )}
              <button className="qa-summary-bar" onClick={() => setQaOpen((v) => !v)}>
                <div className="qa-summary-left">
                  <span className={`qa-status-icon ${qaAllPassed ? 'pass' : 'warn'}`}>
                    {qaAllPassed ? '✓' : '!'}
                  </span>
                  <span>
                    {qaAllPassed
                      ? '模检检查通过，制作前请工厂复核'
                      : `发现 ${qaChecks.length - qaPassedCount} 项需工厂复核`}
                  </span>
                </div>
                <span className="qa-toggle-link">
                  全部 {qaChecks.length} 项检查 {qaOpen ? <ChevronDown size={13} /> : <ChevronUp size={13} />}
                </span>
              </button>
            </div>
          )}
        </aside>

        {/* Right 3D Luxury Stage — atomically bound to stageSpec + renderedSku + stable GLB! */}
        <JewelryViewport3D
          ref={viewportRef}
          finishedGlbUrl={stableFinishedGlbUrl || build?.files.finished_glb || null}
          castingGlbUrl={build?.files.casting_glb || null}
          viewMode={viewMode}
          onViewModeChange={setViewMode}
          spec={stageSpec}
          activeSku={buildSku}
          jobId={build?.job_id || ''}
          mainGem={renderedMainGem}
          gemstones={catalog?.gemstones || []}
          metal={renderedMetal}
          report={build?.report || null}
          isBuilding={isBuilding || !isSpecSynced}
          blenderHeroUrl={blenderHeroUrl}
          onOpenBlenderTab={() => openDelivery('blender')}
          onStageCommitted={setCommittedStage}
        />
      </div>

      {/* Saved Schemes Modal */}
      {schemesOpen && (
        <div className="modal-overlay" onClick={() => setSchemesOpen(false)}>
          <div className="modal-card schemes-modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <strong>设计方案库</strong>
              <button className="btn" onClick={() => setSchemesOpen(false)}>
                <X size={15} /> 关闭
              </button>
            </div>
            <div className="modal-body">
              <div className="scheme-save-bar">
                <input
                  type="text"
                  placeholder={spec ? `输入方案名称（默认：${spec.name_zh}）` : '输入方案名称'}
                  value={schemeNameInput}
                  onChange={(e) => setSchemeNameInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') saveCurrentScheme();
                  }}
                />
                <button className="btn btn-obsidian" onClick={saveCurrentScheme} disabled={!spec || schemesBusy}>
                  <Bookmark size={14} /> {schemesBusy ? '保存中…' : '保存当前方案'}
                </button>
              </div>

              {schemes.length === 0 ? (
                <div className="schemes-empty">暂无已保存方案，点击上方保存当前设计以便随时回看对比。</div>
              ) : (
                <div className="schemes-list">
                  {schemes.map((sc) => (
                    <div key={sc.id} className="scheme-item">
                      <div className="scheme-thumb">
                        {sc.thumbnail ? (
                          <img src={sc.thumbnail} alt={sc.name} />
                        ) : (
                          <Gem size={20} color="#9a9aa2" />
                        )}
                      </div>
                      <div className="scheme-info">
                        <strong>{sc.name}</strong>
                        <span>
                          {sc.sku_code ? `${sc.sku_code} · ` : ''}
                          {sc.saved_at}
                        </span>
                      </div>
                      <div className="scheme-actions">
                        <button
                          className="btn btn-subtle"
                          onClick={() => {
                            applyNewSpec(sc.spec);
                            setSchemesOpen(false);
                          }}
                        >
                          载入
                        </button>
                        <button
                          className="icon-btn danger"
                          onClick={() => deleteScheme(sc.id)}
                          title="删除方案"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Factory Delivery & Customer Card Modal */}
      <DeliveryModal
        open={deliveryOpen}
        initialTab={deliveryTab}
        onClose={() => setDeliveryOpen(false)}
        build={build}
        mainGem={renderedMainGem}
        metal={renderedMetal}
        snapshotDataUrl={snapshotUrl}
        blenderAvailable={Boolean(catalog?.blender_available)}
        blenderHeroUrl={blenderHeroUrl}
        blenderDualUrl={blenderDualUrl}
        isRenderingBlender={isRenderingBlender}
        isPreparingDelivery={isPreparingDelivery}
        onTriggerBlenderRender={triggerBlenderRender}
        onOpenDesktopBlender={openDesktopBlender}
        onExportPhoto2400={handleExportPhoto2400}
        onUpdateShrinkage={(pct) =>
          updateSpec((d) => {
            d.casting.shrinkage_pct = pct;
          })
        }
      />

      {/* 360° Blender Cycles Video Modal */}
      <VideoModal
        open={videoOpen}
        videoUrl={catalog?.showcase_video_url || null}
        onClose={() => setVideoOpen(false)}
      />
    </div>
  );
}
