# 宝石光学物理与计算机图形学渲染底层原理手册（v2.0）

> **文献综述范围与理论体系说明**  
> 本手册聚焦于计算机图形学与晶体物理光学领域的底层数学模型、电磁场解析推导与实测物理常数，系统提炼自 SIGGRAPH、ACM TOG、EGSR、Computer Graphics Forum 及《Handbook of Optical Constants of Solids》等权威文献。

---

## 目录

1. **第一章**：电磁波界面相互作用与偏振光学基础（Born & Wolf 1999; Wilkie et al. 2001）
2. **第二章**：色散理论、光谱体积吸收与多色性机制（Sun et al. 2000; Peter 1923; Tropf & Thomas 1991）
3. **第三章**：晶体双折射的完整电磁波推导（Weidlich & Wilkie 2008; Steinberg 2019）
4. **第四章**：薄膜干涉、光子晶体衍射与包裹体特殊光学效应（Belcour & Barla 2017; Weidlich & Wilkie 2008）
5. **第五章**：荧光辐射传输的解析 BBRRDF 模型（Jung et al. 2018）
6. **第六章**：核心渲染算法底层原理（Guy & Soler 2004; Völker & Hamann 2012; Wilkie et al. 2014; Zeltner et al. 2020）
7. **第七章**：全品类宝石晶体学与物理光学常数数据库（58 种宝石/玉石/光学对照 + Sellmeier 系数库）
8. **第八章**：核心学术参考文献详目

---

## 第一章 电磁波界面相互作用与偏振光学基础

### 1.1 麦克斯韦方程组与晶体介电张量本构关系

在无自由电荷、无传导电流、非磁性（$\mu \approx \mu_0$）的单色平面电磁波假设下，电场矢量 $\mathbf{E}$、磁场矢量 $\mathbf{B}$ 与电位移矢量 $\mathbf{D}$ 满足频域麦克斯韦旋度方程：

$$\nabla \times \mathbf{E} = i k \mathbf{B}, \qquad \nabla \times \mathbf{B} = -i k \mathbf{D}, \qquad k = \frac{\omega}{c} = \frac{2\pi}{\lambda}$$

$$\mathbf{D} = \varepsilon_0 [\boldsymbol{\varepsilon}] \mathbf{E}$$

对称介电张量 $[\boldsymbol{\varepsilon}]$ 在晶体主轴坐标系下可对角化为：

$$[\boldsymbol{\varepsilon}] = \mathrm{diag}(\varepsilon_x, \varepsilon_y, \varepsilon_z) = \mathrm{diag}(n_x^2, n_y^2, n_z^2)$$

主介电常数的简并度唯一决定了宝石的宏观光学类别：

| 光学类别 | 所属晶系 | 主介电张量结构 | 界面折射特征与典型宝石 |
| :--- | :--- | :--- | :--- |
| **光学均质体 (Isotropic)** | 等轴（立方）晶系、非晶质体 | $\varepsilon_x = \varepsilon_y = \varepsilon_z = n^2$ | 单一折射光，严格服从经典斯涅尔定律；无双折射、无多色性。代表：钻石、尖晶石、全系石榴石、萤石、欧泊、琥珀、玻璃。 |
| **一轴晶 (Uniaxial)** | 三方、四方、六方晶系 | $\varepsilon_x = \varepsilon_y = \varepsilon_o \neq \varepsilon_z = \varepsilon_e$ | 入射光分裂为寻常光（$o$ 光，折射率恒为 $n_o$）与非常光（$e$ 光，折射率随与光轴夹角变化）。正光性 $n_e > n_o$，负光性 $n_e < n_o$。代表：红蓝宝石、祖母绿、海蓝宝、碧玺、锆石、水晶、蓝锥矿、磷灰石。 |
| **二轴晶 (Biaxial)** | 斜方、单斜、三斜晶系 | $\varepsilon_x \neq \varepsilon_y \neq \varepsilon_z$ ($n_\alpha < n_\beta < n_\gamma$) | 存在两条光轴（夹角 $2V$）；折射光分裂为两束非常光，均不服从经典斯涅尔定律，具备三色性潜力。代表：亚历山大变石、坦桑石、托帕石、橄榄石、榍石、紫锂辉石、红柱石、堇青石、月光石、拉长石。 |

### 1.2 复折射率、精确菲涅尔方程与全内反射相移

对于一般光学介质（涵盖透明电介质与吸收性贵金属导体），光学响应由波长相关的复折射率 $\tilde{n}(\lambda) = n(\lambda) + i\kappa(\lambda)$ 描述。由电磁场切向分量连续导出精确的 $s$-偏振与 $p$-偏振振幅反射系数 $r$ 与透射系数 $t$：

$$r_s = \frac{\tilde{n}_1 \cos\theta_i - \tilde{n}_2 \cos\theta_t}{\tilde{n}_1 \cos\theta_i + \tilde{n}_2 \cos\theta_t}, \qquad t_s = \frac{2\tilde{n}_1 \cos\theta_i}{\tilde{n}_1 \cos\theta_i + \tilde{n}_2 \cos\theta_t}$$

$$r_p = \frac{\tilde{n}_2 \cos\theta_i - \tilde{n}_1 \cos\theta_t}{\tilde{n}_2 \cos\theta_i + \tilde{n}_1 \cos\theta_t}, \qquad t_p = \frac{2\tilde{n}_1 \cos\theta_i}{\tilde{n}_2 \cos\theta_i + \tilde{n}_1 \cos\theta_t}$$

* **布鲁斯特角**：$\theta_B = \arctan(n_2 / n_1)$（此处 $r_p = 0$，反射光为 100% 线偏振 $s$ 光）。
* **全内反射（TIR）临界角**（当 $n_1 > n_2$ 且 $\sin\theta_i > n_2 / n_1$）：$\theta_c = \arcsin(n_2 / n_1)$。
* **功率反射率**：$R_s = |r_s|^2$，$R_p = |r_p|^2$；非偏振光平均反射率 $R = (R_s + R_p)/2$。
* **TIR 相移效应**：发生全内反射时，$\cos\theta_t = i\sqrt{(n_1/n_2)^2\sin^2\theta_i - 1}$ 为纯虚数，虽 $|r_s| = |r_p| = 1$，但 $s$ 光与 $p$ 光产生不同的相位延迟 $\delta_s \neq \delta_p$，使线偏振光转化为椭圆偏振光，进而在后续刻面反射中改变反射率。

### 1.3 偏振光传输的斯托克斯矢量与穆勒矩阵（Stokes-Mueller Formalism）

采用四维实数斯托克斯矢量 $\mathbf{S} = [I, Q, U, V]^T$ 描述任意部分偏振光（$I$ 为总辐射亮度，$Q$ 为 $0^\circ/90^\circ$ 线偏振差，$U$ 为 $\pm 45^\circ$ 线偏振差，$V$ 为右/左旋圆偏振差）：

$$\mathbf{S}_{\text{out}} = \mathbf{M}_{\text{interface}}(\theta_i) \cdot \mathbf{R}(\phi) \cdot \mathbf{S}_{\text{in}}$$

参考面旋转矩阵 $\mathbf{R}(\phi)$ 与各向同性界面反射穆勒矩阵 $\mathbf{M}_R(\theta_i)$ 为：

$$\mathbf{R}(\phi) = \begin{pmatrix} 1 & 0 & 0 & 0 \\ 0 & \cos 2\phi & \sin 2\phi & 0 \\ 0 & -\sin 2\phi & \cos 2\phi & 0 \\ 0 & 0 & 0 & 1 \end{pmatrix}, \qquad \mathbf{M}_R(\theta_i) = \begin{pmatrix} A & B & 0 & 0 \\ B & A & 0 & 0 \\ 0 & 0 & C & D \\ 0 & 0 & -D & C \end{pmatrix}$$

其中 $A = (R_s + R_p)/2$，$B = (R_s - R_p)/2$，$C = \mathrm{Re}(r_s r_p^*)$，$D = \mathrm{Im}(r_s r_p^*)$。在 TIR 条件下 $A=1, B=0$，但相位差 $\Delta = \delta_s - \delta_p \neq 0$ 使 $C = \cos\Delta, D = \sin\Delta$，将线偏振分量 $U$ 与圆偏振分量 $V$ 相互耦合。

---

## 第二章 色散理论、光谱体积吸收与多色性机制

### 2.1 洛伦兹振子、克拉默斯-克勒尼希关系与塞耳迈耶色散方程

