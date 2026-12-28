# 宝石内部镜面反射、漫反射与计算机光学模拟技术调研文档 v1.0

* **适用模块**：MeetJewelry 轨道 A（`frontend/src/viewer/gemMaterials.ts`、`jewelryStudio.ts` 及离线光追校验）
* **核心目标**：系统梳理计算机图形学与宝石光学领域中关于**内部镜面反射（全内反射 / 色散）**与**内部漫反射（体散射 / 次表面散射 / 包裹体散射）**的权威学术论文、数学模型与开源项目，为实时 WebGL 着色器与离线光谱渲染提供物理依据。

---

## 一、 核心学术论文索引（Google Scholar / SIGGRAPH / ACM TOG）

真实宝石的光学表现极少是“纯镜面”或“纯漫反射”，而是**界面镜面折射/全内反射**与**内部体积吸收/散射/波动干涉**的耦合结果。以下按物理机制分类整理核心文献：

### 1. 内部镜面反射、全内反射（TIR）与色散（适用于钻石、刚玉、尖晶石）

1. **Guy, S., & Soler, C. (2004).** *"Graphics Gems Revisited: Fast and Physically-Based Rendering of Gemstones."* **ACM SIGGRAPH 2004 / ACM Transactions on Graphics (TOG)**.
   * **核心贡献**：宝石实时/交互式物理渲染的奠基论文。系统提出了在 GPU 上高效模拟刻面宝石内部多次全内反射（Total Internal Reflection, TIR）、色散（Dispersion）以及单轴晶体双折射（Birefringence）的加速算法。
   * **工程价值**：证明了利用凸多面体半空间解析求交（无需复杂 BVH）即可在实时帧率下完成高阶内部反射追踪，正是 MeetJewelry 当前 `uPlanes` 管线的理论源头。

2. **Weidlich, A., & Wilkie, A. (2008).** *"Realistic Rendering of Birefringency in Uniaxial Crystals."* **ACM Transactions on Graphics (TOG) / SIGGRAPH**.
   * **核心贡献**：深入研究了方解石、锆石、碧玺、刚玉等非均质宝石内部寻常光（O-ray）与非常光（E-ray）的分裂路径与偏振态演化。
   * **工程价值**：用于解释为何高双折射率宝石（如锆石、橄榄石）在放大观察时亭部刻面棱线会出现“重影（Doubling）”以及柔和的内部光晕。

3. **Sun, Y., Fracchia, F. D., Drew, M. S., & Calvert, T. W. (2000).** *"A Spectrally Based Framework for Realistic Image Synthesis."* **The Visual Computer**.
   * **核心贡献**：提出了基于连续光谱采样而非传统 RGB 三通道的色散与吸收渲染框架，避免钻石火彩在 RGB 渲染中出现生硬的“红绿蓝三色条纹断层”。

### 2. 内部漫反射、次表面散射（SSS）与包裹体体散射（适用于祖母绿、翡翠、白欧泊、月光石、矢车菊蓝宝）

在物理光学中，宝石内部并不存在传统意义上的“表面漫反射”，我们肉眼看到的柔和丝绒感、乳白感与内部泛光，本质上是光线在宝石内部**参与介质（Participating Media）**中撞击微小包裹体（如金红石丝、液态包体、晶粒边界）后发生的**单次与多次体散射（Volume Scattering）**。

4. **Jensen, H. W., Marschner, S. R., Levoy, M., & Hanrahan, P. (2001).** *"A Practical Model for Subsurface Light Transport."* **ACM SIGGRAPH 2001**.
   * **核心贡献**：提出了经典的偶极子近似模型（Dipole BSSRDF），将光线进入半透明介质内部后经过海量次散射再从另一点射出的复杂过程，简化为解析漫反射剖面 $R_d(r)$。
   * **工程价值**：白欧泊、翡翠、玉髓、月光石等高散射半透明宝石的“温润感”与“边缘透光感”均源于此模型（及其后续改进的 Better Dipole / Random-Walk SSS）。

5. **Dorsey, J., Edelman, A., Jensen, H. W., Legakis, J., & Pedersen, H. K. (1999).** *"Modeling and Rendering of Weathered Stone."* **ACM SIGGRAPH 1999**.
   * **核心贡献**：将天然矿石建模为由透明晶粒构成的参与介质，利用蒙特卡洛次表面光线追踪（Monte Carlo Subsurface Ray Tracing）模拟光线在矿物内部穿行时按指数分布 $\tau = -\ln(\xi)$ 触发散射事件的物理过程。
   * **工程价值**：非常适合模拟祖母绿“花园（Jardin）”或羊脂玉/翡翠内部非均匀棉絮的局部漫反射。

