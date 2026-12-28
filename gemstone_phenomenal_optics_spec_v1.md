# 特殊光学效应宝石（月光石 / 猫眼 / 星光）物理原理与着色器技术规范 v1.0

- **适用模块**：MeetJewelry 轨道 A（`frontend/src/viewer/gemMaterials.ts`、`frontend/src/viewer/jewelryStudio.ts`）
- **适用宝石**：玻璃体蓝月光石、奶油月光石、拉长石、金绿宝石猫眼、星光蓝宝石 / 红宝石（六射）、星光透辉石（四射）
- **核心目标**：彻底摒弃“外表面法线 Fresnel 假边缘光”的错误写法，基于**内部定向微结构光学（Internal Oriented Microstructure Optics）**，实现真正悬浮于素面蛋面（Cabochon）内部并随视角灵动游走的晕彩、眼线与星光效果。

---

## 一、 核心学术论文索引

1. **Weidlich, A., & Wilkie, A. (2009).** *"Rendering the Effect of Labradorescence."* (TU Wien / Charles University)
   - **核心贡献**：长石家族渲染的奠基文献。直接从内部交替出溶片层（lamellae）的平均厚度 $d_a, d_b$ 与厚度方差 $\sigma_a, \sigma_b$ 推导多层薄膜干涉反射模型，揭示了方差 $\sigma$ 增大时尖锐彩斑如何柔化为月光石的朦胧蓝白晕彩。
2. **Guillén, I., Marco, J., Gutierrez, D., Jakob, W., & Jarabo, A. (2020).** *"A General Framework for Pearlescent Materials."* **ACM SIGGRAPH Asia 2020 / ACM TOG**.
   - **核心贡献**：将半透明介质中悬浮的定向干涉微片层（platelets）统一建模为“波动光学薄膜干涉 + 内部多重体散射”，与月光石的物理结构高度同构。
3. **Belcour, L., & Barla, P. (2017).** *"A Practical Extension to Microfacet Theory for the Modeling of Varying Iridescence."* **ACM SIGGRAPH 2017 / ACM TOG**.
   - **核心贡献**：提出在 RGB 实时渲染器中抗锯齿近似薄膜干涉（Airy Summation）的解析扩展模型，是 WebGL 实时计算蓝月光色偏的标准方案。
4. **Yokoi, S., Kurashige, K., & Toriwaki, J. (1986).** *"Rendering Gems with Asterism or Chatoyancy."* **The Visual Computer**, 2(5), 307–312.
   - **核心贡献**：计算机图形学首篇系统推导蛋面宝石内定向微针（金红石针 / 空管）各向异性圆锥反射算法的经典论文。
5. **Gauthier, J.-P., Bui, T. N., & Fereire, J. (2025).** *"The cat's-eye phenomenon: a mathematical approach."* **Comptes Rendus Physique**, Vol. 26.
   - **核心贡献**：严格推导了光源、视线或蛋面转动时猫眼亮带顶点在弧面上的精确轨迹，并系统整合了 Wüthrich & Weibel (1981) 星光理论与 Killingback (2015) 关于金绿猫眼“半蜜半奶（Milk & Honey）”分色效应的光学机理。

---

## 二、 GitHub 开源参考项目

| GitHub 仓库 | 技术栈 | 核心参考价值 |
| :--- | :--- | :--- |
| **`JakeKurtz/Multilayer-Thinfilm-OSL`** | OSL / Shader | 多层薄膜干涉开源实现，内置 **Moonstone（月光石）物理预设**（钙长石片层 $n = 1.56$，平均层厚 $d \approx 67.5\text{ nm}$，方差 $\sigma \approx 32.0\text{ nm}$），可直接用于校准轨道 A 干涉色相。 |
| **`DerSchmale/threejs-thin-film-iridescence`** | Three.js / GLSL (MIT) | 基于 Belcour & Barla (2017) 的轻量化 Three.js 实现，通过预计算 `ThinFilmFresnelMap` 查找表驱动薄膜干涉，零痛接入工作台。 |
| **`kinakomoti-321/TFI_LUTCreator`** | C++ / LUT | 离线高精度薄膜干涉 Fresnel LUT 生成工具，用于验证实时近似曲线与物理真值的误差。 |
| **`gokayfem/glsl-studies`** | GLSL | 程序化图形学实验合集，其中 **Case 11（`Oriented inclusions producing a star sapphire`）** 直接演示了在片段着色器中用定向包裹体生成六射星光蓝宝的完整写法。 |

