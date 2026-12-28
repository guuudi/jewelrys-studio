# MeetJewelry Studio · 参数化珠宝设计、物理光追展示与工厂下版工作台 (v4.0)

> 一人一台电脑，打通「客户接待谈单 → 参数化 3D 实时建模 → 物理光学棚拍展示 → 成品/倒模双模核验 → 工厂 A4 双页工程图/石位图/BOM/倒模 STL 一键下版」全链路本地 Web 工作台。

---

## 1. 项目当前里程碑与进度总览

当前版本：**v4.0（全链路打通 · 24/24 预设 10/10 QA 全通过 · WebGL 物理半空间光追已上线）**

| 模块 | 状态 | 核心交付与验收指标 |
|---|---|---|
| **Python 参数化 CAD 内核 (`v4`)** | 已完成并验收 | `Shapely` + `Manifold3D` + `ezdxf`；支持 8 种切工、55 种物理宝石、37 档港码半号 (`6.0–24.0`)、RMF 双反射扫掠戒臂、双轨法向切割第一象限镜像梯方算法、10 项工厂级 QA（含石-金禁区 SDF 检测）。**24/24 内置预设 100% 通过 10/10 QA**（0 穿模、0 非流形、单连通体、内壁 0 入侵）。 |
| **WebGL 实时物理宝石渲染 (`v6`)** | 已完成并验收 | 按《宝石光学物理与图形学渲染底层原理手册 v2.0》重构：`extractConvexPlanesFromGeometry` 从实时 CAD 网格提取 `uPlanes[96]` 半空间平面；GLSL 逐像素执行 7 跳凸多面体解析求交、Sellmeier/Cauchy 三通道 RGB 独立折射色散、真实毫米级 Beer-Lambert 体积吸收、多色性/双折射/荧光/薄膜干涉/欧泊衍射；接入高对比黑旗棚拍 HDR `HalfFloatType` CubeMap。 |
| **前端奢华工作台 UI & 状态同步** | 已完成并验收 | React 18 + Three.js 0.170；7-Tab 图标导航栏、24 款浅灰棚拍预设图库、55 种宝石筛选盘、撤回/重做、方案持久化保存；顶栏 SKU 与 3D 画布原子同步（`AbortController` + 单调 `buildSeqRef`）；50/50 滑动帘 `成品\|倒模` 对比、正视工程图模式 + 实时 2D 尺寸标注、2400px 渲染图导出、3:4 定制单卡片。 |
| **工厂下版图纸与数据包导出** | 已完成并验收 | 2 页 A4 横版 PDF (`production_drawing.pdf`) + 高清 PNG (`page1`/`page2`)：第 1 页含 5 视图、正/侧尺寸标注与 `MJ-XXXXXXXX` 标题栏（净金/毛金/蜡重 `0.96 g/cm³`、10/10 QA 摘要）；第 2 页含双色对称石位图（直接读取 3D 精确 4 角点绘制）、戒臂展开、倒模缩略与按 0.05 mm 归并的直梯方/锥形梯方分组 BOM；支持一键 `production_pack.zip` 打包。 |
| **Blender 5.3.1 OptiX GPU 棚拍管线** | 已完成并验收 | 24/24 预设已完成 Blender bmesh 拓扑复检（0 非流形边、0 坏邻接边）并产出浅灰棚拍目录缩略图；支持后台动态触发 Cycles OptiX 高精渲染及一键在桌面 Blender 中打开 `.blend` 棚拍工程；已产出主推款 360° 展示视频 (`showcase_turntable.mp4`)。 |
| **项目级 Agent Skill 知识库** | 已同步至 v4 | `.agents/skills/jewelry-parametric-cad/` 已沉淀全部参数化建模、物理光学渲染、配石排布、工厂倒模与验收规范。 |

---

## 2. 环境约定与快速启动

### 2.1 严格零 C 盘原则（务必遵守）

