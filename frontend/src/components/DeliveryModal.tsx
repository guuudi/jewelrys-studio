import React, { useEffect, useState } from 'react';
import {
  Camera,
  CreditCard,
  Download,
  ExternalLink,
  FileArchive,
  FileText,
  Sparkles,
  X,
} from 'lucide-react';
import type { BuildResponse, CutType, GemstoneInfo, MetalInfo } from '../types';

interface Props {
  open: boolean;
  initialTab?: 'sheet' | 'map' | 'card' | 'blender';
  onClose: () => void;
  build: BuildResponse | null;
  mainGem: GemstoneInfo | undefined;
  metal?: MetalInfo | undefined;
  snapshotDataUrl: string;
  blenderAvailable: boolean;
  blenderHeroUrl: string | null;
  blenderDualUrl: string | null;
  isRenderingBlender: boolean;
  onTriggerBlenderRender: () => void;
  onOpenDesktopBlender: () => void;
  onExportPhoto2400?: () => void;
  onUpdateShrinkage?: (pct: number) => void;
  isPreparingDelivery?: boolean;
}

const CUT_EN_MAP: Record<CutType, string> = {
  round: 'ROUND',
  cushion: 'CUSHION',
  oval: 'OVAL',
  emerald: 'EMERALD',
  pear: 'PEAR',
  radiant: 'RADIANT',
  marquise: 'MARQUISE',
  princess: 'PRINCESS',
  tapered_baguette: 'TAPERED BAGUETTE',
  cabochon: 'CABOCHON',
};

const CUT_ZH_MAP: Record<CutType, string> = {
  round: '圆形',
  cushion: '枕形',
  oval: '椭圆形',
  emerald: '祖母绿形',
  pear: '梨形',
  radiant: '雷迪恩形',
  marquise: '马眼形',
  princess: '公主方',
  tapered_baguette: '梯方',
  cabochon: '素面蛋面',
};

function formatShortMetal(metal: MetalInfo | undefined, fallback: string): string {
  if (metal?.id === 'pt950') return 'Pt 950';
  if (metal?.id === 'k18_white' || metal?.id === '18kw') return '18K WG';
  if (metal?.id === 'k18_yellow' || metal?.id === '18ky') return '18K YG';
  if (metal?.id === 'k18_rose' || metal?.id === '18kr') return '18K RG';
  if (metal?.id === 's925') return 'S925';
  return metal?.name_en || fallback;
}