在远离吸收共振频率的透明波段，由因果律导出的克拉默斯-克勒尼希关系导出塞耳迈耶方程（Sellmeier Equation，波长 $\lambda$ 单位为真空微米 $\mu\text{m}$）：

$$n^2(\lambda) = 1 + \sum_{i} \frac{B_i \lambda^2}{\lambda^2 - C_i}$$

其中 $B_i$ 为第 $i$ 个振子的振子强度，$\sqrt{C_i} = \lambda_i$ 为对应紫外或红外特征吸收峰波长（$C_i$ 单位 $\mu\text{m}^2$）。在可见光窄波段的柯西（Cauchy）渐近展开为：

$$n(\lambda) = A + \frac{B}{\lambda^2} + \frac{C}{\lambda^4} + \cdots$$

* **宝石学色散指标**：$\mathrm{Dispersion}(B-G) = n(430.8\,\text{nm}) - n(687.0\,\text{nm})$
* **光学工程阿贝数**：$V_d = \frac{n_d - 1}{n_F - n_C}$，其中 $F = 486.1\,\text{nm}$，$C = 656.3\,\text{nm}$，$D/d = 589.3/587.6\,\text{nm}$。

### 2.2 均质透明介质的体积吸收与量子致色机制（Sun et al., WCGS 2000）

光线在晶体内部经历光程 $L$ 后，依据布格-朗伯-比尔定律（Bouguer-Lambert-Beer Law）按光谱吸收系数 $\sigma_a(\lambda)$ 指数衰减：

$$T(\lambda, L) = \exp(-\sigma_a(\lambda) \cdot L)$$

对于存在空间色带（Color Zoning）的非均质晶体：

$$T(\lambda) = \exp\left(-\int_0^L \sigma_a(\mathbf{x}(s), \lambda)\,\mathrm{d}s\right)$$

由参考厚度 $d_{\text{ref}}$ 处的实测透射率 $T_{\text{ref}}(\lambda)$ 反推吸收系数：

$$\sigma_a(\lambda) = -\frac{\ln T_{\text{ref}}(\lambda)}{d_{\text{ref}}}$$

出射光谱辐射的 CIE 三刺激值积分：

$$C_j = \int_{\Lambda} I_{\text{illuminant}}(\lambda) \cdot R_{\text{path}}(\lambda) \cdot T(\lambda, L) \cdot \bar{x}_j(\lambda)\,\mathrm{d}\lambda$$

**天然宝石的四类量子致色物理机制**：
1. **晶体场电子跃迁（Crystal Field Transitions）**：过渡金属离子（$\text{Cr}^{3+}, \text{Fe}^{2+}, \text{Fe}^{3+}, \text{Mn}^{2+}, \text{Cu}^{2+}, \text{V}^{3+}$）未满 $3d$ 轨道在晶格配位电场中发生能级劈裂。如 $\text{Cr}^{3+}$ 在高场强刚玉中呈鸽血红，在较低场强绿柱石中呈翠绿，在中等场强金绿宝石中形成亚历山大变石。
2. **价间电荷转移（IVCT）**：相邻阳离子间电子跃迁，吸收截面比 $d\text{-}d$ 跃迁高 $2\sim 3$ 个数量级。如蓝宝石的 $\text{Fe}^{2+} + \text{Ti}^{4+} \to \text{Fe}^{3+} + \text{Ti}^{3+}$（$\sim 580\text{--}700\,\text{nm}$ 宽吸收带）；海蓝宝与黄蓝宝的 $\text{O}^{2-} \to \text{Fe}^{3+}$ 电荷转移。
3. **色心致色（Color Centers）**：晶格空位捕获电子或空穴形成局域能级，如紫水晶（$\text{Fe}^{4+}$ 空穴中心）、辐照蓝托帕与烟晶（$[\text{AlO}_4]^0$）、天然粉钻（$550\,\text{nm}$ 塑性变形位错带）。
4. **能带隙跃迁（Band-Gap Transitions）**：半导体/绝缘体价带与导带间跃迁及施主/受主能级，如含氮黄钻与含硼 IIb 型蓝钻。

### 2.3 变色效应（Alexandrite Effect）与多色性吸收张量

* **变色双透射窗口机理**：晶体吸收谱 $\sigma_a(\lambda)$ 在黄绿波段（$\sim 560\text{--}590\,\text{nm}$）存在强吸收峰，而在蓝绿（$\sim 490\text{--}520\,\text{nm}$）与红光（$>635\,\text{nm}$）留出两个平衡透射窗。日光 D65（6500K）下偏向蓝绿窗，白炽灯 A（2856K）下骤然偏向红光窗。
* **一轴晶二色性与二轴晶三色性透射率**（传播方向与光轴夹角 $\theta$，正交偏振模式独立衰减）：

$$T_o(\lambda, L) = \exp(-\sigma_o(\lambda) L)$$

$$T_e(\lambda, \theta, L) = \exp\left(-\left[\sigma_o(\lambda)\cos^2\theta + \sigma_e(\lambda)\sin^2\theta\right] L\right)$$

$$T_{\text{total}}(\lambda, \theta, L) = \frac{1}{2}\left[T_o(\lambda, L) + T_e(\lambda, \theta, L)\right] \neq \exp\left(-\frac{\sigma_o + \sigma_e}{2}L\right)$$

二轴晶沿任意方向余弦 $(l, m, n)$ 的方向有效吸收张量二次型：

$$\sigma_{\text{eff}}(\lambda) = l^2 \sigma_\alpha(\lambda) + m^2 \sigma_\beta(\lambda) + n^2 \sigma_\gamma(\lambda)$$

---

## 第三章 晶体双折射的完整电磁波推导（Weidlich & Wilkie, 2008）

### 3.1 菲涅尔波法线方程、折射率椭球与坡印廷离散角

令单位波法线矢量为 $\mathbf{s} = (s_x, s_y, s_z)$，相速度 $v_p = c / n$，主相速度 $v_i = c / n_i$，由麦克斯韦方程消去磁场得菲涅尔波法线双二次方程：

$$\frac{s_x^2}{v_p^2 - v_x^2} + \frac{s_y^2}{v_p^2 - v_y^2} + \frac{s_z^2}{v_p^2 - v_z^2} = 0$$

对一轴晶（$n_x = n_y = n_o, n_z = n_e$），设 $\theta_0$ 为波法线 $\mathbf{s}$ 与光轴 $z'$ 的夹角，方程因式分解为：
1. **寻常光（$o$-wave，球面波）**：$n' = n_o$（$v_p' = v_o$，与方向无关）。
2. **非常光（$e$-wave，旋转椭球）**：

$$n''(\theta_0) = \frac{n_o n_e}{\sqrt{n_o^2 \sin^2\theta_0 + n_e^2 \cos^2\theta_0}}, \qquad v_p''^2 = v_o^2 \cos^2\theta_0 + v_e^2 \sin^2\theta_0$$

* **坡印廷离散角（Walk-off Angle）**：由于 $\mathbf{E} = [\boldsymbol{\varepsilon}]^{-1}\mathbf{D}$ 不再平行于 $\mathbf{D}$，能流方向即坡印廷矢量 $\mathbf{S} = \mathbf{E} \times \mathbf{H}$（真实光线方向）与波法线 $\mathbf{s}$ 之间存在夹角 $\alpha$，射线速度 $v_r = v_p / \cos\alpha$，且射线方向始终垂直于折射率曲面切平面。

### 3.2 任意界面与任意晶轴取向的精确解析解（Weidlich & Wilkie 2008）

设界面局部坐标系为 $(x, y, z)$（$z$ 为界面法线指向晶体内部，$x\text{-}z$ 为入射面），光轴 $z'$ 在界面坐标系下的方向余弦为 $(\alpha, \beta, \gamma)$（$\alpha^2 + \beta^2 + \gamma^2 = 1$），$\varepsilon_o = n_o^2$，$\varepsilon_e = n_e^2$。令归一化切向波矢分量 $u = n_i \sin\theta_i$，则法向波矢分量 $q_o, q_e$ 解析解为：

$$q_o = \sqrt{\varepsilon_o - u^2}$$

$$q_e = \frac{\alpha\gamma u (\varepsilon_o - \varepsilon_e) \pm \sqrt{\varepsilon_o \varepsilon_e \left(\gamma^2 \varepsilon_e + (1 - \gamma^2)\varepsilon_o - u^2\right) + \beta^2 u^2 \varepsilon_o (\varepsilon_e - \varepsilon_o)}}{\gamma^2 \varepsilon_e + (1 - \gamma^2)\varepsilon_o}$$

