import React from 'react';
import type { StageTheme } from '../viewer/jewelryStudio';

export interface ProjectedDimensionData {
  width: number;
  height: number;
  /** Screen X of the ring vertical centerline */
  centerX: number;
  /** Screen X bounds of the full ring */
  ringMinX: number;
  ringMaxX: number;
  /** Screen Y positions mapped from exact Three.js camera projection */
  boreCenterY: number;
  boreTopY: number;
  boreBottomY: number;
  outerBottomY: number;
  topPeakY: number;
  mainTableY: number;
  metalRimY: number;
  innerHaloTableY: number | null;
  outerHaloTableY: number | null;
  culetY: number;
  /** Measured mm values */
  topHeightMm: number;
  bottomThicknessMm: number;
  innerDiameterMm: number;
  mainTableMm: number;
  metalRimMm: number;
  innerHaloTableMm: number | null;
  outerHaloTableMm: number | null;
  culetOffsetMm: number;
}

interface Props {
  visible: boolean;
  theme: StageTheme;
  data: ProjectedDimensionData | null;
}

interface LadderItem {
  id: string;
  label: string;
  valueText: string;
  rawY: number;
  labelY: number;
  emphasis?: boolean;
  accent?: boolean;
}

function fmtSigned(mm: number): string {
  const sign = mm > 0.004 ? '+' : '';
  return `${sign}${mm.toFixed(2)}`;
}

/**
 * Resolves vertical overlap among stacked right-hand elevation ladder labels
 * while keeping leader lines tethered to the true projected Y coordinates.
 */
function spreadLadderLabels(items: LadderItem[], minGap: number, minY: number, maxY: number): LadderItem[] {
  const sorted = [...items].sort((a, b) => a.rawY - b.rawY).map((it) => ({ ...it, labelY: it.rawY }));
  // Forward pass: push overlapping labels downward
  for (let i = 1; i < sorted.length; i++) {
    if (sorted[i].labelY - sorted[i - 1].labelY < minGap) {
      sorted[i].labelY = sorted[i - 1].labelY + minGap;
    }
  }
  // Clamp bottom and backward pass
  if (sorted.length > 0 && sorted[sorted.length - 1].labelY > maxY) {
    sorted[sorted.length - 1].labelY = maxY;
  }
  for (let i = sorted.length - 2; i >= 0; i--) {
    if (sorted[i + 1].labelY - sorted[i].labelY < minGap) {
      sorted[i].labelY = sorted[i + 1].labelY - minGap;
    }
  }
  // Clamp top if needed
  if (sorted.length > 0 && sorted[0].labelY < minY) {
    const shift = minY - sorted[0].labelY;
    for (const it of sorted) it.labelY += shift;
  }
  return sorted;
}

