import React, { useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import {
  Maximize2,
  Minimize2,
  Moon,
  RotateCcw,
  Ruler,
  Sparkles,
  Sun,
  Type,
} from 'lucide-react';
import type { BuildReport, GemstoneInfo, MetalInfo, RingSpec } from '../types';
import {
  bindRayTracedGemTransform,
  createAdularescenceMaterial,
  createMeleeGemMaterial,
  createOpalMaterial,
  createPreciousMetalMaterial,
  createRayTracedGemMaterial,
  extractConvexPlanesFromGeometry,
  getSpecialGemShaderKind,
  splitDisconnectedGeometryComponents,
  type ExtractedConvexPlanes,
  type RayTracedGemDebugInfo,
} from '../viewer/gemMaterials';
import {
  buildJewelryStudioRig,
  renderEditorialPoster,
  type JewelryStudioRig,
  type StageTheme,
} from '../viewer/jewelryStudio';
import { DimensionOverlay2D, type ProjectedDimensionData } from './DimensionOverlay2D';

export type StageViewMode = 'finished' | 'split' | 'casting';
export type CameraPreset = 'hero' | 'top' | 'front' | 'side' | 'back';

export interface ViewportHandle {
  captureSnapshot: () => string;
  captureHighResPhoto: (longEdgePx?: number) => string;
}

export interface CommittedStageMeta {
  sku: string;
  jobId: string;
  presetId: string;
  nameZh: string;
  cut: string;
  widthMm: number;
  lengthMm: number;
  depthMm: number;
  mainGem: GemstoneInfo | undefined;
  metal: MetalInfo | undefined;
  report: BuildReport | null;
}

export interface JewelryViewportProps {
  finishedGlbUrl: string | null;
  castingGlbUrl: string | null;
  viewMode: StageViewMode;
  onViewModeChange: (m: StageViewMode) => void;
  spec: RingSpec | null;
  activeSku?: string;
  jobId?: string;
  mainGem: GemstoneInfo | undefined;
  gemstones: GemstoneInfo[];
  metal: MetalInfo | undefined;
  report: BuildReport | null;
  isBuilding: boolean;
  blenderHeroUrl: string | null;
  onOpenBlenderTab: () => void;
  onStageCommitted?: (meta: CommittedStageMeta) => void;
}

interface V4ReportSummary {
  elevation_levels_mm?: Record<string, number>;
  casting_weight_g?: number;
  wax_weight_g?: number;
}

interface V4RingSpec {
  metal_finish?: 'polished' | 'satin';
}

interface CachedFinishedEntry {
  url: string;
  root: THREE.Group;
  center: THREE.Vector3;
  bbox: THREE.Box3;
}

interface CachedCastingEntry {
  url: string;
  root: THREE.Group;
  rawCenter: THREE.Vector3;
}

const MAX_GLB_CACHE = 8;

const DEFAULT_FALLBACK_DIAMOND: GemstoneInfo = {
  id: 'diamond',
  name_zh: '白钻',
  name_en: 'Diamond',
  sg: 3.52,
  ior: 2.417,
  dispersion: 0.044,
  color_hex: '#F5F8FF',
  rgb: [0.96, 0.97, 1.0],
};

function getMetalCode(metal: MetalInfo | undefined): string {
  if (!metal) return 'Pt 950';
  const id = metal.id.toLowerCase();
  if (id.includes('pt950') || id.includes('plat')) return 'Pt 950';
  if (id.includes('pt900')) return 'Pt 900';
  if (id.includes('18k') || id.includes('au750') || id.includes('750')) return 'Au 750';
  if (id.includes('14k') || id.includes('au585') || id.includes('585')) return 'Au 585';
  if (id.includes('22k') || id.includes('916')) return 'Au 916';
  if (id.includes('24k') || id.includes('999')) return 'Au 999';
  if (id.includes('925') || id.includes('silver')) return 'Ag 925';
  const match = metal.name_zh.match(/(Pt|Au|Ag)\s?\d{3}|(18K|14K|22K|24K)/i);
  return match ? match[0].replace(/^(\D+)(\d+)$/, '$1 $2') : 'Au 750';
}

function getMetalShortName(metal: MetalInfo | undefined, report: BuildReport | null): string {
  const raw = metal?.name_zh || report?.summary.metal_name_zh || 'Pt950';
  if (raw.includes('铂金')) return 'Pt950';
  if (raw.includes('18K')) return raw.replace(/\s+/g, '');
  if (raw.includes('14K')) return raw.replace(/\s+/g, '');
  return raw.slice(0, 6);
}

function getWatermarkWord(mainGem: GemstoneInfo | undefined, isLight: boolean): string {
  const raw = (mainGem?.name_en || 'Spinel').trim();
  const words = raw.split(/\s+/);
  const last = words[words.length - 1] || 'Spinel';
  const clean = last.replace(/[^A-Za-z-]/g, '') || 'Spinel';
  return isLight ? clean.toUpperCase() : clean;
}

function disposeObjectTree(root: THREE.Object3D, disposeMaterials = true) {
  const disposedGeos = new Set<THREE.BufferGeometry>();
  const disposedMats = new Set<THREE.Material>();
  root.traverse((obj) => {
    if (obj instanceof THREE.Mesh) {
      if (obj.geometry && !disposedGeos.has(obj.geometry)) {
        obj.geometry.dispose();
        disposedGeos.add(obj.geometry);
      }
      if (disposeMaterials) {
        const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
        for (const m of mats) {
          if (m && !disposedMats.has(m)) {
            m.dispose();
            disposedMats.add(m);
          }
        }
      }
    }
  });
}

function disposeMaterialSet(mats: THREE.Material[]) {
  const seen = new Set<THREE.Material>();
  for (const m of mats) {
    if (m && !seen.has(m)) {
      m.dispose();
      seen.add(m);
    }
  }
}

/**
 * Dynamic bounding-box camera framing so tall cabochons, double-halos, and large ring sizes
 * never collide with the top spec pill or bottom camera bar across all 5 presets.
 */
function getCameraGoal(
  preset: CameraPreset,
  bbox?: THREE.Box3 | null,
  aspect = 1.35,
): { pos: THREE.Vector3; target: THREE.Vector3 } {
  const size = new THREE.Vector3(21, 24, 18);
  const centerY = 0.6;
  if (bbox && !bbox.isEmpty()) {
    bbox.getSize(size);
    // Clamp against degenerate boxes
    size.x = Math.max(14, Math.min(36, size.x));
    size.y = Math.max(16, Math.min(38, size.y));
    size.z = Math.max(10, Math.min(32, size.z));
  }

  const safeAspect = Math.max(0.75, Math.min(2.4, aspect || 1.35));
  const halfFovRad = THREE.MathUtils.degToRad(29 * 0.5);
  const tanHalfV = Math.tan(halfFovRad);
  const tanHalfH = tanHalfV * safeAspect;

  const fitDist = (spanW: number, spanH: number, padV: number, padH: number, depthHalf: number) => {
    const dV = (spanH * 0.5 * padV) / tanHalfV;
    const dH = (spanW * 0.5 * padH) / tanHalfH;
    return Math.max(dV, dH) + depthHalf * 0.65;
  };

  switch (preset) {
    case 'top': {
      const dist = Math.max(38, Math.min(72, fitDist(size.x, size.z, 1.85, 1.55, size.y * 0.5)));
      return { pos: new THREE.Vector3(0, dist, 0.01), target: new THREE.Vector3(0, centerY, 0) };
    }
    case 'front': {
      // Extra vertical padding to clear top spec pill, bottom bar, and 2D dimension arrows
      const dist = Math.max(44, Math.min(78, fitDist(size.x, size.y, 1.72, 1.65, size.z * 0.5)));
      return { pos: new THREE.Vector3(0, 0.3, dist), target: new THREE.Vector3(0, 0.3, 0) };
    }
    case 'side': {
      const dist = Math.max(42, Math.min(76, fitDist(size.z, size.y, 1.68, 1.55, size.x * 0.5)));
      return { pos: new THREE.Vector3(dist, 2.2, 0), target: new THREE.Vector3(0, centerY, 0) };
    }
    case 'back': {
      const dist = Math.max(42, Math.min(76, fitDist(size.x, size.y, 1.68, 1.55, size.z * 0.5)));
      return { pos: new THREE.Vector3(0, 1.8, -dist), target: new THREE.Vector3(0, centerY, 0) };
    }
    case 'hero':
    default: {
      const dir = new THREE.Vector3(16.5, 23.5, 42).normalize();
      const radius = Math.max(size.x, size.y, size.z) * 0.5;
      const dist = Math.max(46, Math.min(74, fitDist(radius * 2.0, radius * 2.0, 1.62, 1.48, radius * 0.4)));
      return { pos: dir.multiplyScalar(dist), target: new THREE.Vector3(0, centerY, 0) };
    }
  }
}

const STAGE_SCOPED_CSS = `
.mj-stage-root {
  position: relative;
  flex: 1 1 0%;
  min-width: 0;
  height: 100%;
  overflow: hidden;
  user-select: none;
  container-type: inline-size;
  background: radial-gradient(circle at 50% 44%, #6a1a2b 0%, #440e1a 38%, #22060c 72%, #130306 100%);
  transition: background 0.35s ease;
}
.mj-stage-root.is-light {
  background: linear-gradient(180deg, #f8f7f5 0%, #f1efec 56%, #e8e5df 100%);
}
.mj-stage-canvas {
  position: absolute;
  inset: 0;
  z-index: 2;
}
.mj-stage-canvas canvas {
  display: block;
  width: 100% !important;
  height: 100% !important;
}
.mj-stage-watermark {
  position: absolute;
  inset: 0;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  pointer-events: none;
  padding: 0 28px;
  font-family: 'Cormorant Garamond', 'Playfair Display', Georgia, 'Times New Roman', serif;
  font-size: clamp(34px, 11.5cqi, 116px);
  font-style: italic;
  font-weight: 400;
  letter-spacing: 0.04em;
  color: rgba(224, 194, 138, 0.09);
  transform: translateY(-2%);
  transition: opacity 0.25s ease, color 0.35s ease, letter-spacing 0.35s ease;
}
.mj-stage-watermark-inner {
  max-width: 88%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: center;
}
.mj-stage-root.is-light .mj-stage-watermark {
  font-style: normal;
  font-weight: 500;
  letter-spacing: 0.14em;
  font-size: clamp(30px, 9.5cqi, 96px);
  color: rgba(22, 19, 17, 0.045);
}
.mj-stage-chrome-corner {
  position: absolute;
  z-index: 4;
  pointer-events: none;
  font-family: 'Inter', 'Helvetica Neue', Arial, sans-serif;
  text-transform: uppercase;
}
.mj-stage-chrome-tl {
  top: 66px;
  left: 34px;
}
.mj-stage-chrome-tr {
  top: 66px;
  right: 34px;
  text-align: right;
}
.mj-stage-chrome-bl {
  bottom: 24px;
  left: 34px;
}
.mj-stage-chrome-br {
  bottom: 24px;
  right: 34px;
  text-align: right;
}
.mj-stage-chrome-primary {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.22em;
  color: rgba(245, 233, 210, 0.85);
}
.mj-stage-root.is-light .mj-stage-chrome-primary {
  color: rgba(28, 24, 21, 0.82);
}
.mj-stage-chrome-rule {
  width: 28px;
  height: 1px;
  margin: 6px 0;
  background: rgba(224, 194, 138, 0.38);
}
.mj-stage-chrome-tr .mj-stage-chrome-rule {
  margin-left: auto;
}
.mj-stage-root.is-light .mj-stage-chrome-rule {
  background: rgba(28, 24, 21, 0.22);
}
.mj-stage-chrome-sub {
  font-size: 9.5px;
  font-weight: 500;
  letter-spacing: 0.16em;
  color: rgba(218, 192, 148, 0.62);
}
.mj-stage-root.is-light .mj-stage-chrome-sub {
  color: rgba(92, 85, 78, 0.72);
}
/* Top minimal editorial spec strip */
.mj-stage-topbar {
  position: absolute;
  top: 12px;
  left: 14px;
  right: 14px;
  z-index: 12;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 10px;
  pointer-events: none;
}
.mj-stage-spec-pill,
.mj-stage-toolbar {
  pointer-events: auto;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  border-radius: 999px;
  max-width: 100%;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(20, 5, 10, 0.78);
  color: #f6efe6;
  font-size: 11.5px;
  line-height: 1;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.24);
}
.mj-stage-root.is-light .mj-stage-spec-pill,
.mj-stage-root.is-light .mj-stage-toolbar {
  border-color: rgba(27, 24, 22, 0.12);
  background: rgba(255, 255, 255, 0.94);
  color: #1e1b18;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.06);
}
.mj-stage-toolbar {
  padding: 4px;
  gap: 3px;
}
.mj-stage-status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #22c55e;
  box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.22);
  flex-shrink: 0;
}
.mj-stage-status-dot.busy {
  background: #f59e0b;
  box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.24);
}
.mj-stage-spec-sep {
  width: 1px;
  height: 11px;
  background: rgba(255, 255, 255, 0.18);
}
.mj-stage-root.is-light .mj-stage-spec-sep {
  background: rgba(27, 24, 22, 0.12);
}
.mj-stage-spec-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
  opacity: 0.92;
}
.mj-stage-spec-item strong {
  font-weight: 600;
  font-family: 'JetBrains Mono', 'SF Mono', Menlo, monospace;
  font-size: 11px;
}
.mj-stage-mode-group {
  display: inline-flex;
  align-items: center;
  padding: 2px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.08);
}
.mj-stage-root.is-light .mj-stage-mode-group {
  background: rgba(27, 24, 22, 0.06);
}
.mj-stage-pill-btn {
  border: none;
  background: transparent;
  color: inherit;
  font-size: 11.5px;
  font-weight: 500;
  padding: 5px 10px;
  border-radius: 999px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  opacity: 0.78;
  transition: background 0.16s ease, color 0.16s ease, opacity 0.16s ease;
  white-space: nowrap;
}
.mj-stage-pill-btn:hover {
  opacity: 1;
}
.mj-stage-pill-btn.active {
  background: #f5efe6;
  color: #1f0a10;
  font-weight: 600;
  opacity: 1;
}
.mj-stage-root.is-light .mj-stage-pill-btn.active {
  background: #1b1816;
  color: #ffffff;
}
.mj-stage-icon-btn {
  border: none;
  background: transparent;
  color: inherit;
  width: 28px;
  height: 28px;
  border-radius: 999px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  opacity: 0.8;
  transition: background 0.16s ease, opacity 0.16s ease;
}
.mj-stage-icon-btn:hover {
  opacity: 1;
  background: rgba(255, 255, 255, 0.12);
}
.mj-stage-root.is-light .mj-stage-icon-btn:hover {
  background: rgba(27, 24, 22, 0.08);
}
.mj-stage-icon-btn.active {
  opacity: 1;
  background: rgba(224, 185, 115, 0.24);
  color: #f4d69c;
}
.mj-stage-root.is-light .mj-stage-icon-btn.active {
  background: #1b1816;
  color: #ffffff;
}
/* Live 2D SVG Dimension Overlay */
.mj-dim-overlay {
  position: absolute;
  inset: 0;
  z-index: 6;
  pointer-events: none;
}
/* Split-Screen Curtain Divider */
.mj-stage-split-line {
  position: absolute;
  top: 0;
  bottom: 0;
  z-index: 9;
  width: 2px;
  transform: translateX(-1px);
  background: rgba(244, 228, 198, 0.72);
  box-shadow: 0 0 14px rgba(0, 0, 0, 0.45);
  pointer-events: none;
}
.mj-stage-root.is-light .mj-stage-split-line {
  background: rgba(28, 24, 21, 0.56);
  box-shadow: 0 0 10px rgba(0, 0, 0, 0.14);
}
.mj-stage-split-handle {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 34px;
  height: 52px;
  border-radius: 999px;
  border: 1.5px solid rgba(255, 255, 255, 0.82);
  background: rgba(24, 7, 12, 0.86);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 3px;
  color: #f6ede0;
  cursor: ew-resize;
  pointer-events: auto;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.36);
  touch-action: none;
}
.mj-stage-root.is-light .mj-stage-split-handle {
  border-color: rgba(27, 24, 22, 0.75);
  background: rgba(255, 255, 255, 0.96);
  color: #1b1816;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.14);
}
.mj-stage-split-grip {
  width: 1.5px;
  height: 16px;
  border-radius: 2px;
  background: currentColor;
  opacity: 0.7;
}
.mj-stage-split-caption {
  position: absolute;
  bottom: 72px;
  z-index: 8;
  pointer-events: none;
  padding: 6px 12px;
  border-radius: 10px;
  background: rgba(20, 5, 10, 0.78);
  border: 1px solid rgba(255, 255, 255, 0.16);
  color: #f7efe3;
}
.mj-stage-root.is-light .mj-stage-split-caption {
  background: rgba(255, 255, 255, 0.94);
  border-color: rgba(27, 24, 22, 0.12);
  color: #1c1917;
}
.mj-stage-split-caption.left { left: 32px; }
.mj-stage-split-caption.right { right: 32px; text-align: right; }
.mj-stage-split-caption strong {
  display: block;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
}
.mj-stage-split-caption span {
  display: block;
  font-size: 10.5px;
  opacity: 0.72;
  margin-top: 2px;
}
/* Bottom floating camera pill */
.mj-stage-bottom-bar {
  position: absolute;
  bottom: 18px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 12;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 4px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.18);
  background: rgba(20, 5, 10, 0.80);
  color: #f5ede2;
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.28);
}
.mj-stage-root.is-light .mj-stage-bottom-bar {
  border-color: rgba(27, 24, 22, 0.12);
  background: rgba(255, 255, 255, 0.94);
  color: #1b1816;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.08);
}
.mj-stage-cam-btn {
  border: none;
  background: transparent;
  color: inherit;
  font-size: 12px;
  font-weight: 500;
  padding: 6px 14px;
  border-radius: 999px;
  cursor: pointer;
  opacity: 0.76;
  transition: background 0.15s ease, opacity 0.15s ease, color 0.15s ease;
  white-space: nowrap;
}
.mj-stage-cam-btn:hover { opacity: 1; }
.mj-stage-cam-btn.active {
  background: #f5efe6;
  color: #1d090f;
  font-weight: 600;
  opacity: 1;
}
.mj-stage-root.is-light .mj-stage-cam-btn.active {
  background: #1b1816;
  color: #ffffff;
}
/* Building status toast & Blender CTA */
.mj-stage-building-pill {
  position: absolute;
  bottom: 66px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 12;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
  border-radius: 999px;
  background: rgba(24, 7, 12, 0.88);
  border: 1px solid rgba(224, 185, 115, 0.36);
  color: #f3d79e;
  font-size: 11.5px;
  font-weight: 500;
  pointer-events: none;
}
.mj-stage-root.is-light .mj-stage-building-pill {
  background: rgba(255, 255, 255, 0.92);
  border-color: rgba(139, 30, 47, 0.28);
  color: #8b1e2f;
}
.mj-stage-blender-btn {
  position: absolute;
  bottom: 52px;
  right: 28px;
  z-index: 11;
  border: 1px solid rgba(224, 185, 115, 0.45);
  background: linear-gradient(135deg, rgba(184, 138, 68, 0.92), rgba(140, 96, 36, 0.92));
  color: #fff;
  padding: 7px 14px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  box-shadow: 0 8px 22px rgba(0, 0, 0, 0.28);
  transition: transform 0.15s ease, filter 0.15s ease;
}
.mj-stage-blender-btn:hover {
  transform: translateY(-1px);
  filter: brightness(1.06);
}
@container (max-width: 820px) {
  .mj-stage-spec-pill .mj-stage-hide-narrow { display: none; }
}
@container (max-width: 640px) {
  .mj-stage-chrome-tl, .mj-stage-chrome-tr { top: 88px; }
  .mj-stage-chrome-tl { left: 18px; }
  .mj-stage-chrome-tr { right: 18px; }
  .mj-stage-chrome-bl { left: 18px; }
  .mj-stage-chrome-br { right: 18px; }
}
@media (max-width: 960px) {
  .mj-stage-spec-pill .mj-stage-hide-narrow { display: none; }
}
`;

export const JewelryViewport3D = React.forwardRef<ViewportHandle, JewelryViewportProps>(
  function JewelryViewport3D(
    {
      finishedGlbUrl,
      castingGlbUrl,
      viewMode,
      onViewModeChange,
      spec,
      activeSku = '',
      jobId = '',
      mainGem,
      gemstones,
      metal,
      report,
      isBuilding,
      blenderHeroUrl,
      onOpenBlenderTab,
      onStageCommitted,
    },
    ref,
  ) {
    const stageRootRef = useRef<HTMLDivElement | null>(null);
    const hostRef = useRef<HTMLDivElement | null>(null);

    const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
    const finishedSceneRef = useRef<THREE.Scene | null>(null);
    const castingSceneRef = useRef<THREE.Scene | null>(null);
    const finishedGroupRef = useRef<THREE.Group | null>(null);
    const castingGroupRef = useRef<THREE.Group | null>(null);
    const studioDarkRef = useRef<JewelryStudioRig | null>(null);
    const studioLightRef = useRef<JewelryStudioRig | null>(null);
    const studioCubeMatsRef = useRef<{ mat: THREE.ShaderMaterial; isHero: boolean }[]>([]);
    const activeMetalMatRef = useRef<THREE.Material | null>(null);
    const activeGemMatsRef = useRef<THREE.Material[]>([]);
    const activeCastingMatsRef = useRef<THREE.Material[]>([]);
    const heroDebugListRef = useRef<RayTracedGemDebugInfo[]>([]);
    const slowGpuModeRef = useRef<boolean>(false);
    const finishedCacheRef = useRef<Map<string, CachedFinishedEntry>>(new Map());
    const castingCacheRef = useRef<Map<string, CachedCastingEntry>>(new Map());
    const finishedLoadSeqRef = useRef<number>(0);
    const castingLoadSeqRef = useRef<number>(0);
    const stageThemeRef = useRef<StageTheme>('dark');

    const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
    const controlsRef = useRef<OrbitControls | null>(null);
    const camGoalRef = useRef<{ pos: THREE.Vector3; target: THREE.Vector3 } | null>(null);
    const userDraggedRef = useRef<boolean>(false);
    const isInteractingRef = useRef<boolean>(false);
    // Always start first frame in fast interactive mode (uInteractiveMode=1, 3 bounces, dpr<=1)
    // so Windows Chrome/Edge ANGLE D3D11 never stalls/TDRs on initial paint; auto-settles 260ms later!
    const interactiveQualityRef = useRef<boolean>(true);
    const settleTimerRef = useRef<number | null>(null);
    const rafIdRef = useRef<number>(0);
    const scheduleRenderRef = useRef<() => void>(() => {});
    const setInteractiveQualityRef = useRef<(interactive: boolean, targetDpr?: number) => void>(() => {});
    const scheduleSettleRef = useRef<(delayMs?: number) => void>(() => {});

    // Shared centering offset & bounds computed from finished ring so split curtain aligns pixel-exact
    const sharedCenterRef = useRef<THREE.Vector3>(new THREE.Vector3(0, 0, 0));
    const finishedRootRef = useRef<THREE.Group | null>(null);
    const castingRootRef = useRef<THREE.Group | null>(null);
    const activeFinishedUrlRef = useRef<string | null>(null);
    const lastFittedPresetRef = useRef<string>('');
    const modelBBoxRef = useRef<THREE.Box3>(
      new THREE.Box3(new THREE.Vector3(-10, -10, -10), new THREE.Vector3(10, 14, 10)),
    );

    const viewModeRef = useRef<StageViewMode>(viewMode);
    const splitRatioRef = useRef<number>(0.5);
    const autoRotateRef = useRef<boolean>(false);
    const showDimsRef = useRef<boolean>(false);
    const camPresetRef = useRef<CameraPreset>('hero');
    const reportRef = useRef<BuildReport | null>(report);
    const specRef = useRef<RingSpec | null>(spec);
    const mainGemRef = useRef<GemstoneInfo | undefined>(mainGem);
    const metalRef = useRef<MetalInfo | undefined>(metal);
    const gemstonesRef = useRef<GemstoneInfo[]>(gemstones);
    const activeSkuRef = useRef<string>(activeSku);
    const jobIdRef = useRef<string>(jobId);

    const [stageTheme, setStageTheme] = useState<StageTheme>('dark');
    const [autoRotate, setAutoRotate] = useState(false);
    const [camPreset, setCamPreset] = useState<CameraPreset>('hero');
    const [showDims, setShowDims] = useState(false);
    const [showWatermark, setShowWatermark] = useState(true);
    const [splitRatio, setSplitRatio] = useState(0.5);
    const [isFullscreen, setIsFullscreen] = useState(false);
    const [dimData, setDimData] = useState<ProjectedDimensionData | null>(null);
    const [committedMeta, setCommittedMeta] = useState<CommittedStageMeta | null>(null);
    const [isGlbLoading, setIsGlbLoading] = useState(false);
    const lastDimSigRef = useRef<string>('');
    const onStageCommittedRef = useRef(onStageCommitted);
    useEffect(() => {
      onStageCommittedRef.current = onStageCommitted;
    }, [onStageCommitted]);

    const metalFinish = ((spec as (RingSpec & V4RingSpec) | null)?.metal_finish ?? 'polished') as
      | 'polished'
      | 'satin';
    const metalFinishRef = useRef<'polished' | 'satin'>(metalFinish);

    useEffect(() => {
      viewModeRef.current = viewMode;
      scheduleRenderRef.current();
    }, [viewMode]);
    useEffect(() => {
      splitRatioRef.current = splitRatio;
      scheduleRenderRef.current();
    }, [splitRatio]);
    useEffect(() => {
      autoRotateRef.current = autoRotate;
      if (controlsRef.current) controlsRef.current.autoRotate = autoRotate;
      if (autoRotate) {
        // Use fast interactive raytracer (uInteractiveMode=1, uMaxBounces=4, capped DPR) during turntable spin
        setInteractiveQualityRef.current(true, Math.min(window.devicePixelRatio || 1, 1.25));
      } else {
        scheduleSettleRef.current(100);
      }
      scheduleRenderRef.current();
    }, [autoRotate]);
    useEffect(() => {
      showDimsRef.current = showDims;
      scheduleRenderRef.current();
    }, [showDims]);
    useEffect(() => {
      camPresetRef.current = camPreset;
    }, [camPreset]);
    useEffect(() => {
      reportRef.current = report;
    }, [report]);
    useEffect(() => {
      specRef.current = spec;
    }, [spec]);
    useEffect(() => {
      mainGemRef.current = mainGem;
    }, [mainGem]);
    useEffect(() => {
      metalRef.current = metal;
    }, [metal]);
    useEffect(() => {
      gemstonesRef.current = gemstones;
    }, [gemstones]);
    useEffect(() => {
      activeSkuRef.current = activeSku;
    }, [activeSku]);
    useEffect(() => {
      jobIdRef.current = jobId;
    }, [jobId]);
    useEffect(() => {
      metalFinishRef.current = metalFinish;
    }, [metalFinish]);

    // Track document fullscreen status
    useEffect(() => {
      const onFs = () => setIsFullscreen(document.fullscreenElement === stageRootRef.current);
      document.addEventListener('fullscreenchange', onFs);
      return () => document.removeEventListener('fullscreenchange', onFs);
    }, []);

    // Lazy studio rig getter: studioDark builds on mount; studioLight builds on first light-view switch
    const ensureStudioRig = useCallback((theme: StageTheme): JewelryStudioRig | null => {
      if (theme === 'dark') {
        if (!studioDarkRef.current && rendererRef.current) {
          studioDarkRef.current = buildJewelryStudioRig(rendererRef.current, 'dark');
        }
        return studioDarkRef.current;
      }
      if (!studioLightRef.current && rendererRef.current) {
        studioLightRef.current = buildJewelryStudioRig(rendererRef.current, 'light');
      }
      return studioLightRef.current;
    }, []);

    // Switch High-Contrast Black-Flag HDR Studio CubeMap + PMREM smoothly with dark/light theme
    useEffect(() => {
      stageThemeRef.current = stageTheme;
      const rig = ensureStudioRig(stageTheme);
      if (rig && finishedSceneRef.current && castingSceneRef.current) {
        finishedSceneRef.current.environment = rig.pmremEnv;
        castingSceneRef.current.environment = rig.pmremEnv;
        for (const item of studioCubeMatsRef.current) {
          if (item.mat.uniforms?.uStudioCubeMap) {
            item.mat.uniforms.uStudioCubeMap.value = item.isHero ? rig.gemCubeMap : rig.meleeCubeMap;
          }
        }
        const dbg = (window as unknown as Record<string, unknown>).__MEETJEWELRY_OPTICS__ as
          | Record<string, unknown>
          | undefined;
        if (dbg) dbg.envMode = stageTheme;
        scheduleRenderRef.current();
      }
    }, [stageTheme, ensureStudioRig]);

    // Display metadata strictly bound to the COMMITTED 3D canvas GLB + instant appearance hot-swaps
    const displayMainGem = mainGem ?? committedMeta?.mainGem;
    const displayMetal = metal ?? committedMeta?.metal;
    const displayReport = committedMeta?.report ?? report;
    const displaySku = committedMeta?.sku || activeSku || report?.sku_code || '';

    const metalCode = useMemo(() => getMetalCode(displayMetal), [displayMetal]);
    const metalShort = useMemo(() => getMetalShortName(displayMetal, displayReport), [displayMetal, displayReport]);
    const watermarkWord = useMemo(
      () => getWatermarkWord(displayMainGem, stageTheme === 'light'),
      [displayMainGem, stageTheme],
    );
    const cutLabel = useMemo(() => {
      const raw = committedMeta?.cut || spec?.main_stone.cut || 'cushion';
      return raw.replace(/_/g, ' ').toUpperCase();
    }, [committedMeta, spec]);
    const sizeLabel = useMemo(() => {
      const cw = committedMeta?.widthMm ?? 0;
      const cl = committedMeta?.lengthMm ?? 0;
      const sw = spec?.main_stone.width_x_mm ?? 0;
      const sl = spec?.main_stone.length_y_mm ?? 0;
      const w = Number.isFinite(cw) && cw > 0.1 ? cw : Number.isFinite(sw) && sw > 0.1 ? sw : 0;
      const l = Number.isFinite(cl) && cl > 0.1 ? cl : Number.isFinite(sl) && sl > 0.1 ? sl : 0;
      if (w <= 0.1 || l <= 0.1) return 'SYNCING…';
      const fmt = (v: number) => (Math.abs(v - Math.round(v)) < 0.05 ? String(Math.round(v)) : v.toFixed(1));
      return `${fmt(w)} × ${fmt(l)} MM`;
    }, [committedMeta, spec]);

    // Watermark automatically hides in technical/comparison/ortho/dimension views to avoid clutter
    const watermarkVisible =
      showWatermark && camPreset === 'hero' && viewMode === 'finished' && !showDims;

    // Helper: render current view (including split scissor curtain when active)
    const renderFrame = useCallback(
      (renderer: THREE.WebGLRenderer, camera: THREE.PerspectiveCamera) => {
        const fScene = finishedSceneRef.current;
        const cScene = castingSceneRef.current;
        if (!fScene || !cScene) return;

        const size = new THREE.Vector2();
        renderer.getSize(size);
        const w = Math.max(1, size.x);
        const h = Math.max(1, size.y);
        const mode = viewModeRef.current;

        if (mode === 'split') {
          const splitX = Math.max(1, Math.min(w - 1, Math.round(w * splitRatioRef.current)));
          renderer.setScissorTest(false);
          renderer.setViewport(0, 0, w, h);
          renderer.clear(true, true, true);
          renderer.setScissorTest(true);

          // Left half: finished ring
          renderer.setViewport(0, 0, w, h);
          renderer.setScissor(0, 0, splitX, h);
          renderer.clearDepth();
          renderer.render(fScene, camera);

          // Right half: casting master ring
          renderer.setViewport(0, 0, w, h);
          renderer.setScissor(splitX, 0, w - splitX, h);
          renderer.clearDepth();
          renderer.render(cScene, camera);

          renderer.setScissorTest(false);
        } else {
          renderer.setScissorTest(false);
          renderer.setViewport(0, 0, w, h);
          renderer.clear(true, true, true);
          renderer.render(mode === 'casting' ? cScene : fScene, camera);
        }
      },
      [],
    );

    // Imperative snapshot & 2400px editorial product photo capture (always forced to full 7-band static quality!)
    useImperativeHandle(
      ref,
      () => ({
        captureSnapshot: () => {
          const r = rendererRef.current;
          const c = cameraRef.current;
          if (!r || !c) return '';
          const wasInteractive = interactiveQualityRef.current;
          if (wasInteractive) {
            setInteractiveQualityRef.current(false, Math.min(window.devicePixelRatio || 1, 2));
          }
          renderFrame(r, c);
          const url = r.domElement.toDataURL('image/png');
          if (wasInteractive && autoRotateRef.current) {
            setInteractiveQualityRef.current(true, Math.min(window.devicePixelRatio || 1, 1.25));
          }
          return url;
        },
        captureHighResPhoto: (longEdgePx = 2400) => {
          const r = rendererRef.current;
          const c = cameraRef.current;
          const host = hostRef.current;
          if (!r || !c || !host) return '';

          const prevW = host.clientWidth || 1200;
          const prevH = host.clientHeight || 900;
          const prevPR = r.getPixelRatio();
          const prevAspect = c.aspect;
          const wasInteractive = interactiveQualityRef.current;

          const targetW = Math.max(1200, Math.round(longEdgePx));
          const targetH = Math.round((targetW * 3) / 4); // 4:3 luxury poster aspect

          try {
            if (wasInteractive) setInteractiveQualityRef.current(false, 1);
            r.setPixelRatio(1);
            r.setSize(targetW, targetH, false);
            c.aspect = targetW / targetH;
            c.updateProjectionMatrix();
            renderFrame(r, c);

            return renderEditorialPoster({
              webglCanvas: r.domElement,
              theme: stageTheme,
              longEdgePx: targetW,
              gemNameEn: displayMainGem?.name_en || 'RED-PINK SPINEL',
              watermarkText: getWatermarkWord(displayMainGem, stageTheme === 'light'),
              metalCode,
              metalNameEn: displayMetal?.name_en || 'PLATINUM',
              cutLabel,
              sizeLabel,
              isCastingMode: viewMode === 'casting',
            });
          } finally {
            r.setPixelRatio(prevPR);
            r.setSize(prevW, prevH, true);
            c.aspect = prevAspect;
            c.updateProjectionMatrix();
            if (wasInteractive && autoRotateRef.current) {
              setInteractiveQualityRef.current(true, prevPR);
            }
            renderFrame(r, c);
          }
        },
      }),
      [renderFrame, stageTheme, displayMainGem, displayMetal, metalCode, cutLabel, sizeLabel, viewMode],
    );

    // Helper: project exact CAD elevations through active Three.js camera for DimensionOverlay2D
    const updateProjectedDims = useCallback((force = false) => {
      if (!showDimsRef.current) return;
      const host = hostRef.current;
      const cam = cameraRef.current;
      if (!host || !cam) return;
      const w = host.clientWidth;
      const h = host.clientHeight;
      if (w < 120 || h < 120) return;

      const rep = reportRef.current;
      const sp = specRef.current;
      const summary = rep?.summary;
      const levels = (summary as (typeof summary & V4ReportSummary) | undefined)?.elevation_levels_mm;

      const innerDiam = summary?.inner_diameter_mm ?? 16.84;
      const innerR = innerDiam * 0.5;
      const bottomThick = summary?.bottom_thickness_mm ?? sp?.shank.bottom_thickness_mm ?? 1.5;
      const topHeight =
        summary?.top_height_mm ?? (sp ? sp.main_stone.elevation_mm + sp.main_stone.depth_mm * 0.35 : 7.1);

      const mainTableMm = levels?.main_table ?? topHeight;
      const metalRimMm = levels?.metal_rim ?? Math.max(0.5, topHeight - 1.35);
      const innerHaloEnabled = sp?.halos?.[0]?.enabled ?? false;
      const outerHaloEnabled = sp?.halos?.[1]?.enabled ?? false;
      const innerHaloTableMm =
        typeof levels?.inner_halo_table === 'number'
          ? levels.inner_halo_table
          : innerHaloEnabled
            ? Math.max(0.2, topHeight - (sp?.halos?.[0]?.z_drop_mm ?? 0.65) - 0.55)
            : null;
      const outerHaloTableMm =
        typeof levels?.outer_halo_table === 'number'
          ? levels.outer_halo_table
          : outerHaloEnabled
            ? Math.max(0.2, topHeight - (sp?.halos?.[1]?.z_drop_mm ?? 1.45) - 0.55)
            : null;
      const culetOffsetMm =
        typeof levels?.culet_offset === 'number'
          ? levels.culet_offset
          : sp
            ? sp.main_stone.elevation_mm - sp.main_stone.depth_mm * 0.65
            : 1.05;

      const center = sharedCenterRef.current;
      const projectPt = (x: number, cadZ: number, y = 0) => {
        const v = new THREE.Vector3(x - center.x, cadZ - center.y, -y - center.z);
        v.project(cam);
        return {
          x: (v.x * 0.5 + 0.5) * w,
          y: (-v.y * 0.5 + 0.5) * h,
        };
      };

      const bbox = modelBBoxRef.current;
      const minXPt = new THREE.Vector3(bbox.min.x, bbox.getCenter(new THREE.Vector3()).y, 0).project(cam);
      const maxXPt = new THREE.Vector3(bbox.max.x, bbox.getCenter(new THREE.Vector3()).y, 0).project(cam);

      const boreCenter = projectPt(0, 0);
      const boreTop = projectPt(0, innerR);
      const boreBottom = projectPt(0, -innerR);
      const outerBottom = projectPt(0, -(innerR + bottomThick));
      const topPeak = projectPt(0, innerR + Math.max(topHeight, mainTableMm));
      const mainTable = projectPt(0, innerR + mainTableMm);
      const metalRim = projectPt(0, innerR + metalRimMm);
      const innerHaloTable = innerHaloTableMm !== null ? projectPt(0, innerR + innerHaloTableMm) : null;
      const outerHaloTable = outerHaloTableMm !== null ? projectPt(0, innerR + outerHaloTableMm) : null;
      const culet = projectPt(0, innerR + culetOffsetMm);

      const rxMin = Math.min((minXPt.x * 0.5 + 0.5) * w, (maxXPt.x * 0.5 + 0.5) * w);
      const rxMax = Math.max((minXPt.x * 0.5 + 0.5) * w, (maxXPt.x * 0.5 + 0.5) * w);

      const next: ProjectedDimensionData = {
        width: w,
        height: h,
        centerX: boreCenter.x,
        ringMinX: rxMin,
        ringMaxX: rxMax,
        boreCenterY: boreCenter.y,
        boreTopY: boreTop.y,
        boreBottomY: boreBottom.y,
        outerBottomY: outerBottom.y,
        topPeakY: topPeak.y,
        mainTableY: mainTable.y,
        metalRimY: metalRim.y,
        innerHaloTableY: innerHaloTable ? innerHaloTable.y : null,
        outerHaloTableY: outerHaloTable ? outerHaloTable.y : null,
        culetY: culet.y,
        topHeightMm: topHeight,
        bottomThicknessMm: bottomThick,
        innerDiameterMm: innerDiam,
        mainTableMm,
        metalRimMm,
        innerHaloTableMm,
        outerHaloTableMm,
        culetOffsetMm,
      };

      const sig = `${Math.round(next.width)}:${Math.round(next.height)}:${next.centerX.toFixed(1)}:${next.boreTopY.toFixed(1)}:${next.topPeakY.toFixed(1)}:${next.outerBottomY.toFixed(1)}:${next.ringMinX.toFixed(1)}:${next.topHeightMm.toFixed(2)}:${next.bottomThicknessMm.toFixed(2)}:${next.innerDiameterMm.toFixed(2)}`;
      if (force || sig !== lastDimSigRef.current) {
        lastDimSigRef.current = sig;
        setDimData(next);
      }
    }, []);

    // Force dim recompute when specs/report/visibility change
    useEffect(() => {
      if (showDims) {
        requestAnimationFrame(() => updateProjectedDims(true));
      }
    }, [showDims, report, spec, updateProjectedDims]);

    /**
     * Lightweight metadata publisher (ZERO GPU / shader work when only SKU, jobId, report, or name changes!).
     */
    const publishCommittedMeta = useCallback((loadSeq: number, glbUrl: string) => {
      const curSpec = specRef.current;
      const curMainGem = mainGemRef.current;
      const curMetal = metalRef.current;
      const curFinish = metalFinishRef.current;
      const heroDebugList = heroDebugListRef.current;
      const primaryHero = heroDebugList[0];

      const resolvedW =
        curSpec && Number.isFinite(curSpec.main_stone.width_x_mm) && curSpec.main_stone.width_x_mm > 0.1
          ? curSpec.main_stone.width_x_mm
          : primaryHero?.gemSizeMm?.[0] || 0;
      const resolvedL =
        curSpec && Number.isFinite(curSpec.main_stone.length_y_mm) && curSpec.main_stone.length_y_mm > 0.1
          ? curSpec.main_stone.length_y_mm
          : primaryHero?.gemSizeMm?.[1] || 0;
      const resolvedD =
        curSpec && Number.isFinite(curSpec.main_stone.depth_mm) && curSpec.main_stone.depth_mm > 0.1
          ? curSpec.main_stone.depth_mm
          : primaryHero?.gemSizeMm?.[2] || 0;

      const resolvedSku = activeSkuRef.current || reportRef.current?.sku_code || '';
      const nextMeta: CommittedStageMeta = {
        sku: resolvedSku,
        jobId: jobIdRef.current,
        presetId: curSpec?.preset_id || '',
        nameZh: curSpec?.name_zh || reportRef.current?.name_zh || '',
        cut: curSpec?.main_stone.cut || 'cushion',
        widthMm: resolvedW,
        lengthMm: resolvedL,
        depthMm: resolvedD,
        mainGem: curMainGem,
        metal: curMetal,
        report: reportRef.current,
      };
      setCommittedMeta((prev) => {
        if (
          prev &&
          prev.sku === nextMeta.sku &&
          prev.jobId === nextMeta.jobId &&
          prev.presetId === nextMeta.presetId &&
          prev.nameZh === nextMeta.nameZh &&
          prev.cut === nextMeta.cut &&
          prev.widthMm === nextMeta.widthMm &&
          prev.lengthMm === nextMeta.lengthMm &&
          prev.depthMm === nextMeta.depthMm &&
          prev.mainGem === nextMeta.mainGem &&
          prev.metal === nextMeta.metal &&
          prev.report === nextMeta.report
        ) {
          return prev;
        }
        return nextMeta;
      });
      onStageCommittedRef.current?.(nextMeta);

      (window as unknown as Record<string, unknown>).__MEETJEWELRY_OPTICS__ = {
        sku: resolvedSku,
        jobId: jobIdRef.current,
        glbUrl,
        loadSeq,
        presetId: curSpec?.preset_id || '',
        cut: nextMeta.cut,
        mainStoneMm: [resolvedW, resolvedL, resolvedD],
        gemId: curMainGem?.id || '',
        metalId: curMetal?.id || '',
        metalFinish: curFinish,
        envMode: stageThemeRef.current,
        studioBlackFlag: true,
        gemBlackFlagCubeMap: true,
        metalLightTentPmrem: true,
        heroStones: heroDebugList,
      };
    }, []);

    /**
     * Metal-only hot-swap: updates precious metal PBR without touching or recompiling any gemstone shaders!
     */
    const applyMetalMaterialOnly = useCallback((root: THREE.Group) => {
      const prevMetal = activeMetalMatRef.current;
      const nextMetal = createPreciousMetalMaterial(metalRef.current, false, metalFinishRef.current);
      root.traverse((obj) => {
        if (!(obj instanceof THREE.Mesh)) return;
        if (obj.userData.__role === 'metal') {
          obj.material = nextMetal;
          obj.renderOrder = 0;
        }
      });
      activeMetalMatRef.current = nextMetal;
      if (prevMetal && prevMetal !== nextMetal) {
        prevMetal.dispose();
      }
      scheduleRenderRef.current();
    }, []);

    /**
     * In-place optical material assignment for the currently attached finished root.
     * Creates and binds new ShaderMaterials BEFORE disposing old ones so Three.js WebGLPrograms
     * refcount never drops to 0 (prevents Windows ANGLE D3D11 `fxc.exe` shader re-compilation!).
     */
    const applyFinishedMaterials = useCallback(
      (root: THREE.Group, loadSeq: number, glbUrl: string) => {
        const activeRig = ensureStudioRig(stageThemeRef.current);
        if (!activeRig) return;

        const prevMetalMat = activeMetalMatRef.current;
        const prevGemMats = activeGemMatsRef.current;
        const nextGemMats: THREE.Material[] = [];
        const nextCubeMats: { mat: THREE.ShaderMaterial; isHero: boolean }[] = [];

        const curMetal = metalRef.current;
        const curFinish = metalFinishRef.current;
        const curMainGem = mainGemRef.current;
        const curGemstones = gemstonesRef.current;
        const curSpec = specRef.current;

        const findGemByNode = (nodeName: string): GemstoneInfo => {
          const lower = nodeName.toLowerCase();
          let best: GemstoneInfo | undefined;
          for (const g of curGemstones) {
            if (lower.endsWith('_' + g.id) || lower.endsWith(g.id)) {
              if (!best || g.id.length > best.id.length) best = g;
            }
          }
          if (best) return best;
          if ((lower.includes('main') || lower.includes('cluster')) && curMainGem) return curMainGem;
          return curGemstones.find((g) => g.id === 'diamond') || curMainGem || DEFAULT_FALLBACK_DIAMOND;
        };

        const metalMat = createPreciousMetalMaterial(curMetal, false, curFinish);
        const heroDebugList: RayTracedGemDebugInfo[] = [];

        root.traverse((obj) => {
          if (!(obj instanceof THREE.Mesh)) return;
          const role = obj.userData.__role as 'metal' | 'hero_main' | 'hero_cluster' | 'melee' | undefined;
          const nodeName = (obj.userData.__nodeName as string) || obj.name.toLowerCase();

          if (role === 'metal') {
            obj.material = metalMat;
            obj.renderOrder = 0;
            return;
          }

          if ((role === 'hero_main' || role === 'hero_cluster') && obj.geometry) {
            let gemInfo: GemstoneInfo;
            if (role === 'hero_main' && curMainGem) {
              gemInfo = curMainGem;
            } else if (role === 'hero_cluster' && curSpec?.main_stone.cluster_side_gem_id) {
              gemInfo =
                curGemstones.find((g) => g.id === curSpec.main_stone.cluster_side_gem_id) ||
                findGemByNode(nodeName);
            } else {
              gemInfo = findGemByNode(nodeName);
            }

            let extracted = obj.userData.__extractedPlanes as ExtractedConvexPlanes | undefined;
            if (!extracted) {
              extracted = extractConvexPlanesFromGeometry(obj.geometry);
              obj.userData.__extractedPlanes = extracted;
            }

            const specialKind = getSpecialGemShaderKind(gemInfo);
            let mat: THREE.ShaderMaterial;
            let debugInfo: RayTracedGemDebugInfo;
            let useHeroBlackFlag = true;

            if (specialKind === 'opal') {
              const res = createOpalMaterial(gemInfo, activeRig.meleeCubeMap, extracted);
              mat = res.material;
              debugInfo = res.debugInfo;
              useHeroBlackFlag = false;
            } else if (specialKind === 'adularescence') {
              const res = createAdularescenceMaterial(gemInfo, activeRig.meleeCubeMap, extracted);
              mat = res.material;
              debugInfo = res.debugInfo;
              useHeroBlackFlag = false;
            } else {
              const res = createRayTracedGemMaterial(gemInfo, extracted, activeRig.gemCubeMap);
              mat = res.material;
              debugInfo = res.debugInfo;
              useHeroBlackFlag = true;
            }

            // Respect active interactive quality mode (3 bounces interactive vs 7/5 bounces static)
            const staticBounces = slowGpuModeRef.current ? 5 : 7;
            if (mat.uniforms?.uInteractiveMode) {
              mat.uniforms.uInteractiveMode.value = interactiveQualityRef.current ? 1.0 : 0.0;
            }
            if (mat.uniforms?.uMaxBounces) {
              mat.uniforms.uMaxBounces.value = interactiveQualityRef.current ? 3 : staticBounces;
            }

            obj.material = mat;
            obj.renderOrder = 2;
            bindRayTracedGemTransform(obj, mat);
            nextGemMats.push(mat);
            nextCubeMats.push({ mat, isHero: useHeroBlackFlag });
            heroDebugList.push(debugInfo);
            return;
          }

          // Seated Halo Melee, Tapered Baguettes & Shank Pavé
          const gemInfo = findGemByNode(nodeName);
          const isStep = Boolean(obj.userData.__isStep);
          const meleeMat = createMeleeGemMaterial(gemInfo, activeRig.meleeCubeMap, {
            stepCut: isStep,
            pathMm: isStep ? 3.2 : 2.3,
          });
          obj.material = meleeMat;
          obj.renderOrder = 1;
          nextGemMats.push(meleeMat);
          nextCubeMats.push({ mat: meleeMat, isHero: false });
        });

        activeMetalMatRef.current = metalMat;
        activeGemMatsRef.current = nextGemMats;
        studioCubeMatsRef.current = nextCubeMats;
        heroDebugListRef.current = heroDebugList;

        // Defer old material disposal by one macrotask AFTER new materials are rendered so Three.js
        // WebGLPrograms keeps the compiled D3D11 shader program warm (zero fxc.exe recompile!).
        window.setTimeout(() => {
          if (prevMetalMat && prevMetalMat !== activeMetalMatRef.current) {
            prevMetalMat.dispose();
          }
          if (prevGemMats.length > 0 && prevGemMats !== activeGemMatsRef.current) {
            disposeMaterialSet(prevGemMats);
          }
        }, 50);

        publishCommittedMeta(loadSeq, glbUrl);
        scheduleRenderRef.current();
      },
      [ensureStudioRig, publishCommittedMeta],
    );

    const applyCastingMaterials = useCallback((root: THREE.Group) => {
      disposeMaterialSet(activeCastingMatsRef.current);
      activeCastingMatsRef.current = [];
      const castingMat = createPreciousMetalMaterial(metalRef.current, true, 'satin');
      activeCastingMatsRef.current.push(castingMat);
      root.traverse((obj) => {
        if (!(obj instanceof THREE.Mesh)) return;
        obj.material = castingMat;
        obj.renderOrder = 0;
      });
      scheduleRenderRef.current();
    }, []);

    // Initialize Three.js dual scenes (finished + casting) with demand rendering & adaptive DPR
    useEffect(() => {
      const host = hostRef.current;
      if (!host) return;

      const makeSceneWithLights = () => {
        const s = new THREE.Scene();
        const key = new THREE.DirectionalLight('#fffdf9', 1.25);
        key.position.set(-20, 32, 24);
        s.add(key);

        const rim = new THREE.DirectionalLight('#ffffff', 1.05);
        rim.position.set(18, 22, -26);
        s.add(rim);

        const fill = new THREE.DirectionalLight('#f8f2e8', 0.45);
        fill.position.set(0, -18, 20);
        s.add(fill);

        const g = new THREE.Group();
        s.add(g);
        return { scene: s, group: g };
      };

      const finished = makeSceneWithLights();
      const casting = makeSceneWithLights();
      finishedSceneRef.current = finished.scene;
      finishedGroupRef.current = finished.group;
      castingSceneRef.current = casting.scene;
      castingGroupRef.current = casting.group;

      const w0 = Math.max(1, host.clientWidth);
      const h0 = Math.max(1, host.clientHeight);
      const camera = new THREE.PerspectiveCamera(29, w0 / h0, 0.1, 500);
      const heroGoal = getCameraGoal('hero', null, w0 / h0);
      camera.position.copy(heroGoal.pos);
      cameraRef.current = camera;

      const renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        preserveDrawingBuffer: false,
        powerPreference: 'high-performance',
      });
      // Cap static DPR at 1.5 (cuts 4K/2x fragment cost by 44% with razor-sharp retina clarity & anti-TDR safety)
      const fullDpr = () => Math.min(window.devicePixelRatio || 1, slowGpuModeRef.current ? 1.0 : 1.5);
      const dragDpr = () => Math.min(window.devicePixelRatio || 1, 1.0);
      const spinDpr = () => Math.min(window.devicePixelRatio || 1, 1.15);
      renderer.setPixelRatio(dragDpr());
      renderer.setSize(w0, h0);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.06;
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.setClearColor(0x000000, 0);
      renderer.autoClear = false;
      host.innerHTML = '';
      host.appendChild(renderer.domElement);
      rendererRef.current = renderer;

      // Only build dark studio rig synchronously on mount; light rig builds lazily on demand!
      const initRig = ensureStudioRig(stageThemeRef.current);
      if (initRig) {
        finished.scene.environment = initRig.pmremEnv;
        casting.scene.environment = initRig.pmremEnv;
      }

      const controls = new OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      controls.dampingFactor = 0.095;
      controls.autoRotate = autoRotateRef.current;
      controls.autoRotateSpeed = 1.05;
      controls.minDistance = 15;
      controls.maxDistance = 95;
      controls.target.copy(heroGoal.target);
      controlsRef.current = controls;

      const prevCamPos = camera.position.clone();
      const prevTarget = controls.target.clone();
      let mounted = true;
      let inTick = false;
      let frameCount = 0;
      let avgFrameMs = 16.6;
      let lastTickTs = 0;
      let lastPerfAttrTs = 0;

      const setInteractiveQuality = (interactive: boolean, targetDpr?: number) => {
        if (settleTimerRef.current !== null && interactive) {
          window.clearTimeout(settleTimerRef.current);
          settleTimerRef.current = null;
        }
        interactiveQualityRef.current = interactive;
        const staticBounces = slowGpuModeRef.current ? 5 : 7;
        for (const item of studioCubeMatsRef.current) {
          const u = item.mat.uniforms;
          if (u?.uInteractiveMode) u.uInteractiveMode.value = interactive ? 1.0 : 0.0;
          if (u?.uMaxBounces) u.uMaxBounces.value = interactive ? 3 : staticBounces;
        }
        const desiredDpr = targetDpr ?? (interactive ? dragDpr() : fullDpr());
        if (Math.abs(renderer.getPixelRatio() - desiredDpr) > 0.04) {
          renderer.setPixelRatio(desiredDpr);
        }
      };
      setInteractiveQualityRef.current = setInteractiveQuality;

      const scheduleRender = () => {
        if (!mounted || inTick) return;
        if (!rafIdRef.current) {
          rafIdRef.current = requestAnimationFrame(tick);
        }
      };
      scheduleRenderRef.current = scheduleRender;

      const scheduleSettle = (delayMs = 150) => {
        if (settleTimerRef.current !== null) {
          window.clearTimeout(settleTimerRef.current);
        }
        settleTimerRef.current = window.setTimeout(() => {
          settleTimerRef.current = null;
          if (!mounted) return;
          if (isInteractingRef.current || autoRotateRef.current || camGoalRef.current) return;
          // Render ONE cinema-grade 7-band spectral + 5-band DR settle frame at full DPR, then idle at 0% GPU!
          setInteractiveQuality(false, fullDpr());
          scheduleRender();
        }, delayMs);
      };
      scheduleSettleRef.current = scheduleSettle;

      const tick = (nowTs: number) => {
        rafIdRef.current = 0;
        if (!mounted) return;

        let needsNext = false;
        inTick = true;
        try {
          // Smooth camera preset glide (runs in fast interactive shader mode for locked 60fps!)
          const goal = camGoalRef.current;
          if (goal) {
            if (!interactiveQualityRef.current) {
              setInteractiveQuality(true, spinDpr());
            }
            camera.position.lerp(goal.pos, 0.18);
            controls.target.lerp(goal.target, 0.18);
            if (
              camera.position.distanceTo(goal.pos) < 0.08 &&
              controls.target.distanceTo(goal.target) < 0.05
            ) {
              camera.position.copy(goal.pos);
              controls.target.copy(goal.target);
              camGoalRef.current = null;
              if (!autoRotateRef.current && !isInteractingRef.current) {
                scheduleSettle(100);
              }
            } else {
              needsNext = true;
            }
          }

          prevCamPos.copy(camera.position);
          prevTarget.copy(controls.target);
          controls.update();

          const camMoved =
            camera.position.distanceToSquared(prevCamPos) > 1e-6 ||
            controls.target.distanceToSquared(prevTarget) > 1e-6;

          if (autoRotateRef.current) {
            if (!interactiveQualityRef.current) {
              setInteractiveQuality(true, spinDpr());
            }
            needsNext = true;
          } else if (isInteractingRef.current || camMoved) {
            if (!interactiveQualityRef.current) {
              setInteractiveQuality(true, dragDpr());
            }
            needsNext = true;
          } else if (interactiveQualityRef.current && settleTimerRef.current === null && !goal) {
            scheduleSettle(140);
          }

          const tDraw0 = performance.now();
          renderFrame(renderer, camera);
          const drawMs = performance.now() - tDraw0;

          // Anti-TDR safety circuit breaker: if a non-compile static settle frame exceeds 600 ms,
          // cap future settle frames to 5 bounces @ 1.0x DPR so slow/integrated GPUs never stall Windows!
          if (!interactiveQualityRef.current && frameCount > 2 && drawMs > 600) {
            slowGpuModeRef.current = true;
          }

          frameCount += 1;
          if (lastTickTs > 0) {
            const dt = nowTs - lastTickTs;
            if (dt > 0 && dt < 500) {
              avgFrameMs = avgFrameMs * 0.85 + dt * 0.15;
            }
          }
          lastTickTs = needsNext ? nowTs : 0;

          const perfSnapshot = {
            fps: Number((1000 / Math.max(1, avgFrameMs)).toFixed(1)),
            avgFrameMs: Number(avgFrameMs.toFixed(2)),
            lastDrawMs: Number(drawMs.toFixed(2)),
            interactiveMode: interactiveQualityRef.current,
            maxBounces: interactiveQualityRef.current ? 3 : (slowGpuModeRef.current ? 5 : 7),
            dpr: Number(renderer.getPixelRatio().toFixed(2)),
            autoRotate: autoRotateRef.current,
            frameCount,
          };
          (window as unknown as Record<string, unknown>).__MEETJEWELRY_PERF__ = perfSnapshot;
          if (!needsNext || nowTs - lastPerfAttrTs > 250) {
            lastPerfAttrTs = nowTs;
            stageRootRef.current?.setAttribute('data-perf', JSON.stringify(perfSnapshot));
          }

          if (showDimsRef.current) {
            updateProjectedDims(false);
          }
        } finally {
          inTick = false;
        }

        if (needsNext && mounted && !rafIdRef.current) {
          rafIdRef.current = requestAnimationFrame(tick);
        }
      };

      const onWheel = () => {
        setInteractiveQuality(true, dragDpr());
        scheduleRender();
        if (!autoRotateRef.current && !isInteractingRef.current) {
          scheduleSettle(180);
        }
      };
      const onContextLost = (e: Event) => {
        e.preventDefault();
        slowGpuModeRef.current = true;
        if (rafIdRef.current) {
          cancelAnimationFrame(rafIdRef.current);
          rafIdRef.current = 0;
        }
      };
      const onContextRestored = () => {
        setInteractiveQuality(true, 1.0);
        scheduleRender();
        scheduleSettle(300);
      };
      renderer.domElement.addEventListener('wheel', onWheel, { passive: true });
      renderer.domElement.addEventListener('webglcontextlost', onContextLost, false);
      renderer.domElement.addEventListener('webglcontextrestored', onContextRestored, false);

      controls.addEventListener('start', () => {
        camGoalRef.current = null;
        userDraggedRef.current = true;
        isInteractingRef.current = true;
        // Instant 25x faster fragment shader + adaptive DPR during orbit drag -> silky 60fps!
        setInteractiveQuality(true, dragDpr());
        scheduleRender();
      });
      controls.addEventListener('change', () => {
        scheduleRender();
      });
      controls.addEventListener('end', () => {
        isInteractingRef.current = false;
        if (autoRotateRef.current) {
          setInteractiveQuality(true, spinDpr());
        } else {
          scheduleSettle(150);
        }
        scheduleRender();
      });

      scheduleRender();

      const ro = new ResizeObserver(() => {
        if (!host) return;
        const w = host.clientWidth;
        const h = host.clientHeight;
        if (w > 0 && h > 0) {
          camera.aspect = w / h;
          camera.updateProjectionMatrix();
          renderer.setPixelRatio(
            isInteractingRef.current ? dragDpr() : autoRotateRef.current ? spinDpr() : fullDpr(),
          );
          renderer.setSize(w, h);
          if (showDimsRef.current) updateProjectedDims(true);
          scheduleRender();
        }
      });
      ro.observe(host);

      return () => {
        mounted = false;
        if (rafIdRef.current) cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = 0;
        if (settleTimerRef.current !== null) {
          window.clearTimeout(settleTimerRef.current);
          settleTimerRef.current = null;
        }
        renderer.domElement.removeEventListener('wheel', onWheel);
        renderer.domElement.removeEventListener('webglcontextlost', onContextLost);
        renderer.domElement.removeEventListener('webglcontextrestored', onContextRestored);
        ro.disconnect();
        studioCubeMatsRef.current = [];
        activeMetalMatRef.current?.dispose();
        activeMetalMatRef.current = null;
        disposeMaterialSet(activeGemMatsRef.current);
        disposeMaterialSet(activeCastingMatsRef.current);
        activeGemMatsRef.current = [];
        activeCastingMatsRef.current = [];
        for (const entry of finishedCacheRef.current.values()) {
          disposeObjectTree(entry.root, false);
        }
        finishedCacheRef.current.clear();
        for (const entry of castingCacheRef.current.values()) {
          disposeObjectTree(entry.root, false);
        }
        castingCacheRef.current.clear();
        studioDarkRef.current?.dispose();
        studioDarkRef.current = null;
        studioLightRef.current?.dispose();
        studioLightRef.current = null;
        controls.dispose();
        renderer.dispose();
      };
    }, [ensureStudioRig, renderFrame, updateProjectedDims]);

    // 1. Load & cache finished GLB geometry ONLY when `finishedGlbUrl` changes!
    useEffect(() => {
      if (!finishedGlbUrl || !finishedGroupRef.current) return;
      const group = finishedGroupRef.current;
      const loadSeq = ++finishedLoadSeqRef.current;
      let cancelled = false;

      const mountFinishedEntry = (entry: CachedFinishedEntry) => {
        // Detach previous root WITHOUT disposing cached geometries
        while (group.children.length > 0) {
          group.remove(group.children[0]);
        }

        sharedCenterRef.current.copy(entry.center);
        modelBBoxRef.current.copy(entry.bbox);
        finishedRootRef.current = entry.root;
        activeFinishedUrlRef.current = entry.url;

        // Keep casting ring aligned to exact same centering offset for pixel-accurate split curtain
        if (castingRootRef.current) {
          castingRootRef.current.position.set(0, 0, 0).sub(entry.center);
        }

        group.add(entry.root);
        // Paint first frame in fast interactive mode (3 bounces @ 1x DPR) so D3D11 never stalls on load,
        // then smoothly upgrade to full 7-band static settle 260ms later!
        setInteractiveQualityRef.current(true, Math.min(window.devicePixelRatio || 1, 1.0));
        applyFinishedMaterials(entry.root, loadSeq, entry.url);
        setIsGlbLoading(false);

        // Auto-fit camera framing cleanly when switching to a different preset
        const curPresetId = specRef.current?.preset_id || entry.url;
        if (curPresetId !== lastFittedPresetRef.current) {
          const isInitialMount = !lastFittedPresetRef.current;
          lastFittedPresetRef.current = curPresetId;
          userDraggedRef.current = false;
          const aspect = cameraRef.current?.aspect || 1.35;
          const goal = getCameraGoal(camPresetRef.current, entry.bbox, aspect);
          if (isInitialMount && cameraRef.current && controlsRef.current) {
            cameraRef.current.position.copy(goal.pos);
            controlsRef.current.target.copy(goal.target);
            controlsRef.current.update();
            camGoalRef.current = null;
          } else {
            camGoalRef.current = goal;
          }
        }

        if (showDimsRef.current) updateProjectedDims(true);
        scheduleRenderRef.current();
        if (!autoRotateRef.current && !isInteractingRef.current) {
          scheduleSettleRef.current(260);
        }
      };

      // Instant LRU cache hit (<2 ms!)
      const cached = finishedCacheRef.current.get(finishedGlbUrl);
      if (cached) {
        // Refresh LRU recency
        finishedCacheRef.current.delete(finishedGlbUrl);
        finishedCacheRef.current.set(finishedGlbUrl, cached);
        mountFinishedEntry(cached);
        return;
      }

      setIsGlbLoading(true);
      const loader = new GLTFLoader();

      loader.load(
        finishedGlbUrl,
        (gltf) => {
          if (cancelled || loadSeq !== finishedLoadSeqRef.current) {
            disposeObjectTree(gltf.scene, true);
            return;
          }

          const root = gltf.scene;
          // Rotate -90 deg around X so CAD +Z (ring head) stands upright along Three.js +Y
          root.rotation.x = -Math.PI / 2;

          const replacements: {
            parent: THREE.Object3D;
            oldMesh: THREE.Mesh;
            newMeshes: THREE.Mesh[];
          }[] = [];

          // Preprocess geometry ONCE per unique GLB: normals, disconnected hero splits, and uPlanes[128]
          root.traverse((obj) => {
            if (!(obj instanceof THREE.Mesh)) return;
            // Dispose default GLTF material (we bind our own Monograph v2.0 optical shaders)
            if (obj.material) {
              const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
              disposeMaterialSet(mats);
            }
            if (obj.geometry) {
              obj.geometry.deleteAttribute('normal');
              obj.geometry.computeVertexNormals();
            }

            const lname = obj.name.toLowerCase();
            obj.userData.__nodeName = lname;

            if (lname.includes('metal')) {
              obj.userData.__role = 'metal';
              return;
            }

            const isStep =
              lname.includes('_step_') ||
              lname.includes('_emerald_') ||
              lname.includes('baguette') ||
              lname.includes('asscher');
            obj.userData.__isStep = isStep;

            const isCluster = lname.includes('cluster');
            const isMain =
              lname.includes('_main_') ||
              isCluster ||
              (!lname.includes('_melee_') &&
                !lname.includes('_halo_') &&
                !lname.includes('_shank_') &&
                !lname.includes('_side_') &&
                !lname.includes('_step_'));

            if (isMain && obj.geometry) {
              const role: 'hero_main' | 'hero_cluster' = isCluster ? 'hero_cluster' : 'hero_main';
              const subGeoms = splitDisconnectedGeometryComponents(obj.geometry);
              if (subGeoms.length === 1) {
                obj.userData.__role = role;
                obj.userData.__extractedPlanes = extractConvexPlanesFromGeometry(obj.geometry);
              } else if (obj.parent) {
                const spawned: THREE.Mesh[] = [];
                subGeoms.forEach((sg, idx) => {
                  const subMesh = new THREE.Mesh(sg);
                  subMesh.name = `${obj.name}_stone_${idx}`;
                  subMesh.position.copy(obj.position);
                  subMesh.rotation.copy(obj.rotation);
                  subMesh.scale.copy(obj.scale);
                  subMesh.userData.__nodeName = lname;
                  subMesh.userData.__role = role;
                  subMesh.userData.__extractedPlanes = extractConvexPlanesFromGeometry(sg);
                  spawned.push(subMesh);
                });
                replacements.push({ parent: obj.parent, oldMesh: obj, newMeshes: spawned });
              }
            } else {
              obj.userData.__role = 'melee';
            }
          });

          for (const rep of replacements) {
            rep.parent.remove(rep.oldMesh);
            rep.oldMesh.geometry.dispose();
            for (const nm of rep.newMeshes) {
              rep.parent.add(nm);
            }
          }

          root.updateMatrixWorld(true);
          const rawBox = new THREE.Box3().setFromObject(root);
          const center = rawBox.getCenter(new THREE.Vector3());
          root.position.sub(center);
          root.updateMatrixWorld(true);
          const centeredBox = new THREE.Box3().setFromObject(root);

          const entry: CachedFinishedEntry = {
            url: finishedGlbUrl,
            root,
            center,
            bbox: centeredBox,
          };

          // Evict oldest cached GLB if exceeding LRU capacity
          if (finishedCacheRef.current.size >= MAX_GLB_CACHE) {
            const oldestKey = finishedCacheRef.current.keys().next().value;
            if (oldestKey && oldestKey !== activeFinishedUrlRef.current) {
              const evicted = finishedCacheRef.current.get(oldestKey);
              finishedCacheRef.current.delete(oldestKey);
              if (evicted) disposeObjectTree(evicted.root, false);
            }
          }
          finishedCacheRef.current.set(finishedGlbUrl, entry);

          mountFinishedEntry(entry);
        },
        undefined,
        (err) => {
          if (!cancelled && loadSeq === finishedLoadSeqRef.current) {
            setIsGlbLoading(false);
          }
          console.error('Failed to load finished GLB:', err);
        },
      );

      return () => {
        cancelled = true;
      };
    }, [finishedGlbUrl, applyFinishedMaterials, updateProjectedDims]);

    // 2a. Gemstone-only hot-swap (keeps compiled WebGLProgram warm, zero GLB reload!)
    useEffect(() => {
      const root = finishedRootRef.current;
      const url = activeFinishedUrlRef.current;
      if (!root || !url) return;
      setInteractiveQualityRef.current(true, Math.min(window.devicePixelRatio || 1, 1.0));
      applyFinishedMaterials(root, finishedLoadSeqRef.current, url);
      if (!autoRotateRef.current && !isInteractingRef.current) {
        scheduleSettleRef.current(220);
      }
    }, [mainGem, gemstones, applyFinishedMaterials]);

    // 2b. Metal-only hot-swap (ZERO touch to gemstone ShaderMaterials!)
    useEffect(() => {
      const root = finishedRootRef.current;
      const url = activeFinishedUrlRef.current;
      if (!root || !url) return;
      applyMetalMaterialOnly(root);
      publishCommittedMeta(finishedLoadSeqRef.current, url);
    }, [metal, metalFinish, applyMetalMaterialOnly, publishCommittedMeta]);

    // 2c. Metadata-only sync (ZERO GPU / shader work when SKU, jobId, report, or name updates!)
    useEffect(() => {
      const url = activeFinishedUrlRef.current;
      if (!url) return;
      publishCommittedMeta(finishedLoadSeqRef.current, url);
    }, [activeSku, jobId, report, spec?.name_zh, publishCommittedMeta]);

    // 3. Load & cache casting GLB geometry ONLY when `castingGlbUrl` changes
    useEffect(() => {
      if (!castingGlbUrl || !castingGroupRef.current) return;
      const group = castingGroupRef.current;
      const loadSeq = ++castingLoadSeqRef.current;
      let cancelled = false;

      const mountCastingEntry = (entry: CachedCastingEntry) => {
        while (group.children.length > 0) {
          group.remove(group.children[0]);
        }
        const offset = finishedRootRef.current ? sharedCenterRef.current : entry.rawCenter;
        if (!finishedRootRef.current) {
          sharedCenterRef.current.copy(entry.rawCenter);
        }
        entry.root.position.set(0, 0, 0).sub(offset);
        castingRootRef.current = entry.root;
        group.add(entry.root);
        applyCastingMaterials(entry.root);
      };

      const cached = castingCacheRef.current.get(castingGlbUrl);
      if (cached) {
        castingCacheRef.current.delete(castingGlbUrl);
        castingCacheRef.current.set(castingGlbUrl, cached);
        mountCastingEntry(cached);
        return;
      }

      const loader = new GLTFLoader();
      loader.load(
        castingGlbUrl,
        (gltf) => {
          if (cancelled || loadSeq !== castingLoadSeqRef.current) {
            disposeObjectTree(gltf.scene, true);
            return;
          }
          const root = gltf.scene;
          root.rotation.x = -Math.PI / 2;
          root.traverse((obj) => {
            if (!(obj instanceof THREE.Mesh)) return;
            if (obj.material) {
              const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
              disposeMaterialSet(mats);
            }
            if (obj.geometry) {
              obj.geometry.deleteAttribute('normal');
              obj.geometry.computeVertexNormals();
            }
          });
          root.updateMatrixWorld(true);
          const rawCenter = new THREE.Box3().setFromObject(root).getCenter(new THREE.Vector3());

          const entry: CachedCastingEntry = {
            url: castingGlbUrl,
            root,
            rawCenter,
          };
          if (castingCacheRef.current.size >= MAX_GLB_CACHE) {
            const oldestKey = castingCacheRef.current.keys().next().value;
            if (oldestKey) {
              const evicted = castingCacheRef.current.get(oldestKey);
              castingCacheRef.current.delete(oldestKey);
              if (evicted && evicted.root !== castingRootRef.current) {
                disposeObjectTree(evicted.root, false);
              }
            }
          }
          castingCacheRef.current.set(castingGlbUrl, entry);
          mountCastingEntry(entry);
        },
        undefined,
        (err) => {
          console.error('Failed to load casting GLB:', err);
        },
      );

      return () => {
        cancelled = true;
      };
    }, [castingGlbUrl, applyCastingMaterials]);

    // Hot-swap casting metal tint when `metal` changes without reloading casting GLB
    useEffect(() => {
      if (castingRootRef.current) {
        applyCastingMaterials(castingRootRef.current);
      }
    }, [metal, applyCastingMaterials]);

    // Camera preset handler with dynamic bounding-box auto-fit
    const selectCameraPreset = useCallback((preset: CameraPreset) => {
      setCamPreset(preset);
      userDraggedRef.current = false;
      const aspect = cameraRef.current?.aspect || 1.35;
      camGoalRef.current = getCameraGoal(preset, modelBBoxRef.current, aspect);

      if (preset === 'front') {
        setAutoRotate(false);
        setStageTheme('light');
        setShowDims(true);
      } else if (preset === 'hero') {
        setStageTheme('dark');
        setShowDims(false);
      } else if (preset === 'top' || preset === 'side' || preset === 'back') {
        setAutoRotate(false);
        setShowDims(false);
      }
      scheduleRenderRef.current();
    }, []);

    // Pointer drag handler for split-screen curtain divider (`0.08 .. 0.92`)
    const onSplitPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
      e.preventDefault();
      e.stopPropagation();
      const target = e.currentTarget;
      target.setPointerCapture(e.pointerId);

      const updateRatio = (clientX: number) => {
        const root = stageRootRef.current;
        if (!root) return;
        const rect = root.getBoundingClientRect();
        if (rect.width <= 0) return;
        const r = Math.max(0.08, Math.min(0.92, (clientX - rect.left) / rect.width));
        setSplitRatio(r);
      };

      // Pointer drag handler for split-screen curtain divider (`0.08 .. 0.92`)
      // Temporarily uses fast interactive shader mode during curtain drag so dual-scene scissor stays 60fps
      setInteractiveQualityRef.current(true, Math.min(window.devicePixelRatio || 1, 1.1));
      updateRatio(e.clientX);
      const onMove = (ev: PointerEvent) => updateRatio(ev.clientX);
      const onUp = (ev: PointerEvent) => {
        try {
          target.releasePointerCapture(ev.pointerId);
        } catch {
          /* noop */
        }
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        if (!autoRotateRef.current) {
          scheduleSettleRef.current(120);
        }
      };
      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
    };

    const toggleFullscreen = async () => {
      const el = stageRootRef.current;
      if (!el) return;
      try {
        if (document.fullscreenElement === el) await document.exitFullscreen();
        else await el.requestFullscreen();
      } catch {
        // Ignore browser fullscreen denial
      }
    };

    const stageBusy = isBuilding || isGlbLoading;
    const auditPassed = displayReport?.audit ? displayReport.audit.passed : true;
    const statusLabel = stageBusy ? '同步中' : auditPassed ? '已复核' : '待检';
    const hkSize = displayReport?.summary.hk_ring_size ?? spec?.shank.hk_size ?? 14;
    const topHeight = displayReport?.summary.top_height_mm;
    const totalCarat = displayReport?.summary.total_carat;
    const metalWeight = displayReport?.summary.metal_weight_g;

    return (
      <div
        ref={stageRootRef}
        className={`mj-stage-root ${stageTheme === 'light' ? 'is-light' : ''}`}
      >
        <style>{STAGE_SCOPED_CSS}</style>

        {/* Restrained centered serif editorial watermark (auto-hidden in technical/ortho/split/dim views) */}
        {watermarkVisible && (
          <div className="mj-stage-watermark" aria-hidden="true">
            <span className="mj-stage-watermark-inner">{watermarkWord}</span>
          </div>
        )}

        {/* WebGL Three.js dual-scene canvas */}
        <div className="mj-stage-canvas" ref={hostRef} />

        {/* Live 2D SVG Dimension Overlay (auto on front ortho or ruler toggle) */}
        <DimensionOverlay2D visible={showDims} theme={stageTheme} data={dimData} />

        {/* Split-Screen Curtain Divider (成品 | 倒模) */}
        {viewMode === 'split' && (
          <>
            <div className="mj-stage-split-line" style={{ left: `${splitRatio * 100}%` }}>
              <div
                className="mj-stage-split-handle"
                role="slider"
                aria-label="拖动对比成品与倒模"
                aria-valuemin={8}
                aria-valuemax={92}
                aria-valuenow={Math.round(splitRatio * 100)}
                onPointerDown={onSplitPointerDown}
                onDoubleClick={() => setSplitRatio(0.5)}
              >
                <span className="mj-stage-split-grip" />
                <span className="mj-stage-split-grip" />
              </div>
            </div>
            <div className="mj-stage-split-caption left">
              <strong>成品</strong>
              <span>给客人看效果</span>
            </div>
            <div className="mj-stage-split-caption right">
              <strong>倒模</strong>
              <span>给工厂铸造</span>
            </div>
          </>
        )}

        {/* Editorial Corner Hairlines */}
        <div className="mj-stage-chrome-corner mj-stage-chrome-tl">
          <div className="mj-stage-chrome-primary">JEWELRYS STUDIO</div>
          <div className="mj-stage-chrome-rule" />
          <div className="mj-stage-chrome-sub">
            {viewMode === 'casting'
              ? 'CASTING MASTER'
              : (displayMainGem?.name_en || 'RED-PINK SPINEL').toUpperCase()}
          </div>
        </div>
        <div className="mj-stage-chrome-corner mj-stage-chrome-tr">
          <div className="mj-stage-chrome-primary">{metalCode}</div>
          <div className="mj-stage-chrome-rule" />
          <div className="mj-stage-chrome-sub">{(displayMetal?.name_en || 'PLATINUM').toUpperCase()}</div>
        </div>
        <div className="mj-stage-chrome-corner mj-stage-chrome-bl">
          <div className="mj-stage-chrome-sub">{cutLabel}</div>
        </div>
        <div className="mj-stage-chrome-corner mj-stage-chrome-br">
          <div className="mj-stage-chrome-sub">{sizeLabel}</div>
        </div>

        {/* Top Minimal Editorial Spec Strip */}
        <div className="mj-stage-topbar">
          <div className="mj-stage-spec-pill">
            <span className={`mj-stage-status-dot ${stageBusy ? 'busy' : ''}`} />
            <span className="mj-stage-spec-item" style={{ fontWeight: 600 }}>
              {statusLabel}
            </span>
            {displaySku && (
              <>
                <span className="mj-stage-spec-sep" />
                <span className="mj-stage-spec-item">
                  <strong>{displaySku}</strong>
                </span>
              </>
            )}
            <span className="mj-stage-spec-sep" />
            <span className="mj-stage-spec-item">
              手寸 <strong>{hkSize}#</strong>
            </span>
            <span className="mj-stage-spec-sep mj-stage-hide-narrow" />
            <span className="mj-stage-spec-item mj-stage-hide-narrow">
              顶高 <strong>{topHeight !== undefined ? topHeight.toFixed(2) : '—'}</strong>
            </span>
            <span className="mj-stage-spec-sep mj-stage-hide-narrow" />
            <span className="mj-stage-spec-item mj-stage-hide-narrow">
              石重 <strong>{totalCarat !== undefined ? `${totalCarat.toFixed(2)} ct` : '—'}</strong>
            </span>
            <span className="mj-stage-spec-sep" />
            <span className="mj-stage-spec-item">
              {metalShort}{' '}
              <strong>{metalWeight !== undefined ? `${metalWeight.toFixed(1)} g` : '—'}</strong>
            </span>
          </div>

          <div className="mj-stage-toolbar">
            <button
              className="mj-stage-icon-btn"
              onClick={() => setStageTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
              title={stageTheme === 'dark' ? '切换到浅色技术视图' : '切换到暗酒红展台'}
            >
              {stageTheme === 'dark' ? <Sun size={14} /> : <Moon size={14} />}
            </button>

            <div className="mj-stage-mode-group">
              {(
                [
                  ['finished', '成品'],
                  ['split', '对比'],
                  ['casting', '倒模'],
                ] as const
              ).map(([m, label]) => (
                <button
                  key={m}
                  className={`mj-stage-pill-btn ${viewMode === m ? 'active' : ''}`}
                  onClick={() => onViewModeChange(m)}
                >
                  {label}
                </button>
              ))}
            </div>

            <button
              className={`mj-stage-icon-btn ${showWatermark ? 'active' : ''}`}
              onClick={() => setShowWatermark((v) => !v)}
              title={showWatermark ? '隐藏背景水印' : '显示背景水印'}
              aria-label="切换背景水印"
            >
              <Type size={13} />
            </button>
            <button
              className={`mj-stage-icon-btn ${showDims ? 'active' : ''}`}
              onClick={() => setShowDims((v) => !v)}
              title="显示/隐藏实时尺寸标注"
            >
              <Ruler size={14} />
            </button>
            <button
              className={`mj-stage-icon-btn ${autoRotate ? 'active' : ''}`}
              onClick={() => setAutoRotate((v) => !v)}
              title="自动旋转"
            >
              <RotateCcw size={13} />
            </button>
            <button
              className="mj-stage-icon-btn"
              onClick={toggleFullscreen}
              title={isFullscreen ? '退出全屏' : '全屏预览'}
            >
              {isFullscreen ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
            </button>
          </div>
        </div>

        {/* Building Toast */}
        {isBuilding && (
          <div className="mj-stage-building-pill">
            <Sparkles size={13} /> 正在实时重算排石、布尔镶口与精准金重…
          </div>
        )}

        {/* Optional Blender Photorealistic Hero CTA */}
        {blenderHeroUrl && (
          <button className="mj-stage-blender-btn" onClick={onOpenBlenderTab}>
            <Sparkles size={13} /> 查看 Blender 精修大片
          </button>
        )}

        {/* Bottom Floating Camera Bar */}
        <div className="mj-stage-bottom-bar" role="tablist" aria-label="相机视角">
          {(
            [
              ['hero', '立体'],
              ['top', '俯视'],
              ['front', '正视'],
              ['side', '侧视'],
              ['back', '背面'],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              className={`mj-stage-cam-btn ${camPreset === id ? 'active' : ''}`}
              onClick={() => selectCameraPreset(id)}
              role="tab"
              aria-selected={camPreset === id}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
    );
  },
);