---

## 三、 底层物理原理与核心数学公式

### 3.1 公共第一步：蛋面凸透镜内部折射（悬浮深度感来源）

常规 PBR 错误地使用外表面法线 $\mathbf{N}$ 计算反射，会导致光晕紧贴外壳变成“霓虹塑料球”。正确管线必须先按宝石折射率 $n$ 利用斯涅尔定律（Snell's Law），将外部视线 $\mathbf{V}$ 与主方向光源 $\mathbf{L}$ 折射入蛋面内部：

$$\mathbf{v}_{\text{int}} = \text{refract}(-\mathbf{V}, \mathbf{N}, \frac{1}{n}), \qquad \mathbf{l}_{\text{int}} = \text{refract}(-\mathbf{L}, \mathbf{N}, \frac{1}{n})$$

由此得到**内部折射半程向量** $\mathbf{h}_{\text{int}}$：

$$\mathbf{h}_{\text{int}} = \text{normalize}\big(-\mathbf{v}_{\text{int}} - \mathbf{l}_{\text{int}}\big)$$

使用 $\mathbf{h}_{\text{int}}$ 替代外部半程向量后，所有内部效应都会自然具备**凸透镜聚焦与折射视差**，转动宝石时稳稳“浮在表层玻璃清漆之下”游动。

---

### 3.2 月光石晕彩（Adularescence）：内部固定出溶片层 + 宽波瓣干涉

月光石内部由钾长石与钠长石交替排列的纳米级出溶片层构成。这些片层在整颗宝石内部方向基本一致，拥有独立于蛋面曲率的**统一内部晶面法线** $\mathbf{n}_{\text{lam}}$（通常相对底面微倾 $5^\circ \sim 12^\circ$，叠加极轻 FBM 微扰模拟天然生长波纹）。

1. **游动蓝光团分布（宽波瓣近似）**：
   设片层取向分布的角宽度为 $\alpha \in [0.22, 0.35]$，晕彩空间包络强度为：

   $$I_{\text{adul}}(\mathbf{h}_{\text{int}}) = \exp\!\left(-\frac{1 - \big(\mathbf{h}_{\text{int}} \cdot \mathbf{n}_{\text{lam}}\big)^2}{2\alpha^2}\right)$$

2. **多层薄膜干涉相位与瑞利蓝移**：
   光线穿过厚度为 $d$、折射率为 $n_f$ 的出溶片层产生的光程差与相位差为：

   $$\Delta \phi(\lambda) = \frac{4\pi n_f d \cos\theta_t}{\lambda}$$

   当 $d \approx 60 \sim 80\text{ nm}$ 且存在厚度方差 $\sigma \approx 25 \sim 35\text{ nm}$ 时，长波段干涉相消、短波段（蓝紫 / 冰蓝）与瑞利散射（强度正比于 $\lambda^{-4}$）叠加，形成**核心冰白 / 电光天蓝、边缘柔和过渡至紫灰蓝**的奶油蓝晕。

3. **能量守恒分层合成**：

   $$L_{\text{moonstone}} = F(\mathbf{N}\cdot\mathbf{V}, n_{\text{coat}}) \cdot L_{\text{clearcoat}} + \big(1 - F\big) \cdot \Big( L_{\text{SSS\_base}} + \kappa_{\text{adul}} \cdot I_{\text{adul}} \cdot \mathbf{C}_{\text{irid}}(\theta_t) \Big)$$

   其中 $n_{\text{coat}} \approx 1.52$（极低粗糙度 $r \approx 0.03$），$L_{\text{SSS\_base}}$ 为半透明乳白 / 灰蓝次表面体散射基质。

---

### 3.3 猫眼效应（Chatoyancy）与星光效应（Asterism）：微针圆锥反射

当蛋面内部存在平行排列的微米级金红石针（Rutile Needles）或空管包裹体时，入射光在圆柱形微针表面发生各向异性反射，形成以针轴 $\mathbf{a}_k$ 为中心的反射光锥。观察者看到的最亮反射带严格满足**内部半程向量垂直于针轴**（$\mathbf{h}_{\text{int}} \cdot \mathbf{a}_k = 0$）。