（折射透射取正号 $+$，晶体内部向界面的反射分支取负号 $-$；根号内 $< 0$ 对应非常光发生全内反射 TIR。）

寻常光归一化电场方向矢量：

$$\mathbf{E}_o = N_o \begin{pmatrix} \beta q_o \\ -\gamma u + \alpha q_o \\ \beta u \end{pmatrix}, \qquad N_o^{-2} = \beta^2 \varepsilon_o + (\gamma u - \alpha q_o)^2$$

非常光电场 $\mathbf{E}_e$ 由本征矩阵余子式求得非零解后，能量传播射线方向（光追步进矢量）由坡印廷矢量给出：

$$\mathbf{S}_e = \mathbf{E}_e \times (\mathbf{k}_e \times \mathbf{E}_e), \qquad \mathbf{k}_e = (u, 0, q_e)^T$$

### 3.3 界面偏振耦合、内部反射模式分裂与双轴晶体

* **界面偏振耦合**：由切向 $(E_x, E_y, H_x, H_y)$ 连续的 $4\times 4$ 线性方程组解得四组耦合菲涅尔系数 $r_{ss}, r_{sp}, r_{ps}, r_{pp}$ 与 $t_{so}, t_{se}, t_{po}, t_{pe}$。
* **内部反射模式分裂（Mode Splitting）**：晶体内部一束纯 $o$ 光（或 $e$ 光）撞击刻面发生内反射时，反射光分裂为 $o$ 光与 $e$ 光两束不同方向射线（$o \to o + e,\ e \to o + e$）。
* **双折射干涉（Steinberg, CGF 2019）**：偏振光穿过厚度 $L$ 的各向异性薄片积累光程差 $\Delta\text{OPD} = |n_o - n''(\theta)| L$，在检偏器或二次偏振反射处产生高阶干涉色。
* **双轴晶体（Biaxial Crystals）**：$n_\alpha < n_\beta < n_\gamma$，两条光轴夹角 $2V$ 满足 $\tan^2 V = \frac{1/n_\alpha^2 - 1/n_\beta^2}{1/n_\beta^2 - 1/n_\gamma^2}$，折射光分裂为两束均不满足斯涅尔定律的非常光，沿光轴精确入射引发锥形折射（Conical Refraction）。

---

## 第四章 薄膜干涉、光子晶体衍射与包裹体特殊光学效应

### 4.1 薄膜干涉艾里求和与频域反走样（Belcour & Barla, SIGGRAPH 2017）

三层介质（空气 $\eta_1 \to$ 厚度 $d$、折射率 $\eta_2$ 的薄膜 $\to$ 基底复折射率 $\tilde{n}_3 = \eta_3 + i\kappa_3$）的总复振幅反射率（艾里无限级数求和）：

$$r(\nu) = r_{12} + \frac{t_{12} r_{23} t_{21} e^{i\Delta\phi}}{1 - r_{21} r_{23} e^{i\Delta\phi}}, \qquad \Delta\phi = 2\pi \nu D + \phi_2$$

其中光程差 $D = 2\eta_2 d \cos\theta_2$，界面反射总相移 $\phi_2 = \phi_{21} + \phi_{23}$。将功率反射率 $R(\nu) = |r(\nu)|^2$ 按光程差重排为傅里叶余弦级数，结合帕塞瓦尔定理对 CIE XYZ 通道敏感度函数 $S_j(\nu)$ 进行频域解析反走样积分：

$$R(\nu) = C_0 + \sum_{m=1}^{\infty} C_m \cos\left(m (2\pi \nu D + \phi_2)\right)$$

$$R_j = \int R(\nu) S_j(\nu)\,\mathrm{d}\nu = C_0 + \sum_{m=1}^{\infty} C_m \left[ e^{i m \phi_2} \hat{S}_j(-mD) + e^{-i m \phi_2} \hat{S}_j(mD) \right]$$

当薄膜较厚导致干涉条纹过密时，$\hat{S}_j(\pm mD)$ 自动指数衰减趋于 0，反射色自然退饱和为非相干白光 $C_0$；截断至 $m = 2\sim 3$ 即可高精度复现全光谱真值（glTF 2.0 `KHR_materials_iridescence` 标准）。

### 4.2 贵欧泊变彩的三维光子晶体布拉格衍射（Play-of-Color）

贵欧泊由直径 $150\text{--}350\,\text{nm}$ 的非晶质 $\text{SiO}_2\cdot n\text{H}_2\text{O}$ 纳米微球按 FCC/HCP 密堆积自组装而成，受修正布拉格衍射方程支配：

$$\lambda_{\max} = 2 d_{hkl} \sqrt{n_{\text{eff}}^2 - \sin^2\theta_i}, \qquad d_{111} = \sqrt{\frac{2}{3}} D_{\text{sphere}} \approx 0.8165 D_{\text{sphere}}$$

有效折射率（麦克斯韦-加内特近似，密堆积填充率 $f \approx 0.74$）：

$$n_{\text{eff}}^2 = f n_{\text{silica}}^2 + (1 - f) n_{\text{void}}^2$$

### 4.3 定向微针散射（猫眼/星光）与砂金片状包裹体

* **猫眼效应与星光效应**：平行定向微米级针状包裹体（如金绿宝石丝状管、刚玉沿 $\{11\bar{2}0\}$ 互成 $60^\circ/120^\circ$ 的金红石针）产生类似 Kajiya-Kay / Marschner 纤维散射的各向异性圆锥反射，在垂直于针轴方向形成锐利移动亮带（1 组针→猫眼；2 组正交→四射星光；3 组 $120^\circ$→六射星光）。
* **砂金效应（Weidlich & Wilkie 2008）**：针对日光石与东陵玉，基于三维程序化空间细胞（Cellular/Voronoi Micro-flakes）在透明基质内隐式定义片状金属微粒的位置、半径与法向分布，命中微片时按金属复菲涅尔方程计算高亮度窄角闪光。

---

## 第五章 荧光辐射传输的解析 BBRRDF 模型（Jung et al., EGSR 2018）

### 5.1 双波长 BBRRDF 定义与离散再辐射矩阵

双波长双向反射再辐射分布函数（Bispectral BRDF / BBRRDF）定义：

$$f(\lambda_i, \omega_i, \omega_o, \lambda_o) = \frac{\mathrm{d}^2 L_o(\omega_o, \lambda_o)}{L_i(\omega_i, \lambda_i) \cos\theta_i\,\mathrm{d}\omega_i\,\mathrm{d}\lambda_i}$$

解析荧光 + 非荧光反射模型及离散化再辐射矩阵（Reradiation Matrix）：

$$f_r(\lambda_i, \omega_i, \omega_o, \lambda_o) = \frac{1}{\pi}\left[ \delta(\lambda_i - \lambda_o)(1 - c \cdot a(\lambda_i)) r(\lambda_i) + c \cdot a(\lambda_i) Q e(\lambda_o) \right]$$

$$\mathbf{M} = \mathbf{R} + c Q \mathbf{a}\mathbf{e}^T$$

其中 $c \in [0,1]$ 为荧光团浓度，$a(\lambda_i)$ 为激发/吸收光谱，$Q \in [0,1]$ 为量子产率，$e(\lambda_o)$ 为归一化发射光谱（$\int_\Lambda e(\lambda)\,\mathrm{d}\lambda = 1$），$r(\lambda)$ 为基质弹性反射率。因斯托克斯位移（$\lambda_o > \lambda_i$），矩阵 $\mathbf{M}$ 仅下三角非零。

### 5.2 双向路径追踪的不对称波长重要性采样

* **光源路径（已知入射 $\lambda_i$，触发荧光后按 $e(\lambda_o)$ 采样出射长波长）**：

$$P_l(\lambda_i) = \frac{c \cdot a(\lambda_i) Q}{c \cdot a(\lambda_i) Q + (1 - c \cdot a(\lambda_i)) r(\lambda_i)}$$

* **相机路径（已知出射 $\lambda_o$，触发荧光后按 $a(\lambda_i)$ 采样激发短波长）**：

$$P_c(\lambda_o) = \frac{c \left(\int_\Lambda a(\lambda)\,\mathrm{d}\lambda\right) Q e(\lambda_o)}{c \left(\int_\Lambda a(\lambda)\,\mathrm{d}\lambda\right) Q e(\lambda_o) + (1 - c \cdot a(\lambda_o)) r(\lambda_o)}$$

---

## 第六章 核心渲染算法底层原理

### 6.1 实时刻面宝石内部反射树与光束追踪（Guy & Soler 2004; Völker & Hamann 2012）