6. **Kautz, J., et al. (2003).** *"Efficient Rendering of Local Subsurface Scattering."* **Pacific Graphics 2003**.
   * **核心贡献**：探讨了在硬件加速（GPU）下对局部次表面散射进行实时近似的方法，为 WebGL 中模拟月光石、白欧泊的轻量化内部漫散射提供了低开销思路。

### 3. 波动光学：薄膜干涉、衍射与荧光（适用于欧泊、月光石、拉长石、红宝石/尖晶石）

7. **Belcour, L., & Barla, P. (2017).** *"A Practical Extension to Microfacet Theory for the Modeling of Varying Iridescence."* **ACM Transactions on Graphics (TOG) / SIGGRAPH 2017**.
   * **核心贡献**：提出了在 RGB 渲染器中高效近似薄膜干涉（Airy Summation）的解析扩展模型，无需昂贵的光谱积分即可精确还原随视角变化的干涉色移。
   * **工程价值**：是轨道 A 重构**月光石晕彩（Adularescence）**与**拉长石变彩（Labradorescence）**的核心数学武器。

8. **Belcour, L., Fichet, A., & Barla, P. (2025).** *"A Fluorescent Material Model for Non-Spectral Editing & Rendering."* **arXiv:2505.19672**.
   * **核心贡献**：解决了非光谱（RGB）引擎中模拟荧光重辐射（短波紫外/蓝光吸收后向长波红光发射）的难题，提出简化单高斯荧光模型。
   * **工程价值**：可用于还原**鸽血红宝石**与**绝地武士红尖晶石**在强光下内部仿佛“自发光”的艳丽霓虹感。

---

## 二、 宝石内部镜面与漫反射耦合的计算机模拟核心方程

在编写 MeetJewelry 的光学 Shader 时，光线进入宝石后的能量演化由以下三组方程联合控制：

### 1. 镜面路径：全内反射与 Beer-Lambert 毫米级体积吸收
光线在刻面间经历 $k$ 次折射/反射，沿总光程 $L$（单位：$\text{mm}$）衰减后的透射率为：
$$T(\lambda, L) = \exp\big(-\sigma_a(\lambda) \cdot L\big)$$
其中 $\sigma_a(\lambda)$ 为光谱吸收系数。当入射角 $\theta_i$ 满足 $\sin\theta_i \ge \frac{1}{n(\lambda)}$ 时，菲涅尔反射率 $F = 1$，发生 100% 全内反射（TIR）。

### 2. 内部漫反射路径：辐射传输方程（RTE）与 Henyey-Greenstein 相函数
当宝石内部存在微米级包裹体（如蓝宝石丝状金红石、月光石钠长石片层）时，光线在步进距离 $s$ 处发生散射的概率由散射系数 $\sigma_s$ 决定，总消光系数 $\sigma_t = \sigma_a + \sigma_s$，单次散射反照率（Albedo）为：
$$\omega_0 = \frac{\sigma_s}{\sigma_s + \sigma_a}$$
散射后光线向新方向偏转的角分布由 **Henyey-Greenstein 相函数** 描述：
$$P(\cos\theta, g) = \frac{1 - g^2}{4\pi (1 + g^2 - 2g\cos\theta)^{3/2}}$$
* $g \approx 0$：各向同性漫散射（如白欧泊基质、牛奶般乳白玉髓）。
* $g \in (0.5, 0.9)$：强前向散射（如高净度月光石、冰种翡翠的“起胶/起莹”感）。
* $g < 0$：后向散射（如克什米尔矢车菊蓝宝石的丝绒感，光线在内部被微丝柔化弹回观察者眼中）。

### 3. 实时 WebGL 混合渲染策略（Spec + Diff Coupling）
在实时 GPU 渲染中无法跑数千次蒙特卡洛路径追踪，最佳实践是**双路能量守恒融合**：
$$L_{\text{out}} = F(\theta_i) \cdot L_{\text{spec\_coat}} + (1 - F(\theta_i)) \cdot \Big[ (1 - \alpha_{\text{scat}}) \cdot L_{\text{TIR}}(\lambda, L) + \alpha_{\text{scat}} \cdot L_{\text{volume\_diffuse}} \Big]$$
* $L_{\text{spec\_coat}}$：表层菲涅尔清漆反射（决定水润玻璃光泽）。
* $L_{\text{TIR}}$：内部多次全内反射镜面路径（决定刻面火彩与深邃感）。
* $L_{\text{volume\_diffuse}}$：基于厚度/光程估算的内部漫散射或薄膜干涉晕彩项（决定柔光、丝绒与乳白体色）。