本项目所有 Python 虚拟环境、依赖、临时目录与缓存**均严格隔离在项目目录内**，禁止向 `C:\` 写入或安装依赖：

- Python 虚拟环境：`.venv\Scripts\python.exe`（Python 3.12，禁止在 Windows 终端直接调用裸 `python`）
- 临时目录与缓存：`.cache\tmp`、`MPLCONFIGDIR=.cache\matplotlib`、`npm_config_cache=.cache\npm`
- 本地 Blender 可执行文件：`D:\Blender\blender.exe`（通过环境变量 `BLENDER_PATH` 指定）

### 2.2 一键启动工作台

在项目根目录（`d:\Gemini\珠宝建模设计`）打开 PowerShell：

```powershell
# 直接启动生产模式（后端托管已构建的前端 dist，默认 http://127.0.0.1:8765）
.\start_app.ps1

# 如修改了前端源码，加 -RebuildFrontend 自动执行 tsc + vite build 后启动
.\start_app.ps1 -RebuildFrontend

# 自定义端口
.\start_app.ps1 -Port 8800
```

启动后浏览器访问：`http://127.0.0.1:8765`

### 2.3 常用研发与验证命令（PowerShell 5.1）

```powershell
# 1) 全量 24 款预设 CAD 10/10 QA 回归审计（约 3~4 分钟）
$proj = 'd:\Gemini\珠宝建模设计'
$env:TEMP = "$proj\.cache\tmp"; $env:TMP = "$proj\.cache\tmp"; $env:MPLCONFIGDIR = "$proj\.cache\matplotlib"; $env:PYTHONUTF8 = '1'
& "$proj\.venv\Scripts\python.exe" "$proj\backend\cad\audit_all_presets.py"

# 2) 全量 24 款预设 Blender 5.3.1 OptiX 拓扑复检与目录缩略图批量渲染（约 72 秒）
& 'D:\Blender\blender.exe' -b --factory-startup --python "$proj\backend\blender\polish_all_presets.py"

# 3) 仅校验前端 TypeScript 类型与打包
Push-Location "$proj\frontend"
$env:npm_config_cache = "$proj\.cache\npm"
npx tsc --noEmit
npm run build
Pop-Location

# 4) 前端 Vite 热更新开发模式（需同时保持 8765 后端运行）
Push-Location "$proj\frontend"; npm run dev; Pop-Location
```

---

## 3. 项目目录结构