* **凸多面体半空间解析求交（Half-Space Slab Test）**：标准刻面宝石由 $N \in [57, 96]$ 个外法向平面 $\{(\mathbf{n}_i, d_i)\}$ 精确描述。内部光线 $\mathbf{p}(t) = \mathbf{o} + t\mathbf{r}$ 的唯一出射交距为：

$$t_{\min} = \min_{\mathbf{n}_i \cdot \mathbf{r} > 0} \frac{d_i - \mathbf{n}_i \cdot \mathbf{o}}{\mathbf{n}_i \cdot \mathbf{r}}$$

* **光束追踪（Beam Tracing，Völker & Hamann 2012）**：将相邻像素光线打包为多边形截锥光束，在凸多面体刻面上执行二维多边形裁剪，递归构建虚拟光源光束树，在交互帧率下保留精确菲涅尔偏振与连续色散。

### 6.2 主波长光谱采样（Hero Wavelength Spectral Sampling，Wilkie et al., EGSR 2014）

在可见光域 $\Lambda = [\lambda_{\min}, \lambda_{\max}]$（宽度 $\bar{\lambda} = \lambda_{\max} - \lambda_{\min}$）随机采样主波长 $\lambda_h$，等距旋转生成 $C$ 个并行波长（通常 $C = 4$）：

$$r_j(\lambda_h) = \left( \left(\lambda_h - \lambda_{\min} + \frac{j}{C}\bar{\lambda}\right) \bmod \bar{\lambda} \right) + \lambda_{\min}, \qquad j = 1, \dots, C$$

仅用 $\lambda_h$ 驱动空间路径 $X_i$ 的方向采样，其余 $C-1$ 个辅助波长复用该路径，采用平衡启发式 MIS 权重保持严格无偏：

$$w_s(X_i, \lambda_i^s) = \frac{p(\lambda_i^h) p(X_i \mid \lambda_i^h)}{\sum_{k=1}^C p(\lambda_i^k) p(X_i \mid \lambda_i^k)}$$

$$\langle I \rangle = \frac{1}{N} \sum_{i=1}^N \sum_{j=1}^C \frac{f(X_i, \lambda_i^j)}{\frac{1}{C} \sum_{k=1}^C p(\lambda_i^k) p(X_i \mid \lambda_i^k)}$$

**色散狄拉克退化机制**：当路径撞击色散折射界面时，除主波长外的其余 $C-1$ 个波长条件概率 $p(X_i \mid \lambda_k) = 0$，自动归零并终止追踪，实现非色散区 4 倍降噪与色散区绝对无偏火彩的统一。

### 6.3 镜面流形采样（Specular Manifold Sampling，Zeltner et al., SIGGRAPH 2020）

针对高频刻面闪光（Glints）与彩色焦散（SDS / $LS^+DE$ 路径），建立 $k$ 顶点镜面链 $(\mathbf{x}_1, \dots, \mathbf{x}_k)$ 的隐式流形约束（广义半程向量 $\mathbf{h}_i = \mathrm{normalize}(\omega_i + \eta_i \omega_o)$ 在局部切平面基 $[\mathbf{s}_i, \mathbf{t}_i]$ 上投影为零）：

$$C_i(\mathbf{x}_{i-1}, \mathbf{x}_i, \mathbf{x}_{i+1}) = \begin{pmatrix} \mathbf{s}_i \cdot \mathbf{h}_i \\ \mathbf{t}_i \cdot \mathbf{h}_i \end{pmatrix} = \mathbf{0}$$

通过多元牛顿迭代沿流形切空间求根（因雅可比矩阵 $\nabla C$ 为 $2\times 2$ 分块的块三对角矩阵，可在 $O(k)$ 线性时间内完成 LU 求逆）：

$$\mathbf{u}_{m+1} = \mathbf{u}_m - (\nabla C(\mathbf{u}_m))^{-1} C(\mathbf{u}_m)$$

通过在主样本空间随机撒种子启动牛顿行走并统计重复命中同一解所在收敛盆地 $B_j$ 的伯努利试验次数 $N_{\text{trials}}$，给出 $1/\mu(B_j)$ 的严格无偏估计。

---

## 第七章 全品类宝石晶体学与物理光学常数数据库（58 种）

> 基准说明：主折射率以钠黄 $D$ 线（$589.3\,\text{nm}$）为基准；双折射率 $\delta$ 标明光性正负（`+` 为正光性，`-` 为负光性）；色散同时列出宝石学 $B\text{--}G$（$430.8\text{--}687.0\,\text{nm}$）与光学工程 $F\text{--}C$（$486.1\text{--}656.3\,\text{nm}$）标准值。

### 7.1 全品类 58 种宝石与光学材料总表

#### A. 贵重宝石核心族（13 项）

| 宝石名称 (中/英) | 化学成分 / 矿物族 | 晶系 | 光性特征 | 主折射率 $n_D$ | 双折射率 $\delta$ | 色散 $B\text{--}G$ ($F\text{--}C$) | 相对密度 SG | 致色机理、多色性、荧光与特殊光学效应 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 无色钻石 Diamond | $\text{C}$ / 自然元素 | 等轴 | 均质体 | $2.4175$ | $0.0000$ | $0.0444\ (0.0256)$ | $3.52$ | 金刚光泽，$\theta_c=24.4^\circ, \theta_B=67.5^\circ$；Ia型含N3色心呈 $415\,\text{nm}$ 强蓝荧光；超高色散火彩。 |
| 彩黄/蓝/粉钻 Fancy Diamond | $\text{C}$ (N/B/位错) | 等轴 | 均质体 | $2.417\text{--}2.418$ | $0.0000$ | $0.0444\ (0.0256)$ | $3.52$ | 黄钻：N杂质带隙吸收蓝紫；IIb蓝钻：B受主吸收红光；粉钻：$550\,\text{nm}$ 塑性变形位错带。 |
| 红宝石 Ruby | $\text{Al}_2\text{O}_3\ (\text{Cr}^{3+})$ / 刚玉 | 三方 | 一轴负 | $n_e=1.762, n_o=1.770$ | $-0.0081$ | $0.0181\ (0.0106)$ | $4.00$ | $\text{Cr}^{3+}$ 晶体场致色；强二色性（紫红/橙红）；强红荧光（$694\,\text{nm}$ R线）；三组 $120^\circ$ 金红石针出六射星光。 |
| 皇家蓝/矢车菊蓝宝石 Blue Sapphire | $\text{Al}_2\text{O}_3\ (\text{Fe}^{2+}/\text{Ti}^{4+})$ | 三方 | 一轴负 | $n_e=1.760\text{--}1.762, n_o=1.768\text{--}1.770$ | $-0.0081$ | $0.0181\ (0.0106)$ | $4.00$ | $\text{Fe}^{2+}\leftrightarrow\text{Ti}^{4+}$ 电荷转移致色；强二色性（深蓝/蓝绿）；矢车菊含微米丝状金红石形成天鹅绒散射光晕。 |
| 帕帕拉恰蓝宝石 Padparadscha | $\text{Al}_2\text{O}_3\ (\text{Cr}^{3+}/\text{Fe}^{3+})$ | 三方 | 一轴负 | $n_e=1.762, n_o=1.770$ | $-0.0081$ | $0.0181\ (0.0106)$ | $4.00$ | $\text{Cr}^{3+}$ 与 $\text{Fe}^{3+}$/色心协同致莲花粉橙；明显粉/黄橙二色性；常具中至强橙红长波紫外荧光。 |
| 黄色/紫色/变色蓝宝石 Fancy Sapphire | $\text{Al}_2\text{O}_3\ (\text{Fe}^{3+}/\text{Cr}/\text{V})$ | 三方 | 一轴负 | $n_e=1.762, n_o=1.770$ | $-0.0081$ | $0.0181\ (0.0106)$ | $4.00$ | 黄蓝宝由 $\text{O}^{2-}\to\text{Fe}^{3+}$ 电荷转移致色；变色蓝宝含 $\text{V}^{3+}/\text{Cr}^{3+}$ 日光蓝紫↔白炽灯红紫。 |
| 祖母绿 Emerald | $\text{Be}_3\text{Al}_2\text{Si}_6\text{O}_{18}\ (\text{Cr}/\text{V})$ | 六方 | 一轴负 | $n_e=1.572\text{--}1.584, n_o=1.578\text{--}1.590$ | $-0.0060$ | $0.0140\ (0.0082)$ | $2.72\text{--}2.76$ | $\text{Cr}^{3+}/\text{V}^{3+}$ 晶体场致色；明显黄绿/蓝绿二色性；低铁款呈弱至中红荧光；典型三相包裹体与微裂隙（Jardin）。 |
| 海蓝宝石 Aquamarine | $\text{Be}_3\text{Al}_2\text{Si}_6\text{O}_{18}\ (\text{Fe}^{2+/3+})$ | 六方 | 一轴负 | $n_e=1.571\text{--}1.577, n_o=1.577\text{--}1.583$ | $-0.0060$ | $0.0140\ (0.0082)$ | $2.69\text{--}2.72$ | 通道 $\text{Fe}^{2+}$ 与八面体 $\text{Fe}^{3+}$ 电荷转移致冰川蓝；明显无色/天蓝二色性；极高净度，无荧光。 |
| 摩根石 Morganite | $\text{Be}_3\text{Al}_2\text{Si}_6\text{O}_{18}\ (\text{Mn}^{2+}/\text{Cs})$ | 六方 | 一轴负 | $n_e=1.580\text{--}1.588, n_o=1.588\text{--}1.596$ | $-0.0080$ | $0.0140\ (0.0082)$ | $2.80\text{--}2.91$ | 富铯(Cs)使折射率与密度升高；$\text{Mn}^{2+}$ 致粉橙；明显浅粉/深蓝粉二色性；弱淡红荧光。 |
| 金色绿柱石 Heliodor | $\text{Be}_3\text{Al}_2\text{Si}_6\text{O}_{18}\ (\text{Fe}^{3+})$ | 六方 | 一轴负 | $n_e=1.568\text{--}1.575, n_o=1.574\text{--}1.581$ | $-0.0060$ | $0.0140\ (0.0082)$ | $2.68\text{--}2.72$ | $\text{O}^{2-}\to\text{Fe}^{3+}$ 电荷转移致明黄至金绿；弱黄/绿黄二色性；高透明度，无荧光。 |
| 红色绿柱石 Red Beryl | $\text{Be}_3\text{Al}_2\text{Si}_6\text{O}_{18}\ (\text{Mn}^{3+})$ | 六方 | 一轴负 | $n_e=1.564\text{--}1.568, n_o=1.570\text{--}1.574$ | $-0.0060$ | $0.0140\ (0.0082)$ | $2.66\text{--}2.70$ | 极罕见无水 $\text{Mn}^{3+}$ 致树莓红；明显紫红/橙红二色性；无荧光。 |
| 亚历山大变石 Alexandrite | $\text{BeAl}_2\text{O}_4\ (\text{Cr}^{3+})$ / 金绿宝石 | 斜方 | 二轴正 | $n_\alpha=1.743, n_\beta=1.746, n_\gamma=1.751$ | $+0.0076$ | $0.0171\ (0.0101)$ | $3.73$ | $\text{Cr}^{3+}$ 形成 $578\,\text{nm}$ 强吸收带与双透射窗，日光蓝绿↔白炽灯紫红；强三色性（绿/橙黄/紫红）；弱至中红荧光。 |
| 金绿宝石/猫眼 Chrysoberyl | $\text{BeAl}_2\text{O}_4\ (\text{Fe}^{3+})$ | 斜方 | 二轴正 | $n_\alpha=1.744, n_\beta=1.747, n_\gamma=1.753$ | $+0.0080$ | $0.0171\ (0.0100)$ | $3.73$ | $\text{Fe}^{3+}$ 致蜂蜜黄绿；平行丝状管包体产生锐利猫眼亮带与侧打光“牛奶蜂蜜”散射效应。 |