---

## 三、 高价值开源项目精选（可直接参考源码与架构）

### 1. 实时 WebGL / GPU 宝石光追项目

| 项目名称 | 技术栈 | 核心亮点与可借鉴之处 |
| :--- | :--- | :--- |
| **`piellardj/diamond-webgl`**<br>(`github.com/piellardj/diamond-webgl`) | WebGL / GLSL | 极具口碑的开源实时钻石光追引擎。实现了精确的切工几何解析求交、多次内部折射/全反射、色散、星芒辉光（Bloom），并**内置 ASET 光学评估图生成**（红/绿/蓝/黑四色校验切工漏光与八心八箭）。 |
| **Three.js (`MeshPhysicalMaterial`)**<br>(`github.com/mrdoob/three.js`) | TypeScript / GLSL | 其新版着色器块（`iridescence_pars_fragment`、`transmission`、`dispersion`）完整实现了 Belcour & Barla (2017) 的薄膜干涉 RGB 近似，代码极其规范，可直接参考其 Airy 干涉函数写法。 |
| **`Apress/ray-tracing-gems`**<br>(`github.com/Apress/ray-tracing-gems`) | HLSL / GLSL / DXR | NVIDIA 经典开源光追书籍配套代码库，包含大量关于介质边界处理、折射数值稳定性与自适应降噪的工业级代码片段。 |

### 2. 离线光谱与物理级渲染器（用于制作 Ground Truth 真值基准图）

| 项目名称 | 核心强项 | 在 MeetJewelry 中的用途 |
| :--- | :--- | :--- |
| **LuxCoreRender**<br>(`github.com/LuxCoreRender/LuxCore`) | **双向路径追踪（BiDir）+ Metropolis 光照传输（MLT）+ 完整光谱色散** | 珠宝行业最受推崇的开源渲染器。处理宝石焦散（Caustics）、玻璃/钻石内部高阶反射与体散射的收敛速度远超普通路径追踪，极适合用来渲染“物理真值图”作为轨道 A 调参的标尺。 |
| **Mitsuba 3**<br>(`github.com/mitsuba-renderer/mitsuba3`) | **全光谱 + 偏振光传输 + 可微渲染（Differentiable Rendering）** | 学术界标杆（EPFL 开源）。原生支持非均质参与介质、薄膜干涉 BSDF，甚至可以通过“可微渲染”根据真实宝石实拍照片反向优化出最匹配的吸收系数 $\sigma_a$ 与散射系数 $\sigma_s$。 |
| **PBRT-v4**<br>(`github.com/mmp/pbrt-v4`) | **Hero Wavelength 光谱采样 + 工业级介质积分器** | 《Physically Based Rendering》第四版官方源码，其 `DielectricBxDF` 与 `VolPathIntegrator` 是学习镜面反射与内部体散射耦合机制的最佳教科书级源码。 |

---

## 四、 对 MeetJewelry 轨道 A 的直接落地建议

针对不同品类的宝石，建议在 `gemMaterials.ts` 中严格区分**内部镜面与漫反射权重**：

| 宝石品类 | 内部镜面路径 ($L_{\text{TIR}}$) | 内部漫反射/体散射 ($L_{\text{volume\_diffuse}}$) | 波动光学/特殊项 |
| :--- | :--- | :--- | :--- |
| **钻石 / 莫桑钻** | 极高（6–8 跳全内反射 + 强 RGB 色散） | 极低（近似 $0$） | 强黑旗高对比环境贴图 |
| **红宝石 / 尖晶石** | 高（Beer-Lambert 毫米光程深邃吸收） | 极微弱（少量丝绒散射防死黑） | 可选微弱红光荧光增艳 |
| **祖母绿 / 克什米尔蓝宝** | 中高（清晰阶梯/枕形明暗反差） | **中低**（加入后向/各向同性微散射，打破玻璃假感） | 适度保留内部柔和光晕 |
| **贵黑欧泊 / 白欧泊** | 仅保留表层玻璃清漆反射 | **高**（黑欧泊低反照率深底；白欧泊高反照率乳白 SSS） | **3D Voronoi 多层晶畴 + 视角门控布拉格滚闪** |
| **月光石 / 拉长石** | 表层低粗糙度水润清漆 | **高**（前向散射 $g > 0.6$，柔和乳白/灰蓝基质） | **Belcour & Barla 薄膜干涉游动蓝晕** |