```text
d:\Gemini\珠宝建模设计\
├── README.md                                              # 本交接文档
├── start_app.ps1                                          # 一键启动脚本（自动隔离 .cache 零 C 盘写入）
├── .gitignore                                             # 忽略 .venv / .cache / node_modules / output
│
├── backend/                                               # FastAPI 后端 + 参数化 CAD + Blender 管线
│   ├── requirements.txt                                   # 项目级 Python 依赖清单
│   ├── cli_demo.py                                        # 命令行单款建模演示脚本
│   ├── api/
│   │   └── server.py                                      # FastAPI v4.0 主服务（构建缓存/图纸/ZIP/方案CRUD/Blender触发）
│   ├── cad/
│   │   ├── schema.py                                      # RingSpec 全量参数数据模型（含 SKU / 切工 / 围镶 / 爪托 / 戒臂）
│   │   ├── materials.py                                   # 55 种宝石物理光学库 + Sellmeier/Cauchy 色散 + 37 档港码半号表 + 贵金属密度
│   │   ├── gems.py                                        # 8 种标准刻面切工 + 锥形梯方精确 B-Rep/网格生成器
│   │   ├── layout_solver.py                               # 排石求解器（含双轨法向切割第一象限镜像梯方算法 & 防碰撞检查）
│   │   ├── ring_builder.py                                # 3D 布尔装配（RMF 戒臂、5 种镂空花篮、主石底部净空切削、成品+1.5%缩水倒模）
│   │   ├── mesh_audit.py                                  # 10 项工厂级 QA 校验（含石-金禁区 SDF、底尖净空 ≥0.50mm、非流形与亏格）
│   │   ├── drawing_export.py                              # A4 双页 PDF/PNG 工厂工程图 + 双色对称 DXF/SVG 石位图 + 分组 BOM + ZIP
│   │   ├── presets.py                                     # 24 款内置高精预设（单石/围镶/三石/五石/七石/满钻/梯方等）
│   │   └── audit_all_presets.py                           # 24 预设全量 10/10 QA 自动化回归脚本
│   └── blender/
│       ├── polish_all_presets.py                          # 批量 bmesh 拓扑复检 + Cycles OptiX 浅灰棚拍图 & 精修 GLB
│       ├── render_dynamic.py                              # 单款动态任务 OptiX 棚拍渲染（酒红奢华主图 + 双模对比 + .blend）
│       ├── render_jewelry_studio.py                       # 经典棚拍场景搭建脚本
│       └── render_showcase_video.py                       # 360° 转盘展示视频渲染脚本
│
├── frontend/                                              # React 18 + TypeScript + Three.js 工作台
│   ├── package.json                                       # v4.0.0 前端工程配置
│   ├── dist/                                              # 生产构建产物（由 server.py 直接托管）
│   └── src/
│       ├── types.ts                                       # 前后端共享 TypeScript 类型定义
│       ├── App.tsx                                        # 工作台主状态机（AbortController 原子同步、7-Tab、Undo/Redo、方案管理）
│       ├── styles.css                                     # 奢华暗色/浅色工程双主题样式表
│       ├── viewer/
│       │   ├── gemMaterials.ts                            # 物理半空间 7 跳光追宝石 Shader (v6) + 副石双路径材质
│       │   └── jewelryStudio.ts                           # 高对比黑旗棚拍 HDR Light-Tent CubeMap + PMREM + 定制海报合成器
│       └── components/
│           ├── JewelryViewport3D.tsx                      # 3D 舞台（GLB 原子加载、50/50 成品|倒模滑动帘、正视工程模式、2400px 截图）
│           ├── DimensionOverlay2D.tsx                     # 正视模式实时投影 2D 工程尺寸标尺层
│           ├── DeliveryModal.tsx                          # 工厂下版交付弹窗（A4 双页预览、石位图、BOM、ZIP/STL/3MF/PDF 下载）
│           └── VideoModal.tsx                             # 360° 棚拍展示视频播放弹窗
│
├── .agents/skills/jewelry-parametric-cad/                 # 已沉淀的 AI 协作 Skill 规范（v4）
│   ├── SKILL.md
│   └── references/
│       ├── gem-faceting-and-optics.md                     # 宝石切工与物理光学标准
│       ├── settings-halos-and-prongs.md                   # 围镶/梯方双轨算法/花篮爪托规范
│       ├── shanks-and-pave.md                             # RMF 戒臂与密钉微镶规范
│       └── factory-casting-and-export.md                  # 工厂倒模、SDF QA 与 A4 图纸规范
│
├── output/                                                # 本地运行与预渲染产物（已纳入 .gitignore）
│   ├── presets_v3/                                        # 24 款预设预渲染缩略图、精修 GLB、audit_summary.json、blender_polish_report.json
│   ├── spinel_double_halo_7x8/                            # 主推款 360° 展示视频与棚拍参考包
│   └── jobs/                                              # 按 RingSpec SHA-1 哈希缓存的实时构建任务包
│
├── .venv/ & .cache/                                       # 项目本地 Python 环境与缓存（严格零 C 盘）
│
└── [参考规范与目标验收素材（根目录）]
    ├── Screenrecording_20261227_164639..mp4               # 目标 UI/交互/图纸验收参考视频
    ├── 宝石光学物理与图形学渲染底层原理手册_v2.docx          # 光学物理底稿（Word）
    ├── v2_0.md                                            # 光学物理底层原理手册（Markdown 提取版）
    └── jewelry_parametric_modeling_and_engineering_manual_v1.md # 参数化 CAD 与工业制造手册
```

