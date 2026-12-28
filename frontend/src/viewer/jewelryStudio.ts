/**
 * High-Contrast Black-Flag Fine-Jewelry Photography Studio Light Tent & Poster Compositor.
 *
 * Physically calibrated for real-time convex-polyhedron ray-traced gemstones (Guy & Soler 2004)
 * and mirror-polished precious metals:
 *   - Near-black studio void (0.012–0.035) instead of washed-out bright grey dome, so internal
 *     TIR bounces produce razor-sharp bright-vs-dark scintillation & fire instead of milky grey.
 *   - High-dynamic-range blazing white softbox light strips & overhead pinpoint kickers (8–24)
 *     paired with wide pure-black negative-fill flags (0.004) placed right between every light!
 *   - Outputs BOTH:
 *       1. `cubeMap` (HDR HalfFloat CubeTexture) for direct razor-sharp `textureCube()` sampling
 *          inside the multi-bounce half-space gemstone ray tracer (zero PMREM blur!).
 *       2. `pmremEnv` (PMREM mipmapped texture) for `scene.environment` mirror metal & melee PBR.
 */
import * as THREE from 'three';

export type StageTheme = 'dark' | 'light';

/**
 * Calibrated world-space direction of the studio's single-point high-intensity key spotlight
 * (gemstone_phenomenal_optics_spec_v1.md Sec. 4.1). Positioned overhead-opposite the 3/4 hero
 * camera so Snell-refracted internal half-vector h_int centers star/eye/adularescence right
 * on the cabochon crown apex while gliding naturally on orbit.
 */
export const STUDIO_KEY_LIGHT_DIR = new THREE.Vector3(-0.22, 0.87, -0.44).normalize();

export interface JewelryStudioRig {
  /** Ultra-high-contrast black-flag darkroom HDR CubeTexture dedicated to 7-bounce ray-traced hero gems */
  gemCubeMap: THREE.CubeTexture;
  /** Luminous light-tent + black-flag HDR CubeTexture for 1+2-bounce seated melee & tapered baguettes */
  meleeCubeMap: THREE.CubeTexture;
  /** Backward-compatible alias pointing to `gemCubeMap` */
  cubeMap: THREE.CubeTexture;
  /** Luminous light-tent + black-flag PMREM dedicated to mirror platinum & 18K gold PBR */
  pmremEnv: THREE.Texture;
  /** World-space direction of the narrow-angle single-point key spotlight for phenomenal gems */
  keyLightDir: THREE.Vector3;
  dispose: () => void;
}

function buildPanelHelper(scene: THREE.Scene) {
  return (
    w: number,
    h: number,
    intensity: number,
    at: [number, number, number],
    tint: [number, number, number] = [1, 1, 1],
  ) => {
    const mat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, toneMapped: false });
    mat.color.setRGB(tint[0] * intensity, tint[1] * intensity, tint[2] * intensity);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
    m.position.set(...at);
    m.lookAt(0, 0, 0);
    scene.add(m);
  };
}

function buildGradientDome(
  scene: THREE.Scene,
  floorCol: THREE.Color,
  horizonCol: THREE.Color,
  ceilingCol: THREE.Color,
) {
  const sweepGeo = new THREE.SphereGeometry(70, 48, 24);
  const pos = sweepGeo.getAttribute('position');
  const colors: number[] = [];
  const c = new THREE.Color();
  for (let i = 0; i < pos.count; i++) {
    const y = pos.getY(i) / 70;
    if (y < 0) c.copy(horizonCol).lerp(floorCol, Math.min(1, -y * 1.4));
    else c.copy(horizonCol).lerp(ceilingCol, Math.pow(y, 0.85));
    colors.push(c.r, c.g, c.b);
  }
  sweepGeo.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  scene.add(
    new THREE.Mesh(
      sweepGeo,
      new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide, toneMapped: false }),
    ),
  );
}

function disposeSceneMeshes(scene: THREE.Scene) {
  scene.traverse((o) => {
    if (o instanceof THREE.Mesh) {
      o.geometry.dispose();
      (o.material as THREE.Material).dispose();
    }
  });
}