function formatDateSlash(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}/${m}/${d}`;
}

export const DeliveryModal: React.FC<Props> = ({
  open,
  initialTab = 'sheet',
  onClose,
  build,
  mainGem,
  metal,
  snapshotDataUrl,
  blenderAvailable,
  blenderHeroUrl,
  blenderDualUrl,
  isRenderingBlender,
  onTriggerBlenderRender,
  onOpenDesktopBlender,
  onExportPhoto2400,
  onUpdateShrinkage,
  isPreparingDelivery = false,
}) => {
  const [tab, setTab] = useState<'sheet' | 'map' | 'card' | 'blender'>(initialTab);
  const [shrinkInput, setShrinkInput] = useState('1.5');
  const [photoBusy, setPhotoBusy] = useState(false);

  useEffect(() => {
    if (open) setTab(initialTab);
  }, [open, initialTab]);

  useEffect(() => {
    if (build) {
      setShrinkInput(build.spec.casting.shrinkage_pct.toFixed(1));
    }
  }, [build?.spec.casting.shrinkage_pct, build?.job_id]);

  if (!open || !build) return null;

  const { report, files, stone_map_svg } = build;
  const s = report.summary;
  const totalCost =
    report.reference_cost_cny.metal_with_loss +
    report.reference_cost_cny.setting_labor +
    report.reference_cost_cny.cad_and_wax;

  const cardHeroSrc = blenderHeroUrl || snapshotDataUrl;
  const shrinkVal = Number.isFinite(parseFloat(shrinkInput))
    ? Math.min(3.0, Math.max(0.0, parseFloat(shrinkInput)))
    : s.casting_shrinkage_pct;
  const scaleFactor = (1 + shrinkVal / 100).toFixed(4);
  const skuLabel = report.sku_code || build.sku_code || build.spec.sku_code || build.job_id.slice(0, 8).toUpperCase();

  const cutKey = build.spec.main_stone.cut;
  const cutEn = CUT_EN_MAP[cutKey] || String(cutKey).toUpperCase();
  const cutZh = CUT_ZH_MAP[cutKey] || String(cutKey);
  const gemEnUpper = (mainGem?.name_en || 'GEMSTONE').toUpperCase();
  const gemWatermark = mainGem?.name_en || 'Gemstone';
  const metalShort = formatShortMetal(metal, s.metal_name_zh);
  const dimText = `${build.spec.main_stone.width_x_mm.toFixed(1)}×${build.spec.main_stone.length_y_mm.toFixed(1)} MM`;
  const mainWeightCt = report.grouped_stones[0]?.total_carat;
  const todayStr = formatDateSlash();

  const hasTwoPagePng = Boolean(files.production_page1_png || files.production_page2_png);
  const zipUrl = files.production_zip || `/api/jobs/${build.job_id}/production_pack.zip`;
  const pdfUrl = files.production_pdf || `/api/jobs/${build.job_id}/production_drawing.pdf`;

  const handleShrinkChange = (raw: string) => {
    setShrinkInput(raw);
    const parsed = parseFloat(raw);
    if (Number.isFinite(parsed) && parsed >= 0 && parsed <= 3.0) {
      onUpdateShrinkage?.(Math.round(parsed * 10) / 10);
    }
  };

  const handleExportPhoto = async () => {
    if (!onExportPhoto2400) return;
    setPhotoBusy(true);
    try {
      await Promise.resolve(onExportPhoto2400());
    } finally {
      setPhotoBusy(false);
    }
  };

  const exportCustomizationCardPng = async () => {
    const canvas = document.createElement('canvas');
    canvas.width = 960;
    canvas.height = 1280;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Pure white 3:4 boutique card base
    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(0, 0, 960, 1280);

    // Top dark burgundy editorial frame (00:40 reference layout)
    const frameH = 740;
    const grad = ctx.createRadialGradient(480, 340, 40, 480, 370, 560);
    grad.addColorStop(0, '#5a1625');
    grad.addColorStop(0.55, '#330a13');
    grad.addColorStop(1, '#180408');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 960, frameH);

    // Subtle top editorial metadata bar
    ctx.font = '600 18px "Inter", "Helvetica Neue", Arial, sans-serif';
    ctx.fillStyle = 'rgba(248, 236, 224, 0.78)';
    ctx.textAlign = 'left';
    ctx.fillText('JEWELRYS STUDIO', 56, 56);
    ctx.textAlign = 'right';
    ctx.fillText(`${gemEnUpper}   ·   ${metalShort}`, 904, 56);

    // Delicate serif watermark behind the ring
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = 'rgba(246, 224, 198, 0.17)';
    ctx.font = 'italic 142px Georgia, "Times New Roman", serif';
    ctx.fillText(gemWatermark, 480, 375);
    ctx.restore();

    // Draw ring hero render (cover centered inside frame)
    if (cardHeroSrc) {
      await new Promise<void>((resolve) => {
        const img = new Image();
        img.crossOrigin = 'anonymous';
        img.onload = () => {
          const ratio = Math.min(820 / img.width, 580 / img.height);
          const isFullPhoto = Boolean(blenderHeroUrl);
          if (isFullPhoto) {
            const cover = Math.max(960 / img.width, frameH / img.height);
            const dw = img.width * cover;
            const dh = img.height * cover;
            ctx.save();
            ctx.beginPath();
            ctx.rect(0, 0, 960, frameH);
            ctx.clip();
            ctx.drawImage(img, (960 - dw) / 2, (frameH - dh) / 2, dw, dh);
            ctx.restore();
            // Subtle bottom/top vignette for crisp editorial text
            const topV = ctx.createLinearGradient(0, 0, 0, 120);
            topV.addColorStop(0, 'rgba(20, 4, 8, 0.55)');
            topV.addColorStop(1, 'rgba(20, 4, 8, 0)');
            ctx.fillStyle = topV;
            ctx.fillRect(0, 0, 960, 120);
            const botV = ctx.createLinearGradient(0, frameH - 130, 0, frameH);
            botV.addColorStop(0, 'rgba(20, 4, 8, 0)');
            botV.addColorStop(1, 'rgba(20, 4, 8, 0.62)');
            ctx.fillStyle = botV;
            ctx.fillRect(0, frameH - 130, 960, 130);
          } else {
            const dw = img.width * ratio;
            const dh = img.height * ratio;
            ctx.drawImage(img, (960 - dw) / 2, (frameH - dh) / 2 + 12, dw, dh);
          }
          resolve();
        };
        img.onerror = () => resolve();
        img.src = cardHeroSrc;
      });
    }

    // Re-draw crisp top & bottom editorial captions above image
    ctx.font = '600 18px "Inter", "Helvetica Neue", Arial, sans-serif';
    ctx.fillStyle = 'rgba(248, 236, 224, 0.86)';
    ctx.textAlign = 'left';
    ctx.fillText('JEWELRYS STUDIO', 56, 56);
    ctx.textAlign = 'right';
    ctx.fillText(`${gemEnUpper}   ·   ${metalShort}`, 904, 56);

    ctx.textAlign = 'left';
    ctx.font = '600 17px "Inter", "Helvetica Neue", Arial, sans-serif';
    ctx.fillStyle = 'rgba(248, 236, 224, 0.86)';
    ctx.fillText(cutEn, 56, frameH - 36);
    ctx.textAlign = 'right';
    ctx.fillText(dimText, 904, frameH - 36);

    // Bottom crisp pure-white specification card
    const rows: [string, string][] = [
      ['主石', `${mainGem?.name_zh || '主石'} · ${cutZh}${mainWeightCt ? `（约 ${mainWeightCt.toFixed(2)} ct）` : ''}`],
      ['主石尺寸', `${build.spec.main_stone.width_x_mm.toFixed(1)} × ${build.spec.main_stone.length_y_mm.toFixed(1)} × ${build.spec.main_stone.depth_mm.toFixed(1)} mm`],
      ['宝石合计', `共 ${s.total_stone_count} 颗 · ${s.total_carat.toFixed(2)} ct`],
      ['金属', s.metal_name_zh],
      ['金重', `约 ${s.metal_weight_g.toFixed(2)} g`],
      ['手寸', `HK ${s.hk_ring_size}#（内径 ${s.inner_diameter_mm.toFixed(2)} mm）`],
    ];

    let y = 824;
    for (let i = 0; i < rows.length; i++) {
      const [label, value] = rows[i];
      ctx.textAlign = 'left';
      ctx.fillStyle = '#73737a';
      ctx.font = '400 24px "PingFang SC", "Microsoft YaHei", sans-serif';
      ctx.fillText(label, 64, y);

      ctx.textAlign = 'right';
      ctx.fillStyle = '#141414';
      ctx.font = '600 24px "PingFang SC", "Microsoft YaHei", sans-serif';
      ctx.fillText(value, 896, y);

      if (i < rows.length - 1) {
        ctx.strokeStyle = '#ebebef';
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(64, y + 26);
        ctx.lineTo(896, y + 26);
        ctx.stroke();
      }
      y += 66;
    }

    // Subtle footer line
    ctx.strokeStyle = '#f0f0f2';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(64, 1196);
    ctx.lineTo(896, 1196);
    ctx.stroke();

    ctx.textAlign = 'center';
    ctx.fillStyle = '#9a9aa2';
    ctx.font = '400 18px "PingFang SC", "Microsoft YaHei", sans-serif';
    ctx.fillText(`Jewelrys Studio · ${todayStr} · 图为效果图，重量为估算，以成品为准`, 480, 1236);

    const link = document.createElement('a');
    link.download = `${report.preset_id}_${skuLabel}_定制卡.png`;
    link.href = canvas.toDataURL('image/png');
    link.click();
  };

  const singleDownloads: { key: string; label: string; url?: string }[] = [
    { key: 'stl', label: 'STL', url: files.casting_stl },
    { key: '3mf', label: '3MF', url: files.casting_3mf },
    { key: 'glb', label: 'GLB', url: files.finished_glb },
    { key: 'dxf', label: '线稿 DXF', url: files.stone_map_dxf },
    { key: 'csv', label: '石单 CSV', url: files.stone_bom_csv },
    { key: 'json', label: '设计文件 JSON', url: files.ring_spec_json },
  ];

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-card modal-delivery" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <strong style={{ fontSize: 15.5, color: '#141414' }}>交付中心 · {report.name_zh}</strong>
              <span className="sku-badge">{skuLabel}</span>
              {report.audit && (
                <span className={`qa-mini-badge ${report.audit.passed ? 'pass' : 'warn'}`}>
                  {report.audit.passed
                    ? `✓ ${report.audit.checks?.length || 11}项模检通过`
                    : '需工厂复核'}
                </span>
              )}
            </div>
            <div style={{ fontSize: 12, color: '#6b6b72', marginTop: 3 }}>
              成品净重 {s.metal_weight_g.toFixed(2)} g
              {report.casting_weight_g || s.casting_weight_g
                ? ` · 铸造约 ${(report.casting_weight_g ?? s.casting_weight_g ?? 0).toFixed(2)} g`
                : ''}
              {report.wax_weight_g || s.wax_weight_g
                ? ` · 蜡重约 ${(report.wax_weight_g ?? s.wax_weight_g ?? 0).toFixed(2)} g`
                : ''}{' '}
              · 耗时 {(build.build_ms / 1000).toFixed(2)}s
            </div>
          </div>
          <button className="btn" onClick={onClose}>
            <X size={15} /> 关闭
          </button>
        </div>

        <div className="modal-tabs">
          <button className={`modal-tab ${tab === 'sheet' ? 'active' : ''}`} onClick={() => setTab('sheet')}>
            交付总览 (图纸与下载)
          </button>
          <button className={`modal-tab ${tab === 'map' ? 'active' : ''}`} onClick={() => setTab('map')}>
            石位图 & BOM
          </button>
          <button className={`modal-tab ${tab === 'card' ? 'active' : ''}`} onClick={() => setTab('card')}>
            门店定制卡
          </button>
          <button className={`modal-tab ${tab === 'blender' ? 'active' : ''}`} onClick={() => setTab('blender')}>
            Blender 光追精修
          </button>
        </div>

        <div className="modal-body">
          {/* TAB 1: 交付总览 (2-column matching video 00:32) */}
          {tab === 'sheet' && (
            <div className="delivery-overview-grid">
              {/* Left 60%: Scrollable 2-page A4 Production Drawing Preview */}
              <div className="a4-preview-scroll">
                {isPreparingDelivery && !hasTwoPagePng ? (
                  <div className="a4-page-frame" style={{ padding: '44px 24px', textAlign: 'center' }}>
                    <div style={{ fontSize: 14, fontWeight: 600, color: '#141414', marginBottom: 8 }}>
                      正在按需生成双页 A4 生产图纸与 DXF 线稿…
                    </div>
                    <div style={{ fontSize: 12, color: '#6b6b72', lineHeight: 1.7 }}>
                      五视图工程标注 + 对称分色石位图 + 工厂打包 ZIP（约 2–4 秒，生成后自动缓存）。
                      <br />
                      您也可以先切换到「石位图 & BOM」或「门店定制卡」即时查看。
                    </div>
                  </div>
                ) : hasTwoPagePng ? (
                  <>
                    {files.production_page1_png && (
                      <div className="a4-page-frame">
                        <div className="a4-page-caption">第 1 页 · A4 五视图工程图与尺寸标注</div>
                        <img className="sheet-preview" src={files.production_page1_png} alt="生产图纸第1页 五视图" />
                      </div>
                    )}
                    {files.production_page2_png && (
                      <div className="a4-page-frame">
                        <div className="a4-page-caption">第 2 页 · 对称分色石位图与完整石单 BOM</div>
                        <img className="sheet-preview" src={files.production_page2_png} alt="生产图纸第2页 石位图与石单" />
                      </div>
                    )}
                  </>
                ) : (
                  <>
                    {files.production_sheet_png && (
                      <div className="a4-page-frame">
                        <div className="a4-page-caption">第 1 页 · 生产工程视图</div>
                        <img className="sheet-preview" src={files.production_sheet_png} alt="生产工程视图" />
                      </div>
                    )}
                    {stone_map_svg && (
                      <div className="a4-page-frame">
                        <div className="a4-page-caption">第 2 页 · 石位分布图</div>
                        <div className="svg-map-box" dangerouslySetInnerHTML={{ __html: stone_map_svg }} />
                      </div>
                    )}
                  </>
                )}
              </div>

              {/* Right 40%: Grouped action panel matching 00:32 */}
              <div className="delivery-actions-col">
                <div className="delivery-group">
                  <div className="delivery-group-title">给客户</div>
                  <button className="delivery-action-row" onClick={() => setTab('card')}>
                    <div className="delivery-action-icon">
                      <CreditCard size={17} />
                    </div>
                    <div className="delivery-action-copy">
                      <div className="delivery-action-name">定制卡</div>
                      <div className="delivery-action-desc">一张图：颗粒、主石、金属和手寸</div>
                    </div>
                    <span className="delivery-action-arrow">去导出</span>
                  </button>

                  <button
                    className="delivery-action-row"
                    onClick={handleExportPhoto}
                    disabled={!onExportPhoto2400 || photoBusy}
                  >
                    <div className="delivery-action-icon">
                      <Camera size={17} />
                    </div>
                    <div className="delivery-action-copy">
                      <div className="delivery-action-name">
                        {photoBusy ? '正在导出照片…' : '产品照片'}
                      </div>
                      <div className="delivery-action-desc">当前视角，长边 2400 像素</div>
                    </div>
                    <Download size={15} className="delivery-dl-icon" />
                  </button>
                </div>

                <div className="delivery-group">
                  <div className="delivery-group-title">给工厂</div>
                  <a className="delivery-action-row primary" href={zipUrl} download={`${skuLabel}_production_pack.zip`}>
                    <div className="delivery-action-icon dark">
                      <FileArchive size={17} />
                    </div>
                    <div className="delivery-action-copy">
                      <div className="delivery-action-name">生产资料包</div>
                      <div className="delivery-action-desc">图纸、铸造模型、净尺寸模型、线稿、石单与校验值</div>
                    </div>
                    <Download size={15} />
                  </a>

                  {pdfUrl ? (
                    <a className="delivery-action-row" href={pdfUrl} download={`${skuLabel}_生产图纸.pdf`}>
                      <div className="delivery-action-icon">
                        <FileText size={17} />
                      </div>
                      <div className="delivery-action-copy">
                        <div className="delivery-action-name">生产图纸</div>
                        <div className="delivery-action-desc">A4 两页 PDF，五视图与石位图</div>
                      </div>
                      <Download size={15} className="delivery-dl-icon" />
                    </a>
                  ) : (
                    files.production_sheet_png && (
                      <a className="delivery-action-row" href={files.production_sheet_png} download={`${skuLabel}_生产图纸.png`}>
                        <div className="delivery-action-icon">
                          <FileText size={17} />
                        </div>
                        <div className="delivery-action-copy">
                          <div className="delivery-action-name">生产图纸</div>
                          <div className="delivery-action-desc">高清 PNG 生产工程图纸</div>
                        </div>
                        <Download size={15} className="delivery-dl-icon" />
                      </a>
                    )
                  )}

                  <div className="shrinkage-inline-card">
                    <div className="shrinkage-inline-head">
                      <span>缩水补偿</span>
                      <label className="shrinkage-input-wrap">
                        <input
                          type="number"
                          min={0}
                          max={3}
                          step={0.1}
                          value={shrinkInput}
                          onChange={(e) => handleShrinkChange(e.target.value)}
                        />
                        <span>%</span>
                      </label>
                    </div>
                    <div className="shrinkage-inline-hint">
                      铸造模型放大到 <strong>{scaleFactor}</strong> 倍，以工厂实际收缩为准
                    </div>
                  </div>
                </div>

                <div className="delivery-group">
                  <div className="delivery-group-title">单项下载</div>
                  <div className="single-dl-grid">
                    {singleDownloads.map((item) =>
                      item.url ? (
                        <a key={item.key} className="single-dl-chip" href={item.url} download>
                          <span>{item.label}</span>
                          <Download size={12} />
                        </a>
                      ) : null,
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: 石位图 & BOM */}
          {tab === 'map' && (
            <div className="delivery-grid">
              <div className="svg-map-box" dangerouslySetInnerHTML={{ __html: stone_map_svg }} />
              <div>
                <h4 style={{ margin: '0 0 10px', fontSize: 14 }}>
                  分组配石清单（共 {s.total_stone_count} 颗 · {s.total_carat.toFixed(2)} ct）
                </h4>
                <table className="bom-table">
                  <thead>
                    <tr>
                      <th>编号区间</th>
                      <th>宝石 / 镶法</th>
                      <th>规格</th>
                      <th>颗数</th>
                      <th>总克拉</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.grouped_stones.map((row) => (
                      <tr key={row.id_range}>
                        <td><strong>{row.id_range}</strong></td>
                        <td>{row.gem_name_zh} · {row.setting_type}</td>
                        <td>{row.spec_mm}</td>
                        <td>{row.count}</td>
                        <td>{row.total_carat.toFixed(3)} ct</td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                <div className="bom-summary-box">
                  <div>
                    <strong>金属净重：</strong>{s.metal_name_zh} {s.metal_weight_g.toFixed(2)} g
                    {(report.casting_weight_g ?? s.casting_weight_g)
                      ? ` · 铸造约 ${(report.casting_weight_g ?? s.casting_weight_g ?? 0).toFixed(2)} g`
                      : ''}
                  </div>
                  <div style={{ marginTop: 4 }}>
                    <strong>工料参考：</strong>
                    金料(含损耗) ¥{report.reference_cost_cny.metal_with_loss} + 镶工 ¥{report.reference_cost_cny.setting_labor} + 起版 ¥{report.reference_cost_cny.cad_and_wax} ={' '}
                    <strong style={{ color: '#1e7e6c' }}>¥{totalCost.toLocaleString()}</strong>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 3: 门店定制卡 3:4 (00:38–00:41) */}
          {tab === 'card' && (
            <div className="card-preview-wrap">
              <div className="boutique-card-34">
                <div className="boutique-hero-34">
                  <div className="boutique-hero-top">
                    <span>JEWELRYS STUDIO</span>
                    <span>{gemEnUpper} · {metalShort}</span>
                  </div>
                  <div className="boutique-hero-wm">{gemWatermark}</div>
                  {cardHeroSrc && <img src={cardHeroSrc} alt="Ring Preview" className={blenderHeroUrl ? 'cover' : 'contain'} />}
                  <div className="boutique-hero-bot">
                    <span>{cutEn}</span>
                    <span>{dimText}</span>
                  </div>
                </div>
                <div className="boutique-specs-34">
                  <div className="spec-kv">
                    <span>主石</span>
                    <span>
                      {mainGem?.name_zh || '主石'} · {cutZh}
                      {mainWeightCt ? `（约 ${mainWeightCt.toFixed(2)} ct）` : ''}
                    </span>
                  </div>
                  <div className="spec-kv">
                    <span>主石尺寸</span>
                    <span>
                      {build.spec.main_stone.width_x_mm.toFixed(1)} × {build.spec.main_stone.length_y_mm.toFixed(1)} × {build.spec.main_stone.depth_mm.toFixed(1)} mm
                    </span>
                  </div>
                  <div className="spec-kv">
                    <span>宝石合计</span>
                    <span>共 {s.total_stone_count} 颗 · {s.total_carat.toFixed(2)} ct</span>
                  </div>
                  <div className="spec-kv">
                    <span>金属</span>
                    <span>{s.metal_name_zh}</span>
                  </div>
                  <div className="spec-kv">
                    <span>金重</span>
                    <span>约 {s.metal_weight_g.toFixed(2)} g</span>
                  </div>
                  <div className="spec-kv">
                    <span>手寸</span>
                    <span>HK {s.hk_ring_size}#（内径 {s.inner_diameter_mm.toFixed(2)} mm）</span>
                  </div>
                  <div className="boutique-card-footer">
                    Jewelrys Studio · {todayStr} · 图为效果图，重量为估算，以成品为准
                  </div>
                </div>
              </div>

              <div style={{ paddingTop: 8 }}>
                <h3 style={{ margin: '0 0 8px', fontSize: 18 }}>3:4 客户定制确认卡</h3>
                <p style={{ fontSize: 13, color: '#6b6b72', lineHeight: 1.7, margin: '0 0 20px' }}>
                  一键生成 960×1280 竖版门店定制卡 PNG。顶部暗酒红高级珠宝展台自动展示宝石英文水印、切工与实测尺寸；如已生成 Blender 光追精修图，将自动用作封面图。
                </p>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10, maxWidth: 320 }}>
                  <button className="btn btn-obsidian" style={{ justifyContent: 'center', padding: '10px 16px' }} onClick={exportCustomizationCardPng}>
                    <Download size={15} /> 下载 3:4 定制卡 PNG (960×1280)
                  </button>
                  {onExportPhoto2400 && (
                    <button className="btn" style={{ justifyContent: 'center', padding: '10px 16px' }} onClick={handleExportPhoto} disabled={photoBusy}>
                      <Camera size={15} /> {photoBusy ? '导出中…' : '导出当前视角 2400px 产品照片'}
                    </button>
                  )}
                  {blenderAvailable && !blenderHeroUrl && (
                    <button className="btn btn-teal-soft" style={{ justifyContent: 'center', padding: '10px 16px' }} onClick={onTriggerBlenderRender} disabled={isRenderingBlender}>
                      <Sparkles size={15} /> {isRenderingBlender ? 'Blender 光追渲染中…' : '用 Blender 光追图升级封面'}
                    </button>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* TAB 4: Blender 光追精修 */}
          {tab === 'blender' && (
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
                <div>
                  <strong style={{ fontSize: 14 }}>Blender Cycles OptiX GPU 影棚光追精修</strong>
                  <div style={{ fontSize: 12, color: '#6b6b72', marginTop: 2 }}>
                    自动挂载色散钻石、Beer-Lambert 有色宝石体积吸收与镜面金属棚拍灯光（约 15 秒出图）
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    className="btn btn-obsidian"
                    onClick={onTriggerBlenderRender}
                    disabled={!blenderAvailable || isRenderingBlender}
                  >
                    <Sparkles size={15} /> {isRenderingBlender ? 'OptiX 光追渲染中 (~15s)…' : '一键生成光追精修图'}
                  </button>
                  <button className="btn" onClick={onOpenDesktopBlender} disabled={!blenderAvailable}>
                    <ExternalLink size={15} /> 在桌面 Blender 中打开
                  </button>
                </div>
              </div>

              {blenderHeroUrl ? (
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
                  <div>
                    <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6, color: '#141414' }}>成品商业精修图</div>
                    <img className="sheet-preview" src={blenderHeroUrl} alt="Blender Hero Render" />
                  </div>
                  {blenderDualUrl && (
                    <div>
                      <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6, color: '#141414' }}>
                        成品版 vs 倒模版（+{s.casting_shrinkage_pct}% 缩水）同框对比
                      </div>
                      <img className="sheet-preview" src={blenderDualUrl} alt="Blender Dual Render" />
                    </div>
                  )}
                </div>
              ) : (
                <div className="empty-blender-box">
                  点击右上角「一键生成光追精修图」，即可实时调用本机 GPU 为当前定制款式渲染商业级大片。
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