---

## 4. 核心工程架构与关键技术实现

### 4.1 参数化 CAD 核心算法与 10/10 工厂级 QA

1. **双轨法向切割第一象限镜像梯方算法**（`backend/cad/layout_solver.py`）：
   - 彻底禁止对枕形轮廓做等比缩放；外轨与中线轨由内轨沿精确单位外法线等距偏移 `C_out = C_in + L_B * N`，锁死全圈径向长度误差为 `0.0000 mm`（例如恒定 `2.0000 mm`）。
   - 仅在第一象限（12 点至 3 点）沿中线轨按弧长均分 6 段，保证 12/3/6/9 点严格落在对称轴缝隙，其余三象限精确镜像。
   - 左右侧边严格平行于端点法线 `N(s_i)`、`N(s_{i+1})` 并沿切线内缩 `g/2`（恒定缝宽 `g = 0.12 mm`），相邻侧边平行误差 `< 10^-6 deg`；以角平分线 `b_i = normalize(N(s_i) + N(s_{i+1}))` 为主轴截出对称等腰梯方，内端最小宽度校验 `>= 0.75 mm`。
   - 2D 石位图与 BOM 直接消费 3D 求解输出的每颗宝石 4 角点坐标，并在 0.05 mm 容差内自动归并拆分为「直梯方」与「锥形梯方」。
2. **石-金禁区 SDF 防穿模与底部净空**（`backend/cad/ring_builder.py`、`mesh_audit.py`）：
   - 戒臂采用 Wang et al. (2008) 双反射 RMF 标架扫掠；主石花篮通过 `_build_main_pavilion_clearance_cutter` 凸包布尔切除消除亭部金属穿模。
   - 10 项 QA 指标：水密流形、金属单连通体、0 非流形边、宝石 3D 零穿模、指圈内壁入侵 `<= 0.05 mm`、戒底最小壁厚 `>= 1.10 mm`、主爪比例 `7%–32%`、倒模缩水 `0%–3%`、主石底尖净空 `>= 0.50 mm`、石-金禁区 SDF 穿透 `<= 0.05 mm`。
   - **当前基线**：`output/presets_v3/audit_summary.json` 记录 **24/24 款预设 10/10 PASS**；`blender_polish_report.json` 记录 **24/24 款成品与倒模 bmesh 均 0 非流形边、0 坏邻接边**。

### 4.2 WebGL 真实物理宝石光追渲染链路（按 `v2_0.md` 实现）

为彻底消除早期“双壳 `MeshStandardMaterial` + 伪散列火彩 + 固定标量光程”的假映射问题，v4 主石已全面切换为真实凸多面体解析半空间光追 Shader：

1. **实时凸多面体半空间提取**（`frontend/src/viewer/gemMaterials.ts`）：
   - 加载任意主石 CAD 网格后，`splitDisconnectedGeometryComponents` 与 `extractConvexPlanesFromGeometry`（L464）实时将网格刻面去重归并为最多 `MAX_GEM_PLANES = 96` 条局部毫米空间半空间平面 `uPlanes[96]` (`vec4(nx, ny, nz, d_mm)`) 与几何中心 `uGemCenterLocal`。