#### B. 尖晶石与石榴石大族（11 项）

| 宝石名称 (中/英) | 化学成分 / 矿物族 | 晶系 | 光性特征 | 主折射率 $n_D$ | 双折射率 $\delta$ | 色散 $B\text{--}G$ ($F\text{--}C$) | 相对密度 SG | 致色机理、多色性、荧光与特殊光学效应 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 绝地武士/红尖晶石 Red Spinel | $\text{MgAl}_2\text{O}_4\ (\text{Cr}^{3+})$ | 等轴 | 均质体 | $1.716\text{--}1.720$ | $0.0000$ | $0.0202\ (0.0118)$ | $3.60$ | 低铁高铬呈霓虹红；极强 $\text{Cr}^{3+}$ 红荧光（$685\,\text{nm}$ 多线发射）赋予日光内燃感；无双折射。 |
| 钴蓝/灰蓝尖晶石 Blue Spinel | $\text{MgAl}_2\text{O}_4\ (\text{Co}^{2+}/\text{Fe}^{2+})$ | 等轴 | 均质体 | $1.716\text{--}1.735$ | $0.0000$ | $0.0202\ (0.0118)$ | $3.60\text{--}3.64$ | 四面体 $\text{Co}^{2+}$ 致电光钴蓝；$\text{Fe}^{2+}$ 高则趋向莫兰迪灰蓝/紫蓝，折射率略升。 |
| 镁铝榴石 Pyrope | $\text{Mg}_3\text{Al}_2(\text{SiO}_4)_3$ | 等轴 | 均质体 | $1.714\text{--}1.745$ | $0.0000$ | $0.0218\ (0.0127)$ | $3.74$ | $\text{Cr}^{3+}/\text{Fe}^{2+}$ 致血红至酒红；偶见晶格应变引起的微弱异常双折射（ADR）；无荧光。 |
| 铁铝榴石 Almandine | $\text{Fe}_3\text{Al}_2(\text{SiO}_4)_3$ | 等轴 | 均质体 | $1.770\text{--}1.820$ (典型 $1.790$) | $0.0000$ | $0.0238\ (0.0139)$ | $4.15\text{--}4.19$ | $\text{Fe}^{2+}$ 强吸收致深褐红/紫红；含交叉金红石针可呈四射或六射星光；无荧光。 |
| 锰铝榴石（芬达石）Spessartite | $\text{Mn}_3\text{Al}_2(\text{SiO}_4)_3$ | 等轴 | 均质体 | $1.790\text{--}1.815$ (典型 $1.800$) | $0.0000$ | $0.0267\ (0.0156)$ | $4.18$ | $\text{Mn}^{2+}$ 致明艳芬达橙；高折射率与高色散使其亮度与火彩突出；无荧光。 |
| 马莱亚石榴石 Malaya | $(\text{Mg,Mn,Fe})_3\text{Al}_2(\text{SiO}_4)_3$ | 等轴 | 均质体 | $1.740\text{--}1.800$ (典型 $1.765$) | $0.0000$ | $0.0245\ (0.0143)$ | $3.78\text{--}3.95$ | 镁铝-锰铝固溶体，呈帝王粉橙/蜜桃橙；微量 $\text{Cr}^{3+}$ 赋予台面红火，极少数低铁粉款具红荧光。 |
| 变色石榴石 Color-Change Garnet | $(\text{Mg,Mn})_3\text{Al}_2(\text{SiO}_4)_3\ (\text{V}/\text{Cr})$ | 等轴 | 均质体 | $1.750\text{--}1.775$ (典型 $1.760$) | $0.0000$ | $0.0248\ (0.0145)$ | $3.85\text{--}3.95$ | 高 $\text{V}^{3+}/\text{Cr}^{3+}$ 在 $575\,\text{nm}$ 形成强吸收带，蓝绿/青灰↔紫红/玫红剧烈变色；无多色性。 |
| 红榴石 Rhodolite | $(\text{Mg,Fe})_3\text{Al}_2(\text{SiO}_4)_3$ | 等轴 | 均质体 | $1.740\text{--}1.770$ (典型 $1.760$) | $0.0000$ | $0.0230\ (0.0134)$ | $3.84$ | Mg/Fe 约 2:1，覆盆子紫红/玫瑰红，明度高于铁铝榴石；无荧光。 |
| 沙弗莱石 Tsavorite | $\text{Ca}_3\text{Al}_2(\text{SiO}_4)_3\ (\text{V}^{3+}/\text{Cr})$ | 等轴 | 均质体 | $1.734\text{--}1.744$ | $0.0000$ | $0.0277\ (0.0162)$ | $3.61$ | $\text{V}^{3+}$ 为主致电光翠绿；折射率与色散远高于祖母绿且净度极高；无多色性、无荧光。 |
| 桂榴石 Hessonite | $\text{Ca}_3\text{Al}_2(\text{SiO}_4)_3\ (\text{Fe}^{3+}/\text{Mn})$ | 等轴 | 均质体 | $1.740\text{--}1.750$ | $0.0000$ | $0.0270\ (0.0158)$ | $3.65$ | $\text{Fe}^{3+}/\text{Mn}^{2+}$ 致蜂蜜肉桂橙褐；内部典型“糖浆状”折射率微起伏流纹引起柔焦内散射。 |
| 翠榴石 Demantoid | $\text{Ca}_3\text{Fe}_2(\text{SiO}_4)_3\ (\text{Cr}^{3+})$ | 等轴 | 均质体 | $1.880\text{--}1.895$ (典型 $1.887$) | $0.0000$ | $0.0565\ (0.0330)$ | $3.86$ | 色散（$0.057$）超越钻石！亚金刚光泽顶级彩虹火彩；特征辐射状温石棉“马尾丝”包裹体。 |