1. **单组针束亮带方程**：
   对第 $k$ 组单位针轴向量 $\mathbf{a}_k$，其反射亮带强度为：

   $$I_{\text{ray}, k} = \exp\!\left(-\frac{\big(\mathbf{h}_{\text{int}} \cdot \mathbf{a}_k\big)^2}{2\sigma_{\text{sharp}}^2}\right) \cdot \text{smoothstep}\big(0.0, 0.35, \mathbf{N}\cdot\mathbf{V}\big)$$

   其中 $\sigma_{\text{sharp}} \in [0.025, 0.08]$ 控制眼线 / 星线的锐利度（值越小越像激光般锋利）。

2. **猫眼效应（Chatoyancy，$K = 1$）与“半蜜半奶”分色**：
   - 取单组水平针轴 $\mathbf{a}_1 = (1, 0, 0)$，形成一道横贯蛋面的锐利眼线。
   - **金绿猫眼“半蜜半奶（Milk & Honey）”机理**：基于入射光侧与背光侧的切向投影符号 $s = \text{dot}(\mathbf{N}, \mathbf{L}_{\text{tangent}})$，向光半区采用低散射通透蜂蜜金体色（$\mathbf{C}_{\text{honey}}$），背光半区增强内部体散射呈浓郁奶黄乳浊色（$\mathbf{C}_{\text{milk}}$），通过平滑混合系数 $w = \text{smoothstep}(-0.35, 0.35, s)$ 过渡。

3. **星光效应（Asterism，$K = 2$ 或 $K = 3$）**：
   - **六射星光（刚玉族：星光蓝宝 / 红宝）**：沿蛋面水平底面布置 $K = 3$ 组夹角互成 $60^\circ$ 的针轴：

     $$\mathbf{a}_k = \Big(\cos\big(\phi_0 + \frac{k\pi}{3}\big),\; \sin\big(\phi_0 + \frac{k\pi}{3}\big),\; 0\Big), \qquad k \in \{0, 1, 2\}$$

   - **四射星光（透辉石 / 石榴石）**：布置 $K = 2$ 组夹角为 $90^\circ$（或透辉石特有的 $73^\circ / 107^\circ$）的针轴。
   - **总星光合成**：将各组亮带非线性叠加（防止星心过曝死白），并乘以极细腻的丝状金红石程序化噪点纹理，叠加于丝绒体散射基质之上：

     $$I_{\text{star}} = 1 - \prod_{k=1}^{K} \big(1 - I_{\text{ray}, k}\big)$$

---

## 四、 轨道 A 工程落地与棚拍布光硬约束

### 4.1 强制单点强方向光源（极其关键）
在真实珠宝摄影与物理渲染中，**均匀柔光灯箱会彻底冲糊星光与猫眼**（因为全向漫射光会把所有角度的反射锥糊成一片白雾）。
- `jewelryStudio.ts` 必须为蛋面特殊效应宝石提供至少 **$1$ 盏高强度、小张角的单点射灯（Key Point / Spot Light）**，并将光源世界方向向量 `uKeyLightDir` 实时传入 `gemMaterials.ts` 的 uniform 中。
- 推荐搭配深炭黑或暗酒红高对比背景，使星线、猫眼线与蓝月光晕团清晰跳出。

### 4.2 推荐默认参数预设表

| 宝石预设 | 折射率 $n$ | 关键微结构参数 | 基质体散射特性 |
| :--- | :--- | :--- | :--- |
| **玻璃体蓝月光石** | $1.52$ | $\alpha = 0.26$，$d = 67.5\text{ nm}$，$\sigma = 32\text{ nm}$ | 低浊度通透微乳白，强冰蓝内部晕团 |
| **金绿宝石猫眼** | $1.746$ | $K = 1$，$\sigma_{\text{sharp}} = 0.032$ | 开启“半蜜半奶”双区体散射分色 |
| **六射星光蓝宝石** | $1.768$ | $K = 3$（$60^\circ$），$\sigma_{\text{sharp}} = 0.042$ | 矢车菊 / 皇家蓝丝绒后向散射（$g < 0$） |
| **四射黑星光透辉石** | $1.68$ | $K = 2$（$73^\circ$），$\sigma_{\text{sharp}} = 0.038$ | 深墨绿近黑高吸收体色，银白锐利四射星线 |