2. **7 跳解析求交 + 三通道色散 + 真实毫米级 Beer-Lambert**（`createRayTracedGemMaterial`, L944, `shaderKey: 'gem-raytrace-v6-halfspace-7bounce'`）：
   - 精确非偏振菲涅耳反射（`exactFresnelAirToGem` / `exactFresnelGemToAir`，对应手册 Eq. 1.2）。
   - `intersectConvexGem`（L696）对 `uPlanes[96]` 执行精确凸多面体求交 `tMin = min_{n·r > 0} (d - n·o) / (n·r)`，最多迭代 **`MAX_RAY_BOUNCES = 7`** 次内部全反射/折出（手册 Ch. 6.1）。
   - `traceSpectralChannel`（L724）对红/绿/蓝（656.3 / 546.1 / 486.1 nm）三条独立 Snell 折射光线按 Sellmeier/Cauchy 精确折射率 `uIorRGB` 独立追踪，实现真实色散火彩。
   - 每次内部弹跳按真实毫米步长 `tHit` 累加 `totalPathMm` 与体积衰减 `exp(-sigma * tHit)`（`uSigmaA = -ln(T_ref) / 9.5 mm`），并集成多色性（Eq. 2.3）、双折射 e 光追踪（Weidlich & Wilkie Ch. 3）、BBRRDF 荧光（Eq. 5.1）、Airy 薄膜干涉（Eq. 4.1）、改良布拉格欧泊变彩（Eq. 4.2）及 ACES 色调映射。
   - `bindRayTracedGemTransform`（L1052）在每帧 `onBeforeRender` 同步 `uLocalToWorldRot` / `uWorldToLocalRot` 正交旋转矩阵。
   - 副石/梯方使用 `createMeleeGemMaterial`（L1177）基于同一张 `uStudioCubeMap` 做双路径 1+2 跳 Snell 折射与真实 mm Beer-Lambert。
3. **高对比黑旗棚拍 HDR 环境贴图**（`frontend/src/viewer/jewelryStudio.ts`, `buildJewelryStudioRig`, L25）：
   - 实时渲染 `256×256` 带 mipmap 的 `HalfFloatType` `WebGLCubeRenderTarget`，包含顶部柔光箱 + 纯黑中缝隔板 (`0.006`)、360° 8 组交替 `12–15x` 高亮灯条与 `0.008` 纯黑负补光旗板、以及 `17–22x` 点状冠部强光点；同时派生 `cubeMap`（供光追宝石无模糊采样）与 `pmremEnv`（供铂金/K 金镜面 PBR 反射）。
4. **运行时实时遥测探针**：
   - 页面挂载 `window.__MEETJEWELRY_OPTICS__`，打开浏览器控制台即可核查当前主石的 `sku`、`shaderKey`、`planeCount`、`maxBounces`、`iorRGB`、`sigmaA`、`cut`、`dimensionsMm` 及 `hasBlackFlagCubeMap`。

### 4.3 顶栏 SKU 与 3D 画布原子同步机制

- `frontend/src/App.tsx`：引入 `AbortController` + 单调递增 `buildSeqRef`（L535–565）杜绝并发切换预设导致的旧响应覆盖；派生原子提交态 `renderedSpec = build?.spec`、`renderedSku`、`renderedMainGem`、`renderedMetal`（L812–820），并在顶栏提供实时 `.topbar-sku-badge`（构建中显示琥珀色「同步中」，落地后与舞台胶囊、交付弹窗 SKU 100% 一致）。
- `frontend/src/components/JewelryViewport3D.tsx`：引入 `finishedLoadSeqRef`（L616）与 `castingLoadSeqRef`，确保 GLB 网格、实时提取的 `uPlanes[96]`、光学 uniform 与 2D 尺寸标注在同一帧原子替换。

---