export function buildJewelryStudioRig(
  renderer: THREE.WebGLRenderer,
  mode: StageTheme = 'dark',
): JewelryStudioRig {
  // ============================================================================
  // RIG A: Ultra-High-Contrast Black-Flag Darkroom HDR CubeMap for Gemstones
  //        Near-black studio void (0.008–0.055) + wide pure-black negative-fill
  //        flags (0.002) + razor-sharp 18–36x HDR light bars & pinpoint kickers.
  //        Ensures internal 7-bounce TIR & Sellmeier RGB rays cross sharp light/dark
  //        boundaries, producing crisp facet scintillation & true prismatic fire!
  // ============================================================================
  const gemScene = new THREE.Scene();
  buildGradientDome(
    gemScene,
    mode === 'light' ? new THREE.Color(0.020, 0.020, 0.024) : new THREE.Color(0.008, 0.008, 0.011),
    mode === 'light' ? new THREE.Color(0.055, 0.058, 0.064) : new THREE.Color(0.024, 0.026, 0.032),
    mode === 'light' ? new THREE.Color(0.095, 0.098, 0.108) : new THREE.Color(0.048, 0.052, 0.062),
  );
  const gemPanel = buildPanelHelper(gemScene);

  // Overhead split softboxes bisected by a wide pure-black camera-axis negative-fill baffle
  gemPanel(34, 9.0, 14.0, [0, 36, 15], [1.0, 0.99, 0.97]);
  gemPanel(34, 9.0, 12.5, [0, 36, -15], [0.95, 0.98, 1.0]);
  gemPanel(40, 11.0, 0.002, [0, 33.0, 0.0]); // Pure-black overhead negative-fill flag!

  // 360° high-contrast scintillation ring: alternating blazing HDR bars & wide pure-black flags
  const gemRingCount = 10;
  for (let i = 0; i < gemRingCount; i++) {
    const a = (i / gemRingCount) * Math.PI * 2 + 0.14;
    const r = 34;
    const y = i % 2 === 0 ? 22 : 13;
    gemPanel(
      3.4,
      20.0,
      i % 2 === 0 ? 22.0 : 16.0,
      [Math.cos(a) * r, y, Math.sin(a) * r],
      i % 2 === 0 ? [1.0, 0.995, 0.98] : [0.94, 0.98, 1.0],
    );
    const ab = a + Math.PI / gemRingCount;
    gemPanel(7.6, 36.0, 0.002, [Math.cos(ab) * 28, 10, Math.sin(ab) * 28]);
  }

  // Sharp lateral horizon light ribbons + pure-black darkroom flags at 45° / 135°
  gemPanel(6.5, 38.0, 18.0, [-32, 4, 14], [1.0, 0.99, 0.96]);
  gemPanel(6.5, 38.0, 16.5, [32, 3, 12], [0.95, 0.985, 1.0]);
  gemPanel(14.0, 36.0, 0.002, [-22, 4, -22]);
  gemPanel(14.0, 36.0, 0.002, [22, 4, -22]);
  gemPanel(12.0, 28.0, 0.002, [-20, -4, 22]);
  gemPanel(12.0, 28.0, 0.002, [20, -4, 22]);

  // Front/rear narrow rim strips + subtle warm lower bounce so pavilion never goes dead black
  gemPanel(36, 4.2, 11.0, [0, 14, 34], [1.0, 0.99, 0.97]);
  gemPanel(36, 4.2, 9.5, [0, 8, -34], [0.95, 0.98, 1.0]);
  gemPanel(24, 6.0, 2.6, [0, -26, 20], [1.0, 0.98, 0.95]);

  // High-energy pinpoint crown dispersion kickers (26–36x HDR against 0.002 black flags -> true spectral fire!)
  gemPanel(2.0, 2.0, 36.0, [10, 25, 27]);
  gemPanel(2.0, 2.0, 34.0, [-11, 26, 25]);
  gemPanel(1.9, 1.9, 30.0, [21, 27, -14]);
  gemPanel(1.9, 1.9, 30.0, [-21, 27, -15]);
  gemPanel(2.1, 2.1, 28.0, [0, 37, 23]);
  gemPanel(1.8, 1.8, 26.0, [26, 15, 18]);
  gemPanel(1.8, 1.8, 26.0, [-26, 16, 17]);

  const gemCubeRT = new THREE.WebGLCubeRenderTarget(512, {
    type: THREE.HalfFloatType,
    generateMipmaps: true,
    minFilter: THREE.LinearMipmapLinearFilter,
    magFilter: THREE.LinearFilter,
  });
  const gemCubeCam = new THREE.CubeCamera(0.1, 150, gemCubeRT);
  gemCubeCam.position.set(0, 0, 0);
  gemCubeCam.update(renderer, gemScene);
  disposeSceneMeshes(gemScene);

  // ============================================================================
  // RIG B: Calibrated Fine-Jewelry Light-Tent + Black-Flag PMREM for Metals
  //        Keeps Pt950/18K mirror-luminous silver-white/gold with crisp black
  //        negative-fill reflection bars defining bevels & curvature!
  // ============================================================================
  const metalScene = new THREE.Scene();
  buildGradientDome(
    metalScene,
    mode === 'light' ? new THREE.Color(0.32, 0.32, 0.35) : new THREE.Color(0.16, 0.15, 0.17),
    mode === 'light' ? new THREE.Color(0.68, 0.68, 0.70) : new THREE.Color(0.46, 0.47, 0.50),
    mode === 'light' ? new THREE.Color(1.22, 1.22, 1.26) : new THREE.Color(1.02, 1.04, 1.08),
  );
  const metalPanel = buildPanelHelper(metalScene);

  metalPanel(36, 12.0, 9.5, [0, 36, 13], [1.0, 0.99, 0.97]);
  metalPanel(36, 12.0, 8.8, [0, 36, -12], [0.96, 0.98, 1.0]);
  metalPanel(36, 5.4, 0.005, [0, 34.5, 0.5]);

  const metalRingCount = 8;
  for (let i = 0; i < metalRingCount; i++) {
    const a = (i / metalRingCount) * Math.PI * 2 + 0.18;
    const r = 34;
    const y = i % 2 === 0 ? 22 : 16;
    metalPanel(
      4.4,
      22.0,
      i % 2 === 0 ? 14.5 : 11.5,
      [Math.cos(a) * r, y, Math.sin(a) * r],
      i % 2 === 0 ? [1.0, 0.995, 0.985] : [0.96, 0.985, 1.0],
    );
    const ab = a + Math.PI / metalRingCount;
    metalPanel(5.8, 30.0, 0.006, [Math.cos(ab) * 29, 10, Math.sin(ab) * 29]);
  }

  metalPanel(9.5, 44, 13.5, [-31, 4, 15], [1.0, 0.99, 0.97]);
  metalPanel(9.5, 44, 12.0, [31, 3, 12], [0.96, 0.98, 1.0]);
  metalPanel(42, 7.0, 8.2, [0, 12, 34], [1.0, 0.99, 0.97]);
  metalPanel(44, 6.0, 7.2, [0, 4, -36], [0.95, 0.98, 1.0]);
  metalPanel(38, 12.0, mode === 'light' ? 5.6 : 4.2, [0, -22, 24], [1.0, 0.99, 0.97]);
  metalPanel(8.4, 34, 0.006, [-24, 2, -20]);
  metalPanel(8.4, 34, 0.006, [24, 2, -20]);
  metalPanel(7.8, 22, 0.008, [-22, -4, 24]);
  metalPanel(7.8, 22, 0.008, [22, -4, 24]);

  // Narrow-angle pinpoint Key Spot Light aligned with STUDIO_KEY_LIGHT_DIR for phenomenal cabochons & pearls
  const keyAt: [number, number, number] = [
    STUDIO_KEY_LIGHT_DIR.x * 36,
    STUDIO_KEY_LIGHT_DIR.y * 36,
    STUDIO_KEY_LIGHT_DIR.z * 36,
  ];
  metalPanel(2.6, 2.6, 26.0, keyAt, [1.0, 0.995, 0.98]);

  const metalCubeRT = new THREE.WebGLCubeRenderTarget(256, {
    type: THREE.HalfFloatType,
    generateMipmaps: true,
    minFilter: THREE.LinearMipmapLinearFilter,
    magFilter: THREE.LinearFilter,
  });
  const metalCubeCam = new THREE.CubeCamera(0.1, 150, metalCubeRT);
  metalCubeCam.position.set(0, 0, 0);
  metalCubeCam.update(renderer, metalScene);

  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileCubemapShader();
  const pmremRT = pmrem.fromCubemap(metalCubeRT.texture);
  pmrem.dispose();
  disposeSceneMeshes(metalScene);

  return {
    gemCubeMap: gemCubeRT.texture,
    meleeCubeMap: metalCubeRT.texture,
    cubeMap: gemCubeRT.texture,
    pmremEnv: pmremRT.texture,
    keyLightDir: STUDIO_KEY_LIGHT_DIR.clone(),
    dispose: () => {
      gemCubeRT.dispose();
      metalCubeRT.dispose();
      pmremRT.dispose();
    },
  };
}