#### C. 碧玺族、坦桑石、托帕石、锆石与主流高定彩宝（12 项）

| 宝石名称 (中/英) | 化学成分 / 矿物族 | 晶系 | 光性特征 | 主折射率 $n_D$ | 双折射率 $\delta$ | 色散 $B\text{--}G$ ($F\text{--}C$) | 相对密度 SG | 致色机理、多色性、荧光与特殊光学效应 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 帕拉伊巴碧玺 Paraiba Tourmaline | 含 $\text{Cu}^{2+}/\text{Mn}^{3+}$ 锂电气石 | 三方 | 一轴负 | $n_e=1.618\text{--}1.624, n_o=1.638\text{--}1.644$ | $-0.0200$ | $0.0169\ (0.0099)$ | $3.06$ | $\text{Cu}^{2+}$（$690\text{--}900\,\text{nm}$ 强红光吸收）致电光霓虹湖水蓝/薄荷绿；显著二色性与刻面重影。 |
| 卢比莱红碧玺 Rubellite | 含 $\text{Mn}^{3+}$ 锂电气石 | 三方 | 一轴负 | $n_e=1.620\text{--}1.625, n_o=1.639\text{--}1.645$ | $-0.0200$ | $0.0169\ (0.0099)$ | $3.06$ | $\text{Mn}^{3+}$ 致深洋红/鸽血红；极强二色性（深红/浅粉橙），沿 $c$ 轴吸收极强。 |
| 蓝/铬绿碧玺 Indicolite / Chrome | 含 $\text{Fe}^{2+}/\text{Cr}^{3+}/\text{V}^{3+}$ 电气石 | 三方 | 一轴负 | $n_e=1.622\text{--}1.628, n_o=1.642\text{--}1.650$ | $-0.0210$ | $0.0170\ (0.0099)$ | $3.08$ | 极强二色性（“封闭 $c$ 轴”典型代表）；双折射达 $0.020\text{--}0.025$ 可见明显后刻面重影。 |
| 坦桑石 Tanzanite | $\text{Ca}_2\text{Al}_3(\text{SiO}_4)_3(\text{OH})\ (\text{V}^{3+})$ | 斜方 | 二轴正 | $n_\alpha=1.691, n_\beta=1.694, n_\gamma=1.703$ | $+0.0120$ | $0.0298\ (0.0174)$ | $3.35$ | 极强三色性教科书样本：热处理后呈皇家蓝/紫罗兰/酒红三色转换；色散高。 |
| 帝王/蓝托帕石 Topaz | $\text{Al}_2\text{SiO}_4(\text{F,OH})_2$ | 斜方 | 二轴正 | $n_\alpha=1.610\text{--}1.629, n_\gamma=1.618\text{--}1.638$ | $+0.0085$ | $0.0140\ (0.0082)$ | $3.53$ | 帝王托帕由 $\text{Cr}^{3+}$ 与色心致雪莉酒橙粉（弱橙黄荧光）；蓝托帕由辐照色心致色；中等三色性。 |
| 高型锆石 High Zircon | $\text{ZrSiO}_4$ | 四方 | 一轴正 | $n_o=1.925, n_e=1.984$ | $+0.0590$ | $0.0386\ (0.0226)$ | $4.68$ | 亚金刚光泽 + 高色散（$0.039$）+ 极强双折射（$+0.059$），肉眼可见剧烈双影；蓝锆强蓝/无色二色性。 |
| 低型锆石 Low Zircon | $\text{ZrSiO}_4$ (辐射蜕晶质) | 准非晶 | 近均质 | $1.780\text{--}1.840$ | $0.000\text{--}0.005$ | $0.0350\ (0.0205)$ | $3.95\text{--}4.10$ | 微量 U/Th $\alpha$ 衰变破坏晶格导致 RI 与双折射骤降，常呈橄榄绿至褐绿，具 $\text{U}^{4+}\ 653.5\,\text{nm}$ 吸收线。 |
| 橄榄石 Peridot | $(\text{Mg,Fe})_2\text{SiO}_4$ | 斜方 | 二轴正 | $n_\alpha=1.653, n_\beta=1.670, n_\gamma=1.689$ | $+0.0360$ | $0.0198\ (0.0116)$ | $3.34$ | 自色矿物（$\text{Fe}^{2+}$ 致黄绿）；高双折射（$+0.036$）产生显著后刻面棱线重影与油润丝绒反光。 |
| 紫锂辉石 Kunzite | $\text{LiAlSi}_2\text{O}_6\ (\text{Mn}^{3+})$ | 单斜 | 二轴正 | $n_\alpha=1.660, n_\beta=1.666, n_\gamma=1.676$ | $+0.0160$ | $0.0170\ (0.0100)$ | $3.18$ | 极强三色性（紫粉/浅粉/无色），台面须垂直 $c$ 轴切割；显著橙粉紫外荧光与磷光。 |
| 红柱石 Andalusite | $\text{Al}_2\text{SiO}_5\ (\text{Fe}^{3+}/\text{Mn}^{3+})$ | 斜方 | 二轴负 | $n_\alpha=1.632, n_\beta=1.638, n_\gamma=1.643$ | $-0.0110$ | $0.0158\ (0.0093)$ | $3.15$ | 极强三色性（橄榄黄绿/暖褐橙/深红），肉眼即可在长条切工中同时看到红绿双色。 |
| 堇青石 Iolite | $(\text{Mg,Fe})_2\text{Al}_4\text{Si}_5\text{O}_{18}$ | 斜方 | 二轴负 | $n_\alpha=1.542, n_\beta=1.547, n_\gamma=1.551$ | $-0.0090$ | $0.0170\ (0.0100)$ | $2.61$ | 极强三色性（紫罗兰蓝/浅灰蓝/淡黄白）；低折射率呈清透玻璃光泽；无荧光。 |
| 方柱石 Scapolite | $(\text{Na,Ca})_4\text{Al}_{3\text{--}6}\text{Si}_{6\text{--}9}\text{O}_{24}$ | 四方 | 一轴负 | $n_e=1.540\text{--}1.555, n_o=1.550\text{--}1.575$ | $-0.010\text{--}0.022$ | $0.0170\ (0.0100)$ | $2.60\text{--}2.74$ | 强紫外荧光（黄橙/紫）；深紫款极强紫/无色二色性；含平行针状包体可出猫眼效应。 |

#### D. 石英族、长石族、欧泊与生物/特殊结构光学效应宝石（10 项）