## 5. 后端 API 接口速查 (`backend/api/server.py`)

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/health` | 健康检查、版本号、Blender 可用状态、展示视频地址 |
| `GET` | `/api/catalog` | 获取 24 款预设、缩略图 URL、55 种宝石光学库、贵金属库、37 档港码半号表 |
| `POST` | `/api/layout` | 轻量排石试算（`<50ms`，不执行 3D 布尔，返回总颗数/总克拉/尺寸/告警） |
| `POST` | `/api/build` | 完整双模 CAD 构建（按 `RingSpec` SHA-1 缓存）：输出成品/倒模 GLB/STL/3MF、DXF/SVG、BOM、A4 双页 PDF/PNG、ZIP |
| `GET` | `/api/jobs/{job_id}/production_pack.zip` | 下载该款工厂全套下版压缩包（以 `{SKU}_production_pack.zip` 命名） |
| `GET/POST/DELETE` | `/api/schemes` & `/api/schemes/{id}` | 用户定制方案持久化增删改查（存储于 `output/schemes.json`） |
| `POST` | `/api/render-blender/{job_id}` | 后台触发本地 Blender 5.3.1 Cycles OptiX 高精棚拍渲染 |
| `POST` | `/api/open-blender/{job_id}` | 一键在桌面端 Blender GUI 中打开该任务 `.blend` 工程 |
| `GET` | `/api/presets_v3/{preset_id}/{file}` | 访问 24 款预渲染缩略图与精修 GLB |

---

## 6. 交接注意事项与后续演进建议（Roadmap）

### 6.1 已知边界与注意事项

1. **Git 仓库尚未初始化**：当前目录尚无 `.git`，交接后如需团队协作，建议执行 `git init`（`.gitignore` 已提前配置好，会安全排除 `.venv`、`.cache`、`node_modules`、`output` 等大体积目录）。
2. **预渲染二进制资产位置**：`output/presets_v3/`（约 350 MB，含 24 款缩略图与精修 GLB）与 `output/spinel_double_halo_7x8/showcase_turntable.mp4`（41 MB）被 `.gitignore` 排除，跨机器部署时请一并拷贝或运行第 2.3 节批量重建命令重新生成。
3. **动态 Blender 渲染为同步阻塞调用**：`/api/render-blender/{job_id}` 当前为同步 `subprocess.run`（超时 180s），适合单机个人使用；若未来面向多人并发，应改造为后台任务队列 + 轮询/WebSocket 推送。
4. **单机方案存储**：`/api/schemes` 当前写入本地 `output/schemes.json`（带线程锁），多用户部署时建议迁移至 SQLite / PostgreSQL。
5. **非主石（副石/梯方）着色层级**：主石已运行完整 96 平面 7 跳半空间光追；配石/梯方出于 60fps 实时帧率考量采用双路径 1+2 跳折射近似（已共用同一高对比黑旗 CubeMap 与真实 mm Beer-Lambert），后续如需对大颗粒三石侧石开启独立半空间光追，已在 `JewelryViewport3D.tsx` 预留 `splitDisconnectedGeometryComponents` 拆体能力。

### 6.2 推荐下一阶段开发重点

- **多品类扩展**：复用当前 `gems.py` / `layout_solver.py` / `mesh_audit.py` / `gemMaterials.ts` 管线，扩展吊坠（Pendant）、耳钉（Stud/Halo Earring）与手链参数化模板。
- **戒臂内壁刻字（Laser Engraving）与真金克重精算**：在 `ring_builder.py` 增加内圈曲面文字布尔刻槽与自定义公差设置。
- **报价单与客户确认单闭环**：接入实时金价/石价配置表，在 3:4 定制卡片与 A4 工程单中自动输出参考报价区间。
- **无 Blender 环境的云端出图兜底**：当服务器无本地 GPU Blender 时，自动降级为前端 2400px 物理光追多角度截图合成。

---

## 7. 交接验收自检清单

接手后可按以下 4 步在 2 分钟内完成端到端健康核验：

1. 启动服务：`.\start_app.ps1`，确认 `http://127.0.0.1:8765/api/health` 返回 `"status": "ok", "version": "4.0.0"`。
2. 打开 `http://127.0.0.1:8765`，切换至少 3 款预设，确认顶栏 `MJ-XXXXXXXX`、舞台规格胶囊与「一键下版」弹窗三处 SKU 100% 一致，且浏览器控制台 0 报错。
3. 在浏览器控制台执行 `window.__MEETJEWELRY_OPTICS__`，确认 `shaderKey === 'gem-raytrace-v6-halfspace-7bounce'`、`maxBounces === 7`、`planeCount > 0`、`hasBlackFlagCubeMap === true`。
4. 点击「一键下版」，抽检 A4 第 1/2 页 PNG、石位图与 `production_pack.zip` 下载，确认 10/10 QA 指标全绿。