export const DimensionOverlay2D: React.FC<Props> = ({ visible, theme, data }) => {
  if (!visible || !data || data.width < 120 || data.height < 120) return null;

  const isLight = theme === 'light';
  const strokeMain = isLight ? 'rgba(32, 28, 25, 0.72)' : 'rgba(240, 224, 194, 0.72)';
  const strokeMuted = isLight ? 'rgba(72, 66, 61, 0.34)' : 'rgba(218, 192, 148, 0.28)';
  const accent = isLight ? '#8b1e2f' : '#e0b973';
  const textMain = isLight ? '#1e1b18' : '#f7efe3';
  const textMuted = isLight ? '#5d554e' : '#d2bc93';
  const pillBg = isLight ? 'rgba(255, 255, 255, 0.90)' : 'rgba(26, 7, 12, 0.84)';
  const pillBorder = isLight ? 'rgba(30, 27, 24, 0.16)' : 'rgba(224, 185, 115, 0.32)';

  const pad = 16;
  const ringSpan = Math.max(80, data.ringMaxX - data.ringMinX);
  const leftLineX = Math.max(pad + 94, data.ringMinX - Math.min(82, Math.max(36, ringSpan * 0.22)));
  const rightTickX = Math.min(data.width - pad - 156, data.ringMaxX + Math.min(68, Math.max(30, ringSpan * 0.18)));
  const rightLabelX = Math.min(data.width - pad - 128, rightTickX + 24);

  // Build right-side elevation ladder items (matches video 00:22–00:25)
  const rawLadder: LadderItem[] = [
    {
      id: 'main_table',
      label: '主石台面',
      valueText: fmtSigned(data.mainTableMm),
      rawY: data.mainTableY,
      labelY: data.mainTableY,
      emphasis: true,
      accent: true,
    },
    {
      id: 'metal_rim',
      label: '金属边',
      valueText: fmtSigned(data.metalRimMm),
      rawY: data.metalRimY,
      labelY: data.metalRimY,
    },
  ];
  if (data.innerHaloTableY !== null && data.innerHaloTableMm !== null) {
    rawLadder.push({
      id: 'inner_halo',
      label: '围石台面',
      valueText: fmtSigned(data.innerHaloTableMm),
      rawY: data.innerHaloTableY,
      labelY: data.innerHaloTableY,
    });
  }
  if (data.outerHaloTableY !== null && data.outerHaloTableMm !== null) {
    rawLadder.push({
      id: 'outer_halo',
      label: '外圈台面',
      valueText: fmtSigned(data.outerHaloTableMm),
      rawY: data.outerHaloTableY,
      labelY: data.outerHaloTableY,
    });
  }
  rawLadder.push({
    id: 'bore_ref',
    label: '内壁基准',
    valueText: '0.00',
    rawY: data.boreTopY,
    labelY: data.boreTopY,
    emphasis: true,
  });
  rawLadder.push({
    id: 'culet',
    label: '底尖偏移',
    valueText: fmtSigned(data.culetOffsetMm),
    rawY: data.culetY,
    labelY: data.culetY,
  });

  const ladder = spreadLadderLabels(rawLadder, 22, 68, data.height - 86);

  // Left-side top height span (boreTopY -> topPeakY)
  const topSpanMidY = (data.boreTopY + data.topPeakY) * 0.5;
  const topSpanPx = Math.abs(data.boreTopY - data.topPeakY);

  // Bottom thickness span (boreBottomY -> outerBottomY)
  const botStartY = Math.min(data.boreBottomY, data.outerBottomY);
  const botEndY = Math.max(data.boreBottomY, data.outerBottomY);
  const botLabelY = Math.min(data.height - 68, botEndY + 22);

  // Inner bore diameter horizontal indicator
  const boreRadiusPx = Math.abs(data.boreBottomY - data.boreTopY) * 0.5;

  return (
    <svg
      className="mj-dim-overlay"
      width={data.width}
      height={data.height}
      viewBox={`0 0 ${data.width} ${data.height}`}
      aria-hidden="true"
    >
      <defs>
        <marker
          id="mj-dim-arrow-accent"
          viewBox="0 0 8 8"
          refX="4"
          refY="4"
          markerWidth="6"
          markerHeight="6"
          orient="auto-start-reverse"
        >
          <path d="M1,1 L7,4 L1,7 L2.5,4 Z" fill={accent} />
        </marker>
        <marker
          id="mj-dim-arrow-main"
          viewBox="0 0 8 8"
          refX="4"
          refY="4"
          markerWidth="5.5"
          markerHeight="5.5"
          orient="auto-start-reverse"
        >
          <path d="M1,1 L7,4 L1,7 L2.5,4 Z" fill={strokeMain} />
        </marker>
      </defs>

      {/* Center vertical datum axis */}
      <line
        x1={data.centerX}
        y1={Math.max(48, data.topPeakY - 22)}
        x2={data.centerX}
        y2={Math.min(data.height - 54, data.outerBottomY + 18)}
        stroke={strokeMuted}
        strokeWidth={1}
        strokeDasharray="4 4"
      />

      {/* Finger bore reference datum line (0.00) */}
      <line
        x1={leftLineX - 8}
        y1={data.boreTopY}
        x2={rightTickX + 4}
        y2={data.boreTopY}
        stroke={accent}
        strokeOpacity={0.55}
        strokeWidth={1}
        strokeDasharray="5 3"
      />

      {/* Subtle inner diameter indicator inside bore */}
      {boreRadiusPx > 32 && (
        <g>
          <line
            x1={data.centerX - boreRadiusPx + 6}
            y1={data.boreCenterY}
            x2={data.centerX + boreRadiusPx - 6}
            y2={data.boreCenterY}
            stroke={strokeMuted}
            strokeWidth={1}
            strokeDasharray="3 3"
          />
          <rect
            x={data.centerX - 38}
            y={data.boreCenterY - 10}
            width={76}
            height={20}
            rx={10}
            fill={pillBg}
            stroke={pillBorder}
            strokeWidth={0.8}
          />
          <text
            x={data.centerX}
            y={data.boreCenterY + 3.5}
            textAnchor="middle"
            fontSize="10.5"
            fontWeight="600"
            fontFamily="'JetBrains Mono', 'SF Mono', Menlo, monospace"
            fill={textMuted}
          >
            Ø{data.innerDiameterMm.toFixed(2)}
          </text>
        </g>
      )}

      {/* === LEFT CALLOUT: 顶高 (Top Height above inner bore top) === */}
      <g>
        {/* Extension lines from peak & bore top */}
        <line
          x1={leftLineX - 6}
          y1={data.topPeakY}
          x2={Math.max(leftLineX + 10, data.centerX - ringSpan * 0.24)}
          y2={data.topPeakY}
          stroke={strokeMuted}
          strokeWidth={1}
        />
        <line
          x1={leftLineX - 6}
          y1={data.boreTopY}
          x2={data.centerX}
          y2={data.boreTopY}
          stroke={strokeMuted}
          strokeWidth={1}
        />
        {/* Vertical arrow span */}
        <line
          x1={leftLineX}
          y1={data.topPeakY + (topSpanPx > 14 ? 2 : 0)}
          x2={leftLineX}
          y2={data.boreTopY - (topSpanPx > 14 ? 2 : 0)}
          stroke={accent}
          strokeWidth={1.35}
          markerStart="url(#mj-dim-arrow-accent)"
          markerEnd="url(#mj-dim-arrow-accent)"
        />
        {/* Label pill */}
        <rect
          x={leftLineX - 88}
          y={topSpanMidY - 12}
          width={80}
          height={24}
          rx={6}
          fill={pillBg}
          stroke={accent}
          strokeOpacity={0.55}
          strokeWidth={1}
        />
        <text
          x={leftLineX - 48}
          y={topSpanMidY + 4}
          textAnchor="middle"
          fontSize="11.5"
          fontWeight="600"
          fill={textMain}
        >
          顶高 <tspan fill={accent} fontFamily="'JetBrains Mono', monospace">{data.topHeightMm.toFixed(2)}</tspan>
        </text>
      </g>

      {/* === RIGHT ELEVATION LADDER === */}
      <g>
        {ladder.map((item) => {
          const isZero = item.id === 'bore_ref';
          const lineColor = item.accent || isZero ? accent : strokeMain;
          return (
            <g key={item.id}>
              {/* Horizontal extension from ring to ladder rail */}
              <line
                x1={data.centerX + ringSpan * 0.24}
                y1={item.rawY}
                x2={rightTickX}
                y2={item.rawY}
                stroke={lineColor}
                strokeOpacity={item.accent || isZero ? 0.65 : 0.36}
                strokeWidth={0.95}
                strokeDasharray={isZero ? 'none' : '2 3'}
              />
              {/* Tick dot on rail */}
              <circle cx={rightTickX} cy={item.rawY} r={item.accent ? 2.6 : 2} fill={lineColor} />
              {/* Dog-leg leader line to spread label */}
              <polyline
                points={`${rightTickX},${item.rawY} ${rightTickX + 10},${item.rawY} ${rightLabelX - 4},${item.labelY}`}
                fill="none"
                stroke={lineColor}
                strokeOpacity={0.6}
                strokeWidth={0.95}
              />
              {/* Pill background */}
              <rect
                x={rightLabelX - 2}
                y={item.labelY - 10}
                width={126}
                height={20}
                rx={4.5}
                fill={pillBg}
                stroke={item.accent ? accent : pillBorder}
                strokeOpacity={item.accent ? 0.6 : 1}
                strokeWidth={0.85}
              />
              <text
                x={rightLabelX + 6}
                y={item.labelY + 3.5}
                fontSize="10.5"
                fontWeight={item.emphasis ? '700' : '500'}
                fill={item.emphasis ? textMain : textMuted}
              >
                {item.label}
              </text>
              <text
                x={rightLabelX + 118}
                y={item.labelY + 3.5}
                textAnchor="end"
                fontSize="10.5"
                fontWeight="700"
                fontFamily="'JetBrains Mono', 'SF Mono', Menlo, monospace"
                fill={item.accent || isZero ? accent : textMain}
              >
                {item.valueText}
              </text>
            </g>
          );
        })}
      </g>

      {/* === BOTTOM CALLOUT: 底厚 (Bottom Shank Thickness) === */}
      <g>
        <line
          x1={data.centerX - 36}
          y1={botStartY}
          x2={data.centerX + 36}
          y2={botStartY}
          stroke={strokeMuted}
          strokeWidth={1}
        />
        <line
          x1={data.centerX - 36}
          y1={botEndY}
          x2={data.centerX + 36}
          y2={botEndY}
          stroke={strokeMuted}
          strokeWidth={1}
        />
        <line
          x1={data.centerX + 26}
          y1={botStartY - 8}
          x2={data.centerX + 26}
          y2={botStartY - 1}
          stroke={strokeMain}
          strokeWidth={1.15}
          markerEnd="url(#mj-dim-arrow-main)"
        />
        <line
          x1={data.centerX + 26}
          y1={botEndY + 8}
          x2={data.centerX + 26}
          y2={botEndY + 1}
          stroke={strokeMain}
          strokeWidth={1.15}
          markerEnd="url(#mj-dim-arrow-main)"
        />
        <rect
          x={data.centerX - 46}
          y={botLabelY - 11}
          width={92}
          height={22}
          rx={6}
          fill={pillBg}
          stroke={pillBorder}
          strokeWidth={1}
        />
        <text
          x={data.centerX}
          y={botLabelY + 4}
          textAnchor="middle"
          fontSize="11.5"
          fontWeight="600"
          fill={textMain}
        >
          底厚 <tspan fill={accent} fontFamily="'JetBrains Mono', monospace">{data.bottomThicknessMm.toFixed(2)}</tspan>
        </text>
      </g>
    </svg>
  );
};