| 宝石名称 (中/英) | 化学成分 / 矿物族 | 晶系 | 光性特征 | 主折射率 $n_D$ | 双折射率 $\delta$ | 色散 $B\text{--}G$ ($F\text{--}C$) | 相对密度 SG | 致色机理、多色性、荧光与特殊光学效应 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 无色水晶/紫黄晶 Quartz / Ametrine | $\text{SiO}_2$ / 石英族 | 三方 | 一轴正 | $n_o=1.5442, n_e=1.5533$ | $+0.0091$ | $0.0133\ (0.0078)$ | $2.65$ | 具旋光性（Optical Activity）；紫黄晶呈现宏观空间非均质色带（Color Zoning）吸收场。 |
| 紫水晶/黄水晶 Amethyst / Citrine | $\text{SiO}_2\ (\text{Fe}^{4+}/\text{Fe}^{3+})$ | 三方 | 一轴正 | $n_o=1.5442, n_e=1.5533$ | $+0.0091$ | $0.0133\ (0.0078)$ | $2.65$ | 紫晶由辐照 $\text{Fe}^{4+}$ 色心致色具蓝紫/红紫二色性；黄水晶由 $\text{Fe}^{3+}$ 电荷转移致暖金黄。 |
| 月光石 Moonstone | $\text{KAlSi}_3\text{O}_8 / \text{NaAlSi}_3\text{O}_8$ | 单斜 | 二轴负 | $n_\alpha=1.518, n_\beta=1.522, n_\gamma=1.526$ | $-0.0080$ | $0.0120\ (0.0070)$ | $2.58$ | 碱长石交替纳米出溶片层引发薄膜干涉与瑞利散射（月光效应 Adularescence）：薄片呈蓝光，厚片呈白光。 |
| 拉长石 Labradorite | $(\text{Ca,Na})(\text{Al,Si})_4\text{O}_8$ | 三斜 | 二轴正 | $n_\alpha=1.559, n_\beta=1.563, n_\gamma=1.568$ | $+0.0090$ | $0.0120\ (0.0070)$ | $2.69$ | 内部 $50\text{--}300\,\text{nm}$ 周期性博格尔德片层引发强艾里薄膜干涉（拉长晕彩），蓝/绿/金/橙全色变幻。 |
| 日光石 Sunstone | $(\text{Na,Ca})(\text{Al,Si})_4\text{O}_8$ (Cu/$\text{Fe}_2\text{O}_3$) | 三斜 | 二轴正 | $n_\alpha=1.537, n_\beta=1.542, n_\gamma=1.547$ | $+0.0100$ | $0.0120\ (0.0070)$ | $2.65$ | 俄勒冈含自然铜薄片（红绿体色+铜金砂金闪光）；印度/挪威含六方赤铁矿微片产生橘红砂金效应。 |
| 贵黑欧泊 Precious Black Opal | $\text{SiO}_2\cdot n\text{H}_2\text{O}$ | 非晶 | 均质体 | $1.44\text{--}1.46$ | $0.0000$ | $0.0017\ (0.0010)$ | $2.10$ | $150\text{--}350\,\text{nm}$ 硅球 FCC/HCP 密堆积布拉格衍射变彩；深灰黑体色吸收杂散白光使饱和度达极致。 |
| 白欧泊/火欧泊 White / Fire Opal | $\text{SiO}_2\cdot n\text{H}_2\text{O}$ | 非晶 | 均质体 | $1.43\text{--}1.46$ | $0.0000$ | $0.0017\ (0.0010)$ | $2.00\text{--}2.12$ | 白欧泊乳白散射强、变彩柔和；火欧泊为透明至半透明橘红体色（氧化铁纳米粒子吸收与次表面散射）。 |
| 天然/海水珍珠 Pearl | $\text{CaCO}_3$ (文石) + 贝壳素 | 斜方(微晶) | 多层复合 | $n_{\text{eff}}\approx 1.53\text{--}1.68$ | 微晶 $0.155$ | 干涉主导 | $2.71\text{--}2.78$ | 数百层厚约 $300\text{--}500\,\text{nm}$ 砖泥状文石微片构成多层薄膜干涉（伴彩 Orient）+ 温润珠光。 |
| 琥珀/蓝珀 Amber / Blue Amber | $\text{C}_{10}\text{H}_{16}\text{O}$ / 有机树脂 | 非晶 | 均质体 | $1.539\text{--}1.545$ | $0.0000$ | 极低 | $1.05\text{--}1.10$ | 多米尼加蓝珀在日光紫外激发下呈极强蓝绿表面荧光（芘类芳烃），透射仍呈金黄（强烈 BBRRDF 分离）。 |
| 萤石 Fluorite | $\text{CaF}_2$ / 卤化物 | 等轴 | 均质体 | $1.434$ | $0.0000$ | $0.0070\ (0.0041)$ | $3.18$ | “荧光”词源矿物！$\text{Eu}^{2+}$ 致强蓝紫紫外荧光；极低折射率与色散（$V_d \approx 95$），常具锐利几何色带。 |

#### E. 多晶质玉石集合体（次表面多重散射 SSS 主导 — 4 项）

| 宝石名称 (中/英) | 化学成分 / 矿物族 | 晶系 | 光性特征 | 主折射率 $n_D$ | 双折射率 $\delta$ | 色散 | 相对密度 SG | 光学与散射机理 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 翡翠（硬玉）Jadeite | $\text{NaAlSi}_2\text{O}_6$ / 多晶辉石 | 单斜(多晶) | 集合体 | $1.654\text{--}1.667$ (点测 $1.66$) | 集合体 (单晶 $0.013$) | 微弱 | $3.30\text{--}3.38$ | 玻璃种/冰种细粒交织晶界散射极低，呈现高透明度+“起荧/起胶”强次表面光学辉光；$\text{Cr}^{3+}$ 致帝王绿。 |
| 和田玉（软玉）Nephrite | $\text{Ca}_2(\text{Mg,Fe})_5\text{Si}_8\text{O}_{22}(\text{OH})_2$ | 单斜(多晶) | 集合体 | $1.606\text{--}1.632$ (点测 $1.61$) | 集合体 (单晶 $0.026$) | 微弱 | $2.95\text{--}3.02$ | 微米级透闪石毛毡状纤维交织产生短平均自由程各向同性次表面散射（SSS），呈现“羊脂油脂光泽”。 |
| 绿松石 Turquoise | $\text{CuAl}_6(\text{PO}_4)_4(\text{OH})_8\cdot 4\text{H}_2\text{O}$ | 三斜(多晶) | 不透明集合体 | $1.61\text{--}1.65$ (点测 $1.61$) | 集合体 | — | $2.60\text{--}2.85$ | $\text{Cu}^{2+}$ 致天蓝、$\text{Fe}^{3+}$ 致绿调；微孔隐晶质结构决定强漫反射与蜡状至亚玻璃光泽。 |
| 青金石 Lapis Lazuli | 青金岩 (含方钠石+黄铁矿) | 等轴(主相) | 不透明集合体 | $\approx 1.50$ (黄铁矿金属相) | — | — | $2.70\text{--}2.90$ | $\text{S}_3^-$ 自由基阴离子电荷转移致群青蓝；内部散布高复折射率黄铁矿（$\text{FeS}_2$）金属微晶星点反光。 |

#### F. 罕见极值光学宝石与合成光学基准材料（8 项）

| 宝石名称 (中/英) | 化学成分 / 矿物族 | 晶系 | 光性特征 | 主折射率 $n_D$ | 双折射率 $\delta$ | 色散 $B\text{--}G$ ($F\text{--}C$) | 相对密度 SG | 致色机理、多色性、荧光与特殊光学效应 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 蓝锥矿 Benitoite | $\text{BaTiSi}_3\text{O}_9$ | 六方 | 一轴正 | $n_o=1.757, n_e=1.804$ | $+0.0470$ | $0.039\text{--}0.046\ (0.0261)$ | $3.65$ | $\text{Ti}^{4+}\text{--}\text{O}^{2-}$ 电荷转移致蓝宝石蓝；超高色散 + 强双折射 + 极强蓝/无色二色性 + 短波紫外强霓虹蓝荧光。 |
| 榍石 Sphene (Titanite) | $\text{CaTiOSiO}_4$ | 单斜 | 二轴正 | $n_\alpha=1.885, n_\beta=1.905, n_\gamma=2.010$ | $+0.105\text{--}0.135$ | $0.0510\ (0.0295)$ | $3.52$ | 同时拥有超越钻石的色散（$0.051$）与超高双折射（$>0.105$），爆炸级彩火与极其强烈的双影；强三色性。 |
| 铬透辉石 Chrome Diopside | $\text{CaMgSi}_2\text{O}_6\ (\text{Cr}^{3+})$ | 单斜 | 二轴正 | $n_\alpha=1.668, n_\beta=1.675, n_\gamma=1.698$ | $+0.0280$ | $0.0170\ (0.0100)$ | $3.29$ | $\text{Cr}^{3+}$ 致深翠绿；高双折射（$+0.028$）可见明显棱线重影；弱至中等黄绿/深绿多色性。 |
| 霓虹蓝磷灰石 Neon Apatite | $\text{Ca}_5(\text{PO}_4)_3(\text{F,Cl,OH})$ | 六方 | 一轴负 | $n_e=1.632, n_o=1.636$ | $-0.0040$ | $0.0130\ (0.0076)$ | $3.18$ | 稀土元素与色心致帕拉伊巴般霓虹海蓝；显著蓝/黄绿二色性；常具明显紫/黄紫外荧光。 |
| 天然/合成金红石 Rutile | $\text{TiO}_2$ | 四方 | 一轴正 | $n_o=2.613, n_e=2.909$ | $+0.2957$ | $0.3123\ (0.164\ o)$ | $4.25$ | 光学极值标本：超高折射率（$>2.6$）、超钻石 7 倍色散与 $+0.296$ 极端双折射，双折射与色散压力测试基准。 |
| 合成莫桑石 Synthetic Moissanite | $\text{SiC}$ (6H 多型) | 六方 | 一轴正 | $n_o=2.647, n_e=2.689$ | $+0.0415$ | $0.104\text{--}0.112\ (0.0635)$ | $3.22$ | 折射率与色散均远超钻石，标志性“迪斯科彩火”；正一轴双折射（$+0.042$）使亭部可见明显重影。 |
| 立方氧化锆 Cubic Zirconia (CZ) | $\text{ZrO}_2\ (\text{Y}_2\text{O}_3\text{稳定})$ | 等轴 | 均质体 | $2.158$ | $0.0000$ | $0.0604\ (0.0346)$ | $5.80$ | 等轴无双折射；高色散（$0.060$）易显宽带橙蓝火彩；表面反射率（$13.4\%$）略低于钻石（$17.2\%$）。 |
| YAG / GGG / Schott N-BK7 / F2 | 激光晶体与光学玻璃基准 | 等轴/非晶 | 均质体 | YAG $1.833$ / GGG $1.970$ / BK7 $1.517$ / F2 $1.620$ | $0.0000$ | GGG $0.0445$ / BK7 $0.0138$ | $4.55\text{--}7.05$ / $2.51\text{--}3.60$ | GGG 色散（$0.0445$）与钻石近乎一致；N-BK7（$V_d=64.2$）、F2（$V_d=36.4$）用于校验 Sellmeier 与菲涅尔求解器。 |