/** Backward-compatible wrapper returning PMREM texture only. */
export function buildJewelryStudioEnv(
  renderer: THREE.WebGLRenderer,
  mode: StageTheme = 'dark',
): THREE.Texture {
  const rig = buildJewelryStudioRig(renderer, mode);
  return rig.pmremEnv;
}

export interface EditorialPosterOptions {
  webglCanvas: HTMLCanvasElement;
  theme: StageTheme;
  longEdgePx?: number;
  gemNameEn: string;
  watermarkText: string;
  metalCode: string;
  metalNameEn: string;
  cutLabel: string;
  sizeLabel: string;
  isCastingMode?: boolean;
}

/**
 * Composites a luxury high-resolution editorial poster PNG (default 2400×1800) matching
 * the stage backdrop, thin corner hairlines, serif watermark, soft contact glow, and WebGL ring.
 */
export function renderEditorialPoster(opts: EditorialPosterOptions): string {
  const {
    webglCanvas,
    theme,
    longEdgePx = 2400,
    gemNameEn,
    watermarkText,
    metalCode,
    metalNameEn,
    cutLabel,
    sizeLabel,
    isCastingMode = false,
  } = opts;

  const width = Math.max(800, Math.round(longEdgePx));
  const height = Math.round((width * 3) / 4);
  const scale = width / 2400;

  const out = document.createElement('canvas');
  out.width = width;
  out.height = height;
  const ctx = out.getContext('2d');
  if (!ctx) return webglCanvas.toDataURL('image/png');

  if (theme === 'dark') {
    const bg = ctx.createRadialGradient(
      width * 0.5,
      height * 0.44,
      width * 0.04,
      width * 0.5,
      height * 0.52,
      width * 0.72,
    );
    bg.addColorStop(0.0, '#6a1a2b');
    bg.addColorStop(0.32, '#4a101d');
    bg.addColorStop(0.68, '#28070f');
    bg.addColorStop(1.0, '#140307');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, width, height);

    const spot = ctx.createRadialGradient(
      width * 0.5,
      height * 0.48,
      0,
      width * 0.5,
      height * 0.48,
      width * 0.34,
    );
    spot.addColorStop(0, 'rgba(218, 174, 128, 0.14)');
    spot.addColorStop(0.5, 'rgba(139, 30, 47, 0.06)');
    spot.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = spot;
    ctx.fillRect(0, 0, width, height);
  } else {
    const bg = ctx.createLinearGradient(0, 0, 0, height);
    bg.addColorStop(0, '#f8f7f5');
    bg.addColorStop(0.5, '#f2f0ec');
    bg.addColorStop(1, '#eae7e2');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, width, height);
  }

  ctx.save();
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  const wmFontPx = Math.round((theme === 'dark' ? 390 : 320) * scale);
  if (theme === 'dark') {
    ctx.font = `italic 400 ${wmFontPx}px "Cormorant Garamond", "Playfair Display", Georgia, "Times New Roman", serif`;
    ctx.fillStyle = 'rgba(222, 191, 134, 0.22)';
    ctx.fillText(watermarkText, width * 0.5, height * 0.5);
  } else {
    ctx.font = `500 ${wmFontPx}px "Cormorant Garamond", "Playfair Display", Georgia, "Times New Roman", serif`;
    ctx.fillStyle = 'rgba(22, 19, 17, 0.075)';
    ctx.fillText(watermarkText.toUpperCase(), width * 0.5, height * 0.5);
  }
  ctx.restore();

  const floorShadow = ctx.createRadialGradient(
    width * 0.5,
    height * 0.72,
    width * 0.02,
    width * 0.5,
    height * 0.72,
    width * 0.22,
  );
  if (theme === 'dark') {
    floorShadow.addColorStop(0, 'rgba(0, 0, 0, 0.42)');
    floorShadow.addColorStop(1, 'rgba(0, 0, 0, 0)');
  } else {
    floorShadow.addColorStop(0, 'rgba(0, 0, 0, 0.09)');
    floorShadow.addColorStop(1, 'rgba(0, 0, 0, 0)');
  }
  ctx.fillStyle = floorShadow;
  ctx.fillRect(0, 0, width, height);

  const srcW = webglCanvas.width;
  const srcH = webglCanvas.height;
  if (srcW > 0 && srcH > 0) {
    const srcAspect = srcW / srcH;
    const dstAspect = width / height;
    let drawW = width;
    let drawH = height;
    if (srcAspect > dstAspect) {
      drawH = height;
      drawW = height * srcAspect;
    } else {
      drawW = width;
      drawH = width / srcAspect;
    }
    const dx = (width - drawW) * 0.5;
    const dy = (height - drawH) * 0.5;
    ctx.drawImage(webglCanvas, dx, dy, drawW, drawH);
  }

  const padX = Math.round(120 * scale);
  const padTop = Math.round(108 * scale);
  const padBottom = Math.round(104 * scale);
  const lineW = Math.max(1, Math.round(1.5 * scale));
  const hairCol = theme === 'dark' ? 'rgba(232, 206, 159, 0.34)' : 'rgba(28, 24, 21, 0.24)';
  const labelPrimary = theme === 'dark' ? 'rgba(244, 232, 208, 0.88)' : 'rgba(26, 23, 21, 0.86)';
  const labelSub = theme === 'dark' ? 'rgba(218, 192, 148, 0.64)' : 'rgba(92, 85, 78, 0.72)';

  ctx.strokeStyle = hairCol;
  ctx.lineWidth = lineW;

  const innerLine = Math.round(64 * scale);
  ctx.beginPath();
  ctx.moveTo(padX, padTop + Math.round(48 * scale));
  ctx.lineTo(padX + innerLine, padTop + Math.round(48 * scale));
  ctx.moveTo(width - padX - innerLine, padTop + Math.round(48 * scale));
  ctx.lineTo(width - padX, padTop + Math.round(48 * scale));
  ctx.moveTo(padX, height - padBottom - Math.round(48 * scale));
  ctx.lineTo(width - padX, height - padBottom - Math.round(48 * scale));
  ctx.stroke();

  const fontPrimary = `${Math.round(28 * scale)}px "Inter", "Helvetica Neue", Arial, sans-serif`;
  const fontSub = `${Math.round(22 * scale)}px "Inter", "Helvetica Neue", Arial, sans-serif`;

  ctx.textBaseline = 'alphabetic';
  ctx.textAlign = 'left';
  ctx.font = `600 ${fontPrimary}`;
  ctx.fillStyle = labelPrimary;
  ctx.fillText('J E W E L R Y S   S T U D I O', padX, padTop + Math.round(28 * scale));
  ctx.font = `400 ${fontSub}`;
  ctx.fillStyle = labelSub;
  ctx.fillText(
    isCastingMode ? 'CASTING MASTER MODEL' : gemNameEn.toUpperCase(),
    padX,
    padTop + Math.round(86 * scale),
  );

  ctx.textAlign = 'right';
  ctx.font = `600 ${fontPrimary}`;
  ctx.fillStyle = labelPrimary;
  ctx.fillText(metalCode, width - padX, padTop + Math.round(28 * scale));
  ctx.font = `400 ${fontSub}`;
  ctx.fillStyle = labelSub;
  ctx.fillText(metalNameEn.toUpperCase(), width - padX, padTop + Math.round(86 * scale));

  ctx.textAlign = 'left';
  ctx.font = `500 ${fontSub}`;
  ctx.fillStyle = labelPrimary;
  ctx.fillText(cutLabel.toUpperCase(), padX, height - padBottom - Math.round(8 * scale));

  ctx.textAlign = 'right';
  ctx.font = `500 ${fontSub}`;
  ctx.fillStyle = labelPrimary;
  ctx.fillText(sizeLabel.toUpperCase(), width - padX, height - padBottom - Math.round(8 * scale));

  return out.toDataURL('image/png');
}