### 7.2 典型宝石与光学晶体实测 Sellmeier 精确色散系数库

标准形式：$n^2(\lambda) = 1 + \frac{B_1 \lambda^2}{\lambda^2 - C_1} + \frac{B_2 \lambda^2}{\lambda^2 - C_2} + \frac{B_3 \lambda^2}{\lambda^2 - C_3}$（$\lambda$ 单位 $\mu\text{m}$，$C_i$ 单位 $\mu\text{m}^2$）：

| 晶体 / 偏振模式 | $B_1$ | $C_1\ (\mu\text{m}^2)$ | $B_2$ | $C_2\ (\mu\text{m}^2)$ | $B_3$ | $C_3\ (\mu\text{m}^2)$ | 适用波段 & 文献来源 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **金刚石 Diamond ($\text{C}$)** | $0.3306$ | $0.030625$ ($0.1750^2$) | $4.3356$ | $0.011236$ ($0.1060^2$) | — | — | $0.226\text{--}0.760\,\mu\text{m}$; Peter (1923) |
| **刚玉 Corundum ($o$-wave)** | $1.43134930$ | $5.2799261 \times 10^{-3}$ | $0.65054713$ | $1.42382647 \times 10^{-2}$ | $5.3414021$ | $325.017834$ | $0.265\text{--}5.577\,\mu\text{m}$; Malitson (1962) |
| **刚玉 Corundum ($e$-wave)** | $1.5039759$ | $5.48041129 \times 10^{-3}$ | $0.55069141$ | $1.47994281 \times 10^{-2}$ | $6.5927379$ | $402.89514$ | $0.265\text{--}5.577\,\mu\text{m}$; Malitson & Dodge (1972) |
| **镁铝尖晶石 Spinel ($\text{MgAl}_2\text{O}_4$)** | $1.8938$ | $9.8843 \times 10^{-3}$ | $3.0755$ | $250.4623$ | — | — | $0.35\text{--}5.5\,\mu\text{m}$; Tropf & Thomas (1991) |
| **熔融石英 Fused Silica ($\text{SiO}_2$)** | $0.6961663$ | $4.679148 \times 10^{-3}$ | $0.4079426$ | $1.351206 \times 10^{-2}$ | $0.8974794$ | $97.93400$ | $0.21\text{--}3.71\,\mu\text{m}$; Malitson (1965) |
| **硼硅冠玻璃 Schott N-BK7** | $1.03961212$ | $6.00069867 \times 10^{-3}$ | $0.231792344$ | $2.00179144 \times 10^{-2}$ | $1.01046945$ | $103.560653$ | $0.30\text{--}2.50\,\mu\text{m}$; Schott Catalog |
| **氟化镁 $\text{MgF}_2$** | $0.48755108$ | $1.882178 \times 10^{-3}$ | $0.39875031$ | $8.951888 \times 10^{-3}$ | $2.3120353$ | $566.13559$ | $0.20\text{--}7.04\,\mu\text{m}$; Dodge (1984) |

**补充公式**：
* **$\alpha$-水晶洛朗多项式精确色散**（$\lambda$ 单位 $\mu\text{m}$）：
  $$n_o^2(\lambda) = 2.3573 - 0.01170\lambda^2 + 0.01054\lambda^{-2} + 1.3414\times 10^{-4}\lambda^{-4} - 4.4537\times 10^{-7}\lambda^{-6}$$
  $$n_e^2(\lambda) = 2.3849 - 0.01259\lambda^2 + 0.01079\lambda^{-2} + 1.6518\times 10^{-4}\lambda^{-4} - 1.9474\times 10^{-6}\lambda^{-6}$$
* **稀缺彩宝两项 Cauchy 反解公式**（基于 $n_D$ 与 $B\text{--}G$ 色散）：
  $$B = \frac{\mathrm{Dispersion}(B-G)}{0.4308^{-2} - 0.6870^{-2}} \approx \frac{\mathrm{Dispersion}(B-G)}{3.27035}, \qquad A = n_D - \frac{B}{0.5893^2}$$

---

## 第八章 核心学术参考文献详目

1. **Guy, S. & Soler, C. (2004).** *Graphics Gems Revisited: Fast and Physically-Based Rendering of Gemstones.* ACM Transactions on Graphics (SIGGRAPH 2004), 23(3), 231–238.
2. **Völker, S. & Hamann, B. (2012).** *Real-Time Rendering of Cut Diamonds.* Technical Report, IDAV, UC Davis.
3. **Sun, Y., Fracchia, F. D., & Drew, M. S. (2000).** *Rendering Diamonds.* Proceedings of the 11th Western Computer Graphics Symposium (WCGS 2000), 9–15.
4. **Weidlich, A. & Wilkie, A. (2008).** *Realistic Rendering of Birefringency in Uniaxial Crystals.* ACM Transactions on Graphics (TOG), 27(1), Article 6, 1–12.
5. **Weidlich, A. & Wilkie, A. (2008).** *Modeling Aventurescent Gems with Procedural Textures.* Technical Report TR-186-2-08-03, TU Wien.
6. **Wilkie, A., Tobler, R. F., & Purgathofer, W. (2001).** *Combined Rendering of Polarization and Fluorescence Effects.* Rendering Techniques (EGWR 2001), 197–204.
7. **Wilkie, A., Nawaz, S., Droske, M., Weidlich, A., & Hanika, J. (2014).** *Hero Wavelength Spectral Sampling.* Computer Graphics Forum (EGSR 2014), 33(4), 123–131.
8. **Belcour, L. & Barla, P. (2017).** *A Practical Extension to Microfacet Theory for the Modeling of Varying Iridescence.* ACM Transactions on Graphics (SIGGRAPH 2017), 36(4), Article 65.
9. **Jung, A., Hanika, J., Marschner, S., & Dachsbacher, C. (2018).** *A Simple Diffuse Fluorescent BBRRDF Model.* Eurographics Workshop on Material Appearance Modeling (MAM / EGSR 2018), 15–18.
10. **Steinberg, S. (2019).** *Analytic Spectral Integration of Birefringence-Induced Iridescence.* Computer Graphics Forum, 38(4), 1–10.
11. **Zeltner, T., Georgiev, I., & Jakob, W. (2020).** *Specular Manifold Sampling for Rendering High-Frequency Caustics and Glints.* ACM Transactions on Graphics (SIGGRAPH 2020), 39(4), Article 149.
12. **Born, M. & Wolf, E. (1999).** *Principles of Optics: Electromagnetic Theory of Propagation, Interference and Diffraction of Light* (7th ed.). Cambridge University Press.
13. **Palik, E. D. (Ed.) (1991) / Peter, F. (1923) / Malitson, I. H. (1962) / Ghosh, G. (1999).** *Handbook of Optical Constants of Solids* (Vol. I–III, Academic Press); *Z. Physik* 15; *JOSA* 52; *Optics Communications* 163.
14. **Nassau, K. (2001) / GIA.** *The Physics and Chemistry of Color: The Fifteen Causes of Color* (2nd ed., Wiley-Interscience) & *GIA Gemological Property Tables*.