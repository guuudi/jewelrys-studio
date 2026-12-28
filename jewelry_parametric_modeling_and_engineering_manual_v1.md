# 珠宝参数化建模几何原理与工业制造技术规范手册（v1.0）

> **定位与性质**：本手册为珠宝参数化 CAD 引擎（WebGL/Three.js、OpenCascade/CadQuery、Rhino/Grasshopper、Blender）与失蜡铸造/3D 打印生产管线的底层数学原理与工业级技术规范（Source of Truth）。
> **理论来源**：*The NURBS Book* (Piegl & Tiller)、*Polygon Mesh Processing* (Botsch et al.)、*Computation of Rotation Minimizing Frames* (Wang et al., ACM TOG 2008)、*Advanced Jewellery CAD Modelling in Rhino* (Jack Meyer)、*Santa Fe Symposium on Jewelry Manufacturing Technology* 历年工程实测论文、*Diamond Setting* (Wooding)、*Amateur Gemstone Faceting* (Tom Herbst)、ISO 8653 / GB/T 11887 / GIA 切工几何规范。

---

## 目录

1. [第一章  珠宝计算几何与参数化曲面建模底层原理](#第一章--珠宝计算几何与参数化曲面建模底层原理)
2. [第二章  宝石切工参数化几何与交点切磨法（Meet-Point Faceting）](#第二章--宝石切工参数化几何与交点切磨法meet-point-faceting)
3. [第三章  参数化排石算法与六大工业镶口几何模型](#第三章--参数化排石算法与六大工业镶口几何模型)
4. [第四章  戒托空间防穿模约束与水密二流形拓扑校验规范](#第四章--戒托空间防穿模约束与水密二流形拓扑校验规范)
5. [第五章  国际手寸与首饰人体工学工程尺寸规范](#第五章--国际手寸与首饰人体工学工程尺寸规范)
6. [第六章  珠宝工业 CAD 最小壁厚、爪径与镶嵌公差技术规范](#第六章--珠宝工业-cad-最小壁厚爪径与镶嵌公差技术规范)
7. [第七章  贵金属冶金常数、铸造收缩率与计重换算规范](#第七章--贵金属冶金常数铸造收缩率与计重换算规范)
8. [第八章  3D 打印切片精度、倒模交付与工程图/石单数据规范](#第八章--3d-打印切片精度倒模交付与工程图石单数据规范)
9. [第九章  核心技术书籍与行业标准参考文献详目](#第九章--核心技术书籍与行业标准参考文献详目)

---

## 第一章  珠宝计算几何与参数化曲面建模底层原理

### 1.1 非均匀有理 B 样条（NURBS）数学表达

工业级珠宝 CAD 内核（Rhino、MatrixGold、OpenCascade）以 **NURBS（Non-Uniform Rational B-Splines）** 作为核心几何基元，因其能用同一数学形式**精确表示**戒圈内圆、椭圆戒面等二次圆锥曲线以及自由造型花托曲面。

#### 1.1.1 Cox–de Boor B 样条基函数递归定义

给定非递减节点向量 $U = \{u_0, u_1, \dots, u_m\}$（其中 $m = n + p + 1$，$p$ 为次数，$n+1$ 为控制点个数），第 $i$ 个 $p$ 次 B 样条基函数 $N_{i,p}(u)$ 递归定义为：

$$N_{i,0}(u) = \begin{cases} 1, & u_i \le u < u_{i+1} \\ 0, & \text{其他} \end{cases}$$

$$N_{i,p}(u) = \frac{u - u_i}{u_{i+p} - u_i} N_{i,p-1}(u) + \frac{u_{i+p+1} - u}{u_{i+p+1} - u_{i+1}} N_{i+1,p-1}(u)$$

#### 1.1.2 有理 NURBS 曲线与张量积曲面

引入控制点齐次权因子 $w_i > 0$（例如用 9 控制点 2 次 NURBS 精确构造标准整圆时，角点权因子取 $w = \cos(45^\circ) = \frac{\sqrt{2}}{2}$），NURBS 曲线与曲面定义为：

$$\mathbf{C}(u) = \frac{\sum_{i=0}^{n} N_{i,p}(u)\, w_i\, \mathbf{P}_i}{\sum_{i=0}^{n} N_{i,p}(u)\, w_i}, \qquad \mathbf{S}(u,v) = \frac{\sum_{i=0}^{n} \sum_{j=0}^{m} N_{i,p}(u)\, N_{j,q}(v)\, w_{i,j}\, \mathbf{P}_{i,j}}{\sum_{i=0}^{n} \sum_{j=0}^{m} N_{i,p}(u)\, N_{j,q}(v)\, w_{i,j}}$$

#### 1.1.3 珠宝抛光面的几何连续性（$G^0 / G^1 / G^2$）规范

贵金属抛光至镜面（$R_a < 0.02\,\mu\text{m}$）后，任何曲率突变都会在灯光反射下产生肉眼可见的“折痕”或“斑马纹断裂”。

| 连续性等级 | 数学条件 | 表面高光反射特征 | 珠宝 CAD 适用部位 |
| :---: | :--- | :--- | :--- |
| **$G^0$（位置连续）** | $\mathbf{C}_1(1) = \mathbf{C}_2(0)$ | 明显尖锐棱线，反射条纹断开 | 阶梯倒角边、刻面转折、铲边镶边墙 |
| **$G^1$（切线连续）** | $\mathbf{C}_1'(1) = \lambda \mathbf{C}_2'(0),\ \lambda > 0$ | 无尖棱，但反射高光带出现明显“拐折” | 隐藏内侧过渡、副爪根部焊点倒角 |
| **$G^2$（曲率连续）** | 切向量同向且曲率向量 $\boldsymbol{\kappa}_1(1) = \boldsymbol{\kappa}_2(0)$ | 镜面反射条纹光滑连贯，无视觉畸变 | **戒臂外弧、大面积光面素圈、教堂式戒肩过渡** |

---

### 1.2 戒臂与镶爪扫掠标架：旋转最小化标架（RMF）

生成戒臂、扭臂、教堂式分叉肩部或曲线弧形爪时，需沿空间三维脊线 $\mathbf{x}(t)$ 扫掠二维截面轮廓。

* **Frenet-Serret 标架的工程缺陷**：经典 Frenet 标架 $\mathbf{T} = \mathbf{x}'/\|\mathbf{x}'\|$、$\mathbf{N} = \mathbf{T}'/\|\mathbf{T}'\|$、$\mathbf{B} = \mathbf{T} \times \mathbf{N}$ 在直线段（曲率 $\kappa = 0$）未定义，且在三维空间拐点处会发生 **$180^\circ$ 瞬间翻转**，导致戒臂或爪部网格瞬间扭成“麻花”并产生严重非流形自交。
* **旋转最小化标架（Rotation Minimizing Frame, RMF / Bishop Frame）**：标架绕切向量 $\mathbf{T}$ 的角速度恒为零（无多余自转）。在离散路径点 $\{\mathbf{x}_i\}_{i=0}^N$ 上，**Wang et al. (ACM TOG 2008)** 的**双反射算法（Double Reflection Method）**具备 $O(h^4)$ 四阶精度且无奇异点：

给定第 $i$ 点标架 $(\mathbf{t}_i, \mathbf{r}_i, \mathbf{s}_i)$（$\mathbf{t}_i$ 为单位切向，$\mathbf{r}_i$ 为参考法向，$\mathbf{s}_i = \mathbf{t}_i \times \mathbf{r}_i$），递推计算第 $i+1$ 点标架：

1. **第一次反射**（跨弦向量 $\mathbf{v}_1 = \mathbf{x}_{i+1} - \mathbf{x}_i$，$c_1 = \mathbf{v}_1 \cdot \mathbf{v}_1$）：
   $$\mathbf{r}_i^L = \mathbf{r}_i - \frac{2}{c_1}(\mathbf{v}_1 \cdot \mathbf{r}_i)\mathbf{v}_1, \qquad \mathbf{t}_i^L = \mathbf{t}_i - \frac{2}{c_1}(\mathbf{v}_1 \cdot \mathbf{t}_i)\mathbf{v}_1$$
2. **第二次反射**（对齐切向量 $\mathbf{v}_2 = \mathbf{t}_{i+1} - \mathbf{t}_i^L$，$c_2 = \mathbf{v}_2 \cdot \mathbf{v}_2$）：
   $$\mathbf{r}_{i+1} = \mathbf{r}_i^L - \frac{2}{c_2}(\mathbf{v}_2 \cdot \mathbf{r}_i^L)\mathbf{v}_2, \qquad \mathbf{s}_{i+1} = \mathbf{t}_{i+1} \times \mathbf{r}_{i+1}$$
3. **闭合戒圈扭转角闭合校正**：对于闭合环形脊线（$\mathbf{x}_N = \mathbf{x}_0$），若终点参考向量 $\mathbf{r}_N$ 与起点 $\mathbf{r}_0$ 存在累计和乐扭转角 $\Delta\psi$，则沿弧长 $s_i$ 线性回转 $-\frac{s_i}{L_{\text{total}}}\Delta\psi$ 以实现严格无缝闭合。

---

### 1.3 戒臂截面参数方程与渐变规律

设局部截面坐标系中 $u$ 为戒臂宽度方向（半宽 $a = W/2$），$v$ 为径向厚度方向（总厚 $T$，$v=0$ 为戒圈内径基准面，$v=T$ 为戒臂外顶面）：

#### 1.3.1 统一超椭圆截面族（Superellipse / Lamé Curve）

$$\left|\frac{u}{a}\right|^{m} + \left|\frac{v - T/2}{T/2}\right|^{m} = 1$$

* **$m = 2$**：标准椭圆舒适内弧截面（**Full Court / Comfort Fit**），佩戴滑顺度最高，适合宽戒臂与高定素圈。
* **$m \in [4, 8]$**：微圆角平壁截面（**Flat with Softened Edges**），兼具现代建筑感与抗刮手感；外边缘倒角半径（Fillet）标准为 $r_f \in [0.15, 0.30]\,\text{mm}$。
* **D 形截面（Half-Round / D-Shape）**：内侧采用大曲率舒适内弧（弧高 $h_{\text{comfort}} \in [0.15, 0.30]\,\text{mm}$），外侧采用半圆或椭圆拱形 $v(u) = h_{\text{comfort}} + (T - h_{\text{comfort}})\sqrt{1 - (u/a)^2}$。
* **刀锋截面（Knife-Edge）**：左右两侧用对称二次贝塞尔曲线在顶部 $u=0, v=T$ 处以锐脊相交（顶部保留 $r_{\text{tip}} \in [0.15, 0.25]\,\text{mm}$ 极小防割手圆角）。

#### 1.3.2 环向渐变戒臂函数（Tapering Shank）

以戒圈底部（6 点钟位置）为 $\theta = 0$，戒头顶部（12 点钟位置）为 $\theta = \pi$，通过光滑余弦混合控制底部与肩部尺寸过渡：

$$f(\theta) = \frac{1 - \cos(\theta)}{2} \in [0, 1], \qquad W(\theta) = W_{\text{bottom}} + (W_{\text{shoulder}} - W_{\text{bottom}}) \cdot f(\theta)^\gamma$$

$$T(\theta) = T_{\text{bottom}} + (T_{\text{shoulder}} - T_{\text{bottom}}) \cdot f(\theta)^\gamma$$

其中过渡指数 $\gamma \in [1.0, 2.5]$：$\gamma = 1$ 为均匀柔和渐变，$\gamma > 1.5$ 为底部大段等厚、近肩部快速收窄（Pinch / Cathedral 视觉收腰）。

---

## 第二章  宝石切工参数化几何与交点切磨法（Meet-Point Faceting）

### 2.1 半空间凸多面体刻面数学构造

所有标准刻面宝石（圆钻、枕形、祖母绿切、雷迪恩、梨形等）在几何拓扑上均为**严格凸多面体**（除心形顶凹腰沟外），可用 $M$ 个外法向线性半空间交集精确定义：

$$\mathcal{G} = \bigcap_{k=1}^{M} \left\{\mathbf{p} \in \mathbb{R}^3 \mid \mathbf{n}_k \cdot \mathbf{p} \le d_k \right\}$$

#### 2.1.1 交点切磨法（Meet-Point Faceting）平面方程

在切磨工艺与参数化建模中，每个刻面 $k$ 由两个角度唯一确定：**方位角（Index Azimuth）** $\phi_k \in [0, 2\pi)$ 与 **切磨倾角（Elevation / Tilt Angle）** $\alpha_k \in [0, \pi/2]$（刻面与腰棱水平面 $z=0$ 的夹角）：

* **冠部刻面外法线**（指向 $+z$ 上方）：
  $$\mathbf{n}_k^{\text{crown}} = \left( \sin\alpha_k \cos\phi_k,\ \sin\alpha_k \sin\phi_k,\ +\cos\alpha_k \right)$$
* **亭部刻面外法线**（指向 $-z$ 下方）：
  $$\mathbf{n}_k^{\text{pav}} = \left( \sin\alpha_k \cos\phi_k,\ \sin\alpha_k \sin\phi_k,\ -\cos\alpha_k \right)$$
* **交点截距约束（Meet-Point Constraint）**：若新刻面 $k$ 必须精确通过由先前三个刻面求交确定的目标交点 $\mathbf{p}_{\text{meet}}$（例如上腰面与冠主刻面在腰棱处的交点），其平面截距直接锁定为：
  $$d_k = \mathbf{n}_k \cdot \mathbf{p}_{\text{meet}}$$

#### 2.1.2 光学临界角对亭部切磨角的物理约束

依据全内反射定律，折射率为 $n$ 的宝石临界角为 $\theta_c = \arcsin(1/n)$。为使垂直射入台面的光线在亭部主刻面发生两次全反射并垂直返回台面（避免“亭部漏窗 Windowing”与“暗区闭色 Extinction”），亭角 $\alpha_p$ 必须严格满足：

$$\theta_c < \alpha_p < 45^\circ + \frac{1}{2}\arcsin\left(\frac{\sin\alpha_c}{n}\right)$$

* **钻石（$n=2.418,\ \theta_c=24.4^\circ$）**：标准理想亭角 $\alpha_p \in [40.6^\circ, 41.0^\circ]$，冠角 $\alpha_c \in [34.0^\circ, 35.0^\circ]$。
* **刚玉/尖晶石（$n \approx 1.72\text{–}1.77,\ \theta_c \approx 34.4^\circ\text{–}35.6^\circ$）**：理想亭角 $\alpha_p \in [41^\circ, 43^\circ]$，冠角 $\alpha_c \in [32^\circ, 38^\circ]$。
* **绿柱石/海蓝宝/祖母绿（$n \approx 1.577,\ \theta_c = 39.4^\circ$）**：亭角必须 $\alpha_p \ge 41^\circ\text{–}43^\circ$（一旦 $< 39.4^\circ$ 垂直光线直接透出底部，台面呈死灰漏窗）。

#### 2.1.3 凸多面体半空间转精确三角网格

由半空间集合 $\{(\mathbf{n}_k, d_k)\}$ 生成无裂缝渲染/CAD 网格的标准算法（**对偶凸包法 Dual Convex Hull** 或 **Sutherland-Hodgman 3D 平面裁剪法**）：
1. 构造包含宝石的足够大初始包围盒多面体；
2. 依次用每个平面 $\mathbf{n}_k \cdot \mathbf{p} = d_k$ 裁剪当前多面体，保留负半空间，并用所有新交点按逆时针排序封闭截面多边形；
3. 对每个凸多边形刻面做扇形三角化（Fan Triangulation），并为每个刻面赋予严格平坦法线（Flat Shading Normal $= \mathbf{n}_k$），禁止平滑法线插值破坏棱线锐度。

---

### 2.2 全品类 13 类标准切工比例参数与克拉估算公式库

以下比例均以**宝石最小腰径（宽度 $W$）为 $100\%$ 基准**（圆形为直径 $D$），符合 GIA 切工几何规范与商业高定彩宝标准：

| 切工名称 (中/英) | 典型长宽比 $L/W$ | 台面比 $T\%$ | 冠高比 $H_c\%$ | 冠角 $\alpha_c$ | 亭深比 $H_p\%$ | 亭角 $\alpha_p$ | 腰厚比 $H_g\%$ | 总深比 $D_{\text{tot}}\%$ | 标准刻面数 | 克拉系数 $K_{\text{shape}}$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **圆形明亮式 Round Brilliant** | 1.00 | 54–58% | 14.5–16.0% | 34.0–35.0° | 42.5–43.5% | 40.6–41.0° | 2.5–4.0% | 59.5–62.5% | 57 / 58 | **0.00180** |
| **枕形 Cushion（彩宝/钻石）** | 1.00–1.25 | 58–66% | 12.0–17.0% | 32–40° | 44–52% | 41–44° | 3.0–5.0% | 62–72% | 58 / 64 | **0.00220** |
| **祖母绿切 Emerald Step** | 1.30–1.50 | 60–68% | 11.0–15.0% | 35–42° | 44–50% | 41–45° | 3.0–5.0% | 62–70% | 49 / 57 | **0.00245** |
| **阿斯切 Asscher** | 1.00–1.05 | 60–68% | 12.0–16.0% | 36–42° | 46–52% | 42–45° | 3.0–5.0% | 65–74% | 58 / 74 | **0.00235** |
| **雷迪恩 Radiant** | 1.15–1.35 | 61–69% | 11.0–15.0% | 34–40° | 46–52% | 41–44° | 3.0–5.0% | 63–70% | 70 | **0.00230** |
| **椭圆形 Oval** | 1.25–1.45 | 55–62% | 13.0–16.0% | 33–38° | 42–48% | 40–43° | 3.0–5.0% | 59–66% | 56 / 58 | **0.00200** |
| **水滴/梨形 Pear** | 1.45–1.65 | 54–62% | 13.0–16.0% | 33–38° | 42–48% | 40–43° | 3.0–5.0% | 58–65% | 56 / 58 | **0.00175** |
| **马眼/榄尖形 Marquise** | 1.85–2.15 | 53–62% | 13.0–16.0% | 33–38° | 42–48% | 40–43° | 3.0–5.0% | 58–65% | 56 / 58 | **0.00160** |
| **公主方 Princess** | 1.00–1.05 | 65–74% | 10.0–14.0% | 36–42° | 52–58% | 42–46° | 3.0–5.5% | 68–75% | 57 / 76 | **0.00230** |
| **心形 Heart** | 0.95–1.05 | 54–62% | 12.0–16.0% | 33–38° | 42–48% | 40–43° | 3.0–5.0% | 58–65% | 56 / 59 | **0.00210** |
| **长梯方 Baguette** | 1.60–2.50 | 64–74% | 10.0–14.0% | 35–42° | 44–52% | 41–45° | 3.0–5.0% | 60–70% | 14 / 22 | **0.00260** |
| **锥形梯方 Tapered Baguette** | 1.60–2.40 | 64–74% | 10.0–14.0% | 35–42° | 44–52% | 41–45° | 3.0–5.0% | 60–70% | 14 / 22 | **0.00255** |
| **素面蛋面 Cabochon（高拱）** | 1.00–1.40 | — | 拱高 40–65% | — | 底平/微凸 | — | 5–10% | 45–70% | 连续曲面 | **0.00260** |

#### 精确克拉重估算通用公式（GIA 估重法）

设宝石长 $L$、宽 $W$、全深 $D$（单位均为 $\text{mm}$），宝石相对密度为 $\text{SG}$（如钻石 $3.52$、刚玉 $4.00$、海蓝宝 $2.70$、尖晶石 $3.60$）：

$$W_{\text{ct}} = L \times W \times D \times \text{SG} \times K_{\text{shape}} \times (1 + \Delta_{\text{bulge}})$$

* **注**：对锥形梯方钻，$W$ 取上下底宽平均值 $W = (W_{\text{top}} + W_{\text{bot}})/2$；对圆形，$L = W = D_{\text{dia}}$。
* **物理本质**：系数 $K_{\text{shape}} = \frac{V_{\text{gem}} / (L \cdot W \cdot D)}{200}$（因 $1\,\text{ct} = 0.2\,\text{g} = 200\,\text{mg}$，且 $1\,\text{mm}^3 = 10^{-3}\,\text{cm}^3$）。
* **鼓度与厚腰修正项 $\Delta_{\text{bulge}}$**：标准切工取 $0\%$；彩色宝石深亭/略鼓肚（Slight Bulge）取 $+5\% \sim +10\%$；厚腰棱（Thick to Very Thick Girdle）叠加 $+3\% \sim +7\%$；高底弧素面（Double Cabochon）取 $+10\% \sim +15\%$。
* **网格精确计重（CAD 真实体积法）**：对于已生成的闭合水密宝石三角网格，直接用散度定理求精确体积（$\text{mm}^3$），无需经验系数：
  $$V_{\text{mm}^3} = \frac{1}{6} \left| \sum_{f} \mathbf{v}_{f,0} \cdot (\mathbf{v}_{f,1} \times \mathbf{v}_{f,2}) \right|, \qquad W_{\text{ct}} = \frac{V_{\text{mm}^3} \times \text{SG}}{200}$$

---

## 第三章  参数化排石算法与六大工业镶口几何模型

### 3.1 闭合围镶（Halo）与一维曲线精确排石算法

在双层围镶戒（如主石 + 内圈 T 方钻 + 外圈小圆钻）或整圈排钻戒（Eternity Band）中，排石轨线必须保证**首尾严格均匀闭合、石与石之间保持安全间隙、转角处无碰撞穿插**。

#### 3.1.1 主石外廓法向偏移轨迹（Offset Rail Curve）

设主石腰棱在 $XY$ 平面上的闭合外廓参数曲线为 $\mathbf{C}_0(s)$（弧长参数化，$s \in [0, P_0]$），外法向单位向量为 $\mathbf{N}_0(s)$。第 $k$ 圈围石中心线偏移距离为：

$$r_{\text{off},1} = \Delta_{\text{gap},0} + \frac{d_1}{2}, \qquad r_{\text{off},2} = r_{\text{off},1} + \frac{d_1}{2} + \Delta_{\text{wall}} + \frac{d_2}{2}$$

偏移中心轨线为 $\mathbf{C}_k(s) = \mathbf{C}_0(s) + r_{\text{off},k} \mathbf{N}_0(s)$。当主石外廓存在尖角（如公主方、祖母绿切斜角）时，外偏移曲线在尖角处必须以半径 $r_{\text{off},k}$ 的圆弧光滑连接（Minkowski Sum 滚球包络），避免偏移曲线断裂或自交。

#### 3.1.2 闭环等径排石整数解算法（Chord-Length Exact Solver）

**关键几何误差警示**：在高曲率转角（如枕形/椭圆戒头四角）处，两颗圆钻的实际接触距离是**三维空间弦长** $\|\mathbf{C}(s_{i+1}) - \mathbf{C}(s_i)\|$，而不是弧长 $\Delta s$。若仅按弧长等分 $P_k / (d_s + g)$ 排石，转角处的两颗钻必然发生腰棱穿插碰撞。

精确排石迭代求解步骤：
1. 目标中心距 $L_{\text{target}} = d_s + g_{\text{min}}$（$d_s$ 为副石直径，$g_{\text{min}} \in [0.12, 0.20]\,\text{mm}$ 为最小安全石距）；
2. 初估整数颗数 $N = \lfloor P_k / L_{\text{target}} \rfloor$（对称款式强制取偶数 $2k$ 或 4 的倍数以保持左右/上下镜像对称）；
3. **弦长等距步进检验**：从 $s_0 = 0$ 出发，利用二分搜索在曲线上求解严格满足 $\|\mathbf{C}(s_{i+1}) - \mathbf{C}(s_i)\| = L$ 的下一弧长点 $s_{i+1}$，循环 $N$ 步，记录终点余量 $E(L) = s_N - P_k$；
4. 用二分法/割线法调整实际步长 $L \in [d_s + g_{\text{min}},\ d_s + g_{\text{max}}]$ 直至 $|E(L)| < 10^{-4}\,\text{mm}$；若无法在允许间隙区间内收敛，则将 $N \leftarrow N - 2$（或按规定比例微调副石口径 $d_s$ 步进 $0.05\,\text{mm}$）重新收敛。

#### 3.1.3 梯方钻（Baguette）径向放射排布几何约束

内圈采用放射状梯方钻围镶（Ballerina / 双层围镶内圈）时，每颗梯方钻必须选用**锥形梯方（Tapered Baguette）**以贴合内外径周长差：

$$\theta_i = \frac{2\pi}{N_B} \quad (\text{圆形近似}), \qquad W_{\text{inner}} = 2 R_{\text{in}} \tan\left(\frac{\theta_i}{2}\right) - g_B, \qquad W_{\text{outer}} = 2 R_{\text{out}} \tan\left(\frac{\theta_i}{2}\right) - g_B$$

其中 $R_{\text{in}}, R_{\text{out}}$ 为该处曲率中心至梯方钻内/外边缘的距离，$g_B \in [0.08, 0.15]\,\text{mm}$ 为相邻梯方钻金属隔离墙或无缝贴合微隙；长宽比应控制在 $L_B / W_{\text{mid}} \in [1.5, 2.5]$。

---

### 3.2 二维自由曲面密镶（Micro-Pavé / Honeycomb Pavé）

在半球面、穹顶戒面或扭臂曲面上布石时，采用**测地六方密堆积 + 弹簧质点松弛算法**：

* **质点排斥势能**：将每颗小钻视作半径 $r_i = (d_i + g_{\text{min}})/2$ 的曲面切圆盘。对相邻石对 $(i, j)$，若欧氏距离 $d_{ij} < r_i + r_j$，施加沿曲面切平面投影的排斥位移：
  $$\Delta \mathbf{p}_i = \frac{1}{2}(r_i + r_j - d_{ij}) \cdot \text{Proj}_{T_{\mathbf{p}_i} \mathcal{S}}\left(\frac{\mathbf{p}_i - \mathbf{p}_j}{d_{ij}}\right)$$
  每步迭代后将 $\mathbf{p}_i$ 最近点投影回目标 NURBS 曲面 $\mathcal{S}$，直至最大重叠量 $< 0.005\,\text{mm}$。
* **曲率极限红线**：曲面局部最小曲率半径必须满足 $R_{\min} \ge 3.5\, d_s$；若曲率过陡，副石边缘会翘出曲面且相邻钻亭部在金属内部相撞，必须缩小副石直径 $d_s$。
* **表面朝向与埋深**：每颗副石的台面法向严格对齐曲面外法向 $\mathbf{n}_{\mathcal{S}}(\mathbf{p}_i)$，腰棱下沿精确沉入金属表面下 $0.10\text{–}0.15\,\text{mm}$（留给起钉与铲边吃口）。

---

### 3.3 六大工业镶口几何拓扑参数模型

| 镶口类型 | 核心几何结构组成 | 吃口（Seat Cut）与配合几何定义 | 关键结构防呆约束 |
| :--- | :--- | :--- | :--- |
| **爪镶（Prong / Claw）** | 4/6/8 根圆柱或水滴截面爪 + 底部托圈（Gallery Rail） | 槽口开在腰棱处，吃口深度为爪径的 **$25\% \sim 35\%$**（不超过 $40\%$）；槽底角匹配亭角 $\alpha_p$，槽顶角匹配冠角 $\alpha_c$ | 爪尖压过腰棱上方高度 $0.35\text{–}0.60\,\text{mm}$（铸造态预留高度 $0.8\text{–}1.5\,\text{mm}$ 供镶石师弯折修圆）；尖角宝石（梨形/马眼/公主方）尖端强制使用 **V 形虎口爪** |
| **共爪（Shared Prong）** | 相邻两颗副石共用 1 颗（或 1 对）圆形/椭圆金属爪 | 单爪两侧对称各开 $20\%\text{–}25\%$ 吃口，中心保留实心金属骨架 $\ge 50\%$ | 爪径必须比单爪大 $15\%\text{–}20\%$；两石腰棱间距严格控制 $0.15\text{–}0.25\,\text{mm}$ 防止双侧开槽打穿断爪 |
| **包镶（Bezel Setting）** | 连续闭合金属围壁 + 内部台阶托（Bearing Shelf） | 内壁直径 $= D_{\text{stone}} + 0.05\text{–}0.10\,\text{mm}$；台阶宽度 $0.25\text{–}0.40\,\text{mm}$ 承托腰棱下方亭部 | 包边壁厚 $0.45\text{–}0.80\,\text{mm}$（顶部向内渐薄至 $0.30\text{–}0.45\,\text{mm}$ 便于推压翻边）；包边高出腰棱 $0.40\text{–}0.65\,\text{mm}$ |
| **微镶 / 钉镶（Micro-Pavé / French Cut）** | 4 颗微小圆钉（Bead）+ 左右保护边墙（Wall）+ 蜂巢底孔 | 钻腰沉于边墙之下 $0.10\text{–}0.15\,\text{mm}$；V 形法式切口（French Cut）切去外侧多余金属暴露腰部进光 | 钉柱直径 $0.35\text{–}0.55\,\text{mm}$；保护边墙厚度 $\ge 0.35\text{–}0.50\,\text{mm}$；底孔直径约为钻径的 **$60\%\text{–}70\%$** |
| **轨道镶（Channel Setting）** | 平行双轨侧壁 + 槽内底托台阶 | 左右槽壁内侧各切深 $0.25\text{–}0.35\,\text{mm}$ 的 V 形腰棱凹槽，轨顶金属厚度 $\ge 0.50\,\text{mm}$ 压住冠部外沿 | 严禁主石直接夹持无底托；槽壁外侧厚度 $\ge 0.65\text{–}0.85\,\text{mm}$ 以承受手寸变形应力；石与石之间紧贴或保留 $0.05\,\text{mm}$ 防脆裂缓冲 |
| **无边隐秘镶（Invisible Setting）** | 宝石亭部下方预设水平滑槽 + 底部 T 型 / 十字金属滑轨 | 宝石腰下 $0.40\text{–}0.60\,\text{mm}$ 处切出宽 $0.35\,\text{mm}$、深 $0.35\,\text{mm}$ 水平沟槽，滑入宽度公差 $\pm 0.02\,\text{mm}$ 的金属导轨 | 要求宝石外廓公差 $\le \pm 0.02\,\text{mm}$；周边必须由外框硬锁定防止滑脱 |

---

## 第四章  戒托空间防穿模约束与水密二流形拓扑校验规范

### 4.1 戒托垂直高度链约束方程（杜绝“石-金穿模”）

定义世界右手坐标系：戒圈内圆圆心位于原点 $(0, 0, 0)$，戒圈环面位于 $XY$ 平面，手指轴线沿 $Z$ 轴，垂直指向戒头台面方向为 $+Y$ 轴，所有单位严格为 **毫米（mm）**。

#### 4.1.1 强制垂直高度链（Height Stack-Up Equations）

设戒圈内半径 $R_{\text{inner}} = D_{\text{inner}} / 2$，主石亭部深度 $H_p$，腰厚 $H_g$，冠部高度 $H_c$：

1. **方案 A：完整内圈薄桥位结构（Closed Bridge / Cathedral）**
   * 桥位顶面高度：$Y_{\text{bridgeTop}} = R_{\text{inner}} + T_{\text{bridge}}$（高定薄桥位 $T_{\text{bridge}} \in [1.0, 1.3]\,\text{mm}$）
   * **主石底尖强制抬高公式**：
     $$Y_{\text{culet}} = Y_{\text{bridgeTop}} + C_{\text{safe}}, \qquad C_{\text{safe}} \in [0.30, 0.50]\,\text{mm}$$
   * 腰棱下沿与台面坐标顺推：
     $$Y_{\text{girdleBot}} = Y_{\text{culet}} + H_p, \qquad Y_{\text{girdleTop}} = Y_{\text{girdleBot}} + H_g, \qquad Y_{\text{table}} = Y_{\text{girdleTop}} + H_c$$
2. **方案 B：高定透光开口结构（Open Under-Gallery，群镶/大克拉彩宝首选）**
   * 戒臂仅延伸至花托外围轮廓（或对 $360^\circ$ 戒圈用花托内腔包络体执行 `Boolean Difference` 布尔切除，彻底打通主石正下方）；
   * **底尖防戳手红线约束**：即使下方无金属桥位，主石底尖仍必须严格高于手指皮肤包络圆，满足：
     $$Y_{\text{culet}} \ge R_{\text{inner}} + 0.50\,\text{mm}$$
3. **副石围镶同步挂接约束**：
   * 内圈 T 方钻与外圈圆钻的台面高度 $Y_{\text{haloTable}}$ 相对于主石腰棱设定落差 $\Delta h_{\text{step}} \in [0.20, 0.80]\,\text{mm}$（高定群镶呈阶梯式微下沉突出主石），其亭部底尖必须高于花托底托底面 $\ge 0.25\,\text{mm}$ 且绝不可刺入戒圈内圆（$Y_{\text{haloCulet}} \ge \sqrt{R_{\text{inner}}^2 - x^2} + 0.40\,\text{mm}$）。
4. **人体工学总高上限校验**：
   * 日常佩戴戒头净突高度 $H_{\text{head}} = Y_{\text{table}} - R_{\text{inner}}$ 宜控制在 **$4.5\text{–}7.5\,\text{mm}$**；大克拉（$>3\,\text{ct}$）高定彩宝戒宜控制在 **$7.0\text{–}10.5\,\text{mm}$**，超过 $11\,\text{mm}$ 易发生佩戴侧翻（Top-Heavy Spinning）。

---

### 4.2 石-金干涉碰撞检测数学判据（Gem-Metal Clearance Verification）

标准水密校验仅验证金属网格自身是否闭合，**无法发现戒圈或花托穿入宝石**。工程引擎必须实施独立的石-金空间干涉检测：

* **凸多面体精确带符号距离函数（Convex Polyhedron SDF）**：
  对于由 $M$ 个半空间 $\{(\mathbf{n}_k, d_k)\}$ 定义的任意一颗宝石，将待检金属顶点（或细密采样点）变换至宝石局部坐标 $\mathbf{p}$，定义内部侵入深度：
  $$\Phi_{\text{gem}}(\mathbf{p}) = \max_{k=1,\dots,M} \left( \mathbf{n}_k \cdot \mathbf{p} - d_k \right)$$
  * 若 $\Phi_{\text{gem}}(\mathbf{p}) < 0$，则金属点 $\mathbf{p}$ 严格位于宝石实体内部，侵入深度为 $|\Phi_{\text{gem}}(\mathbf{p})|$。
* **合法吃口区 vs 非法穿模区掩码判别**：
  * **绝对禁区（Zero Tolerance）**：主石台面区（$y > Y_{\text{girdleTop}} + 0.30\,\text{mm}$）、亭部核心区（$y < Y_{\text{girdleBot}} - 0.35\,\text{mm}$）、戒圈实体网格（Shank Mesh）。上述区域内任意金属点若出现 $\Phi_{\text{gem}}(\mathbf{p}) < -0.02\,\text{mm}$，判定为**严重穿模（FATAL INTERFERENCE）**，阻断校验通过与导出。
  * **允许吃口区（Allowed Bearing Zone）**：仅在镶爪（Prong）或包边内槽（Bezel/Channel Seat）对应的局部腰棱带 $y \in [Y_{\text{girdleBot}} - 0.35\,\text{mm},\ Y_{\text{girdleTop}} + 0.30\,\text{mm}]$ 内，允许模型在布尔开槽前存在 $0.15\text{–}0.35\,\text{mm}$ 吃口预埋（在倒模版输出时应执行布尔差集开槽或按工艺要求保留预留位）。

---

### 4.3 水密二流形拓扑校验标准（Watertight 2-Manifold, Botsch et al. 2010）

面向 3D 喷蜡/光固化打印与失蜡铸造的 STL/OBJ 网格，必须 100% 通过以下六项计算几何拓扑断言：

1. **严格边流形（Edge-Manifold & Watertight）**：网格中不存在仅关联 1 个面的**开放边界边（Boundary Edges = 0）**，不存在关联 $\ge 3$ 个面的**非流形边（Non-Manifold Edges = 0）**；每条无向边严格对应两条方向相反的半边（Half-Edges）。
2. **顶点流形（Vertex-Manifold）**：每个顶点的邻接面扇区（1-Ring Neighborhood）构成单一闭合圆盘，无“沙漏状”共点双锥奇异点（Pinch Vertices = 0）。
3. **法线一致外向与正有向体积**：所有连通壳体的有向体积 $V = \frac{1}{6}\sum_f \mathbf{v}_{f,0} \cdot (\mathbf{v}_{f,1} \times \mathbf{v}_{f,2}) > 0$，无局部法线翻转面片。
4. **欧拉-庞加莱示性数自洽**：每个连通分量的顶点数 $V$、边数 $E$、面数 $F$ 满足 $V - E + F = 2(1 - g)$，其中亏格 $g \in \mathbb{Z}_{\ge 0}$（例如简单闭合素圈 $g=1$，带 $k$ 个底孔镂空的戒托 $g = 1 + k$）。
5. **零三角面自交与零退化面**：任意非相邻三角面片之间无空间交叉（Self-Intersections = 0）；无零面积三角形（$A_f > 10^{-6}\,\text{mm}^2$）与重复共位顶点。
6. **最小壁厚球体嵌入检测（Wall Thickness Check）**：沿每个面片内法线 $-\mathbf{n}_f$ 发射检测射线（或计算中轴变换 Medial Axis Ball 直径），全网格最小局部壁厚不得低于第六章对应合金的铸造红线。

---

## 第五章  国际手寸与首饰人体工学工程尺寸规范

### 5.1 全量国际戒圈手寸换算标准总表（HK 港码 #5–#28）

香港/中国内地标准（HK 码）以精确毫米内径定义，每增减 1 号内径步进约 **$0.32\text{–}0.35\,\text{mm}$**（周长步进约 **$1.0\,\text{mm}$**），与 ISO 8653 欧洲码（直接取整数内周长 mm）高度对应。

| HK 港码 / CN 码 | 内径 $D_{\text{inner}}$ (mm) | 内半径 $R_{\text{inner}}$ (mm) | 精确内周长 $\pi D$ (mm) | US 美码（近似） | UK 英码（近似） | EU / ISO 8653 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **5#** | 14.1 | 7.05 | 44.30 | 3.0 | F | 44 |
| **6#** | 14.5 | 7.25 | 45.55 | 3.5 | G | 45.5 |
| **7#** | 14.8 | 7.40 | 46.50 | 4.0 | H | 46.5 |
| **8#** | 15.1 | 7.55 | 47.44 | 4.25 | H½ | 47.5 |
| **9#** | 15.4 | 7.70 | 48.38 | 4.5 | I | 48.5 |
| **10#** | 15.8 | 7.90 | 49.64 | 5.0 | J½ | 49.5 |
| **11#** | 16.1 | 8.05 | 50.58 | 5.5 | K½ | 50.5 |
| **12#** | 16.5 | 8.25 | 51.84 | 6.0 | L½ | 52 |
| **13#** | 16.8 | 8.40 | 52.78 | 6.35 | M½ | 53 |
| **14#** | 17.1 | 8.55 | 53.72 | 6.75 | N | 54 |
| **15#** | 17.5 | 8.75 | 54.98 | 7.25 | O | 55 |
| **16#** | 17.8 | 8.90 | 55.92 | 7.5 | P | 56 |
| **17#** | 18.1 | 9.05 | 56.86 | 8.0 | P½ | 57 |
| **18#** | 18.5 | 9.25 | 58.12 | 8.5 | Q½ | 58 |
| **19#** | 18.8 | 9.40 | 59.06 | 8.75 | R | 59 |
| **20#** | 19.1 | 9.55 | 60.00 | 9.25 | S | 60 |
| **21#** | 19.4 | 9.70 | 60.95 | 9.5 | S½ | 61 |
| **22#** | 19.8 | 9.90 | 62.20 | 10.0 | T½ | 62 |
| **23#** | 20.1 | 10.05 | 63.15 | 10.25 | U | 63 |
| **24#** | 20.4 | 10.20 | 64.09 | 10.75 | V | 64 |
| **25#** | 20.8 | 10.40 | 65.35 | 11.25 | W | 65.5 |
| **26#** | 21.1 | 10.55 | 66.29 | 11.5 | X | 66.5 |
| **27#** | 21.4 | 10.70 | 67.23 | 12.0 | Y | 67.5 |
| **28#** | 21.8 | 10.90 | 68.49 | 12.5 | Z | 68.5 |

#### 宽戒臂人体工学手寸补偿规范

当戒臂宽度 $W$ 增大时，手指指节软组织受压缩面积增加，佩戴体感偏紧，CAD 内径需按标准手寸执行补偿放量：

| 戒臂设计宽度 $W$ | 佩戴体感修正 | CAD 内径补偿放量 | 对应港码修正建议 |
| :---: | :--- | :---: | :---: |
| **$W \le 3.0\,\text{mm}$（细款/标准）** | 标准无挤压 | $+0.00\,\text{mm}$ | 按实测号制作 |
| **$3.0 < W \le 5.0\,\text{mm}$（中宽款）** | 轻度紧绷 | $+0.10 \sim +0.15\,\text{mm}$ | 加大 **0.25–0.5 号**（建议做舒适内弧） |
| **$5.0 < W \le 8.0\,\text{mm}$（宽版戒）** | 明显紧绷 | $+0.20 \sim +0.30\,\text{mm}$ | 加大 **0.5–1.0 号**（强制 Comfort Fit 内弧） |
| **$W > 8.0\,\text{mm}$（超宽/雪茄戒）** | 强烈挤压 | $+0.35 \sim +0.50\,\text{mm}$ | 加大 **1.0–1.5 号**（内壁强制做大弧度减压掏空） |

---

### 5.2 项链、锁骨链、耳饰与手链人体工学尺寸规范

| 首饰品类 | 关键结构参数 | 工业标准数值范围 | 人体工学与力学防翻转准则 |
| :--- | :--- | :---: | :--- |
| **锁骨链 / 微笑链** | 标准总链长 | $38\text{–}42\,\text{cm}$（最常用 $40\,\text{cm}$ + $2\text{–}3\,\text{cm}$ 延长链） | 微笑主排石弧线自然曲率半径 **$R \in [65, 95]\,\text{mm}$**；左右链环焊点必须位于坠饰总质心**上方 $1.5\text{–}3.0\,\text{mm}$** 且靠近背面，杜绝佩戴时向前翻面 |
| **标准项链 / 毛衣链** | 总链长 | 标准 $45\,\text{cm}$；中长 $50\text{–}55\,\text{cm}$；长链 $60\text{–}75\,\text{cm}$ | 链身粗细与主吊坠总重匹配：吊坠重 $>5\,\text{g}$ 时配链线径须 $\ge 0.85\,\text{mm}$ |
| **穿耳耳钉（Stud）** | 耳针直径 / 有效长度 | 直径 **$0.75\text{–}0.85\,\text{mm}$**（18K/PT）；有效长 **$9.5\text{–}11.0\,\text{mm}$** | 耳针前端需做半球圆头倒角；卡槽凹槽距针尾 $2.5\text{–}3.5\,\text{mm}$；大颗主石耳钉（$>1.5\,\text{ct}$）针位应设于主石中心**偏上 $1/3$ 处**防止前倾低头 |
| **耳坠 / 吊坠挂环** | 穿链内孔净高 / 净宽 | 内孔净高 $\ge 3.5\,\text{mm}$，净宽 $\ge 2.2\,\text{mm}$ | 必须允许常见龙虾扣/弹簧扣尾端（宽约 $2.0\text{–}2.5\,\text{mm}$）或活扣无阻穿过；多节吊坠关节处留 **$0.25\text{–}0.35\,\text{mm}$** 摆动间隙 |
| **刚性手镯（Bangle）** | 女款标准内径（圆/椭圆） | 圆镯 $\varnothing 54\text{–}58\,\text{mm}$；椭圆镯 $56\times 46\,\text{mm}$ 至 $60\times 50\,\text{mm}$ | 椭圆短长轴比约 $0.80\text{–}0.85$ 更贴合腕骨防打转；铰链销钉直径 $\ge 0.90\,\text{mm}$ |

---

## 第六章  珠宝工业 CAD 最小壁厚、爪径与镶嵌公差技术规范

本章数值为 **18K 黄金/白金/玫瑰金与 PT950 铂金**的**最终抛光成品实测红线**（若用于 CAD 铸造前建模，须在此基础上叠加第 6.4 节抛光余量与第 7.2 节收缩补偿）。**925 银件所有壁厚与爪径下限须在 18K 基础上上浮 $+20\%$。**

### 6.1 戒臂、底托与主体结构最小壁厚红线表

| 结构部位 | 极致轻奢细款（慎用/易变形） | **日常标准商业款（推荐基准）** | 高定厚重款 / 男戒 | 工程失效风险说明 |
| :--- | :---: | :---: | :---: | :--- |
| **戒臂底厚（6点钟径向厚）** | $1.30\text{–}1.45\,\text{mm}$ | **$1.60\text{–}1.85\,\text{mm}$** | $2.00\text{–}2.50\,\text{mm}$ | $<1.20\,\text{mm}$ 极易佩戴压扁成椭圆、导致肩部微钻崩石 |
| **戒臂最小宽度（底宽）** | $1.50\text{–}1.70\,\text{mm}$ | **$1.80\text{–}2.20\,\text{mm}$** | $3.00\text{–}6.00\,\text{mm}$ | $<1.40\,\text{mm}$ 切手指且易断裂（尤其 18K 玫瑰金） |
| **戒臂排钻位厚度** | $1.60\,\text{mm}$（配 $\varnothing 1.0\,\text{mm}$ 钻） | **$1.80\text{–}2.20\,\text{mm}$** | $2.20\text{–}2.80\,\text{mm}$ | 必须满足 $T_{\text{shank}} \ge H_{\text{pav,melee}} + 0.65\,\text{mm}$ 防止钻尖刺破戒圈内壁 |
| **空心穹顶/掏底壁厚** | $0.80\,\text{mm}$（铸造绝对下限） | **$0.95\text{–}1.15\,\text{mm}$** | $1.20\text{–}1.50\,\text{mm}$ | $<0.70\,\text{mm}$ 在 18K/PT950 铸造中极易出现浇不足（Incomplete Fill） |
| **花托底圈 / 加强筋厚度** | $0.80\,\text{mm}$ | **$0.90\text{–}1.20\,\text{mm}$** | $1.20\text{–}1.60\,\text{mm}$ | 承受爪部受力传力与防止主石晃动松脱 |
| **镂空花丝（Filigree）线径** | $0.75\,\text{mm}$（小面积短跨度） | **$0.85\text{–}1.05\,\text{mm}$** | $1.10\text{–}1.30\,\text{mm}$ | PT950 流动性较 18K 差，细长花丝下限须 $\ge 0.90\,\text{mm}$ |
| **表面浅浮雕/刻字深度** | $0.25\text{–}0.30\,\text{mm}$ | **$0.35\text{–}0.45\,\text{mm}$** | $0.50\text{–}0.70\,\text{mm}$ | $<0.20\,\text{mm}$ 在石膏包埋与滚抛后会完全磨平模糊 |

---

### 6.2 分口径镶爪直径、微镶钉位与镶嵌间隙精密公差表

| 宝石规格分段 | 单爪成品直径（顶→根） | 铸态 CAD 预留爪径 | 吃口深度（占爪径） | 相邻石腰安全距 | 保护边墙厚（微镶/轨镶） | 底孔直径（占石径） |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **超微钻 $\varnothing 0.8\text{–}1.1\,\text{mm}$** | 钉径 $0.35\text{–}0.42\,\text{mm}$ | $0.45\text{–}0.52\,\text{mm}$ | 25% | $0.12\text{–}0.15\,\text{mm}$ | $0.35\text{–}0.45\,\text{mm}$ | 55%–65% |
| **微镶小钻 $\varnothing 1.2\text{–}1.7\,\text{mm}$** | 钉/爪 $0.45\text{–}0.60\,\text{mm}$ | $0.55\text{–}0.70\,\text{mm}$ | 25%–30% | $0.15\text{–}0.18\,\text{mm}$ | $0.45\text{–}0.55\,\text{mm}$ | 60%–70% |
| **常规副石 $\varnothing 1.8\text{–}3.0\,\text{mm}$** | $0.65\text{–}0.85\,\text{mm}$ | $0.75\text{–}0.95\,\text{mm}$ | 28%–33% | $0.18\text{–}0.25\,\text{mm}$ | $0.55\text{–}0.70\,\text{mm}$ | 65%–72% |
| **小主石 $0.5\text{–}1.0\,\text{ct}$ ($\varnothing 5\text{–}6.5\,\text{mm}$)** | $0.85\text{–}1.05\,\text{mm}$ | $1.00\text{–}1.20\,\text{mm}$ | 30%–35% | $0.25\text{–}0.35\,\text{mm}$ | 包边 $0.55\text{–}0.70\,\text{mm}$ | 70%–78% |
| **中主石 $1.5\text{–}3.0\,\text{ct}$ ($7\text{–}9\,\text{mm}$)** | $1.05\text{–}1.25\,\text{mm}$ | $1.20\text{–}1.45\,\text{mm}$ | 30%–35% | $0.30\text{–}0.45\,\text{mm}$ | 包边 $0.65\text{–}0.85\,\text{mm}$ | 72%–80% |
| **大克拉彩宝 $4.0\text{–}10\,\text{ct}+$ ($10\text{–}15\,\text{mm}$)** | $1.25\text{–}1.60\,\text{mm}$（建议双爪） | $1.45\text{–}1.80\,\text{mm}$ | 30%–35% | $0.40\text{–}0.60\,\text{mm}$ | 包边 $0.80\text{–}1.10\,\text{mm}$ | 75%–85% |

> **脆性彩宝特殊公差警示（祖母绿、海蓝宝、坦桑石、托帕石、欧泊、锆石）**：
> 上述宝石具备解理或较低韧性，镶嵌时严禁强压直冲尖角。凡祖母绿切、公主方、水滴形脆性彩宝，四角强制使用 **V 形爪或双圆爪避开极端尖角**，且爪槽吃口必须严格吻合腰棱厚度，禁止依靠过盈硬挤固定。

---

### 6.3 活动关节、铰链与组装配合公差规范

| 配合类型 | 适用工艺 | 最小间隙（Clearance） | 典型应用场景与说明 |
| :--- | :--- | :---: | :--- |
| **原位一体铸造活节（Print-in-Place）** | 直接 3D 打印蜡/树脂一体化铸造 | **$0.35\text{–}0.50\,\text{mm}$** | 链节、可动吊坠；间隙 $<0.30\,\text{mm}$ 时石膏包埋粉脆断导致两件金属铸死粘连 |
| **分件铸造后机械组装（铰链/轴销）** | 分体打印铸造 + 穿金丝铆接 | **$0.10\text{–}0.15\,\text{mm}$**（单边） | 手镯铰链、耳扣转轴；销钉孔直径 $= D_{\text{pin}} + 0.15\,\text{mm}$（留抛光与活动顺滑量） |
| **激光焊接定位卯榫（Indexing Pin）** | 分色金属组装（如 18K 黄金戒臂 + PT950 白金花托） | **$0.05\text{–}0.10\,\text{mm}$** | 定位销直径 $\ge 0.80\,\text{mm}$、长 $\ge 0.80\,\text{mm}$，确保分色组装精确同轴不歪斜 |
| **珍珠粘接螺杆（Peg / Post）** | 半孔珍珠胶粘 | 针径 **$0.70\text{–}0.85\,\text{mm}$** | 针长约珍珠直径 $55\%\text{–}65\%$，表面加螺纹/锯齿增摩；托碗直径约为珍珠直径的 $35\%\text{–}45\%$ |

---

### 6.4 执模、打磨与抛光金属损耗预留余量规范

铸件出模后需经历剪水口、锉修、砂纸打磨、磁力抛光与布轮镜面精抛，外表面金属会产生不可逆损耗（**总体金重约损耗 $4\%\text{–}8\%$**），CAD 建模必须提前计入余量：

| 表面特征 | 常规手工执模 + 抛光单边损耗 | CAD 建模尺寸预留补偿规则 |
| :--- | :---: | :--- |
| **平面 / 戒臂外弧壁厚** | $0.10\text{–}0.18\,\text{mm}$（每侧） | 戒臂底厚与外径按成品目标值增加 **$+0.15\text{–}0.20\,\text{mm}$** |
| **戒圈内壁（抛光后内径变大）** | 内壁磨去 $0.08\text{–}0.15\,\text{mm}$ | 内径会因此扩大 $+0.16\text{–}0.30\,\text{mm}$（约大半号），正好抵消部分铸造收缩 |
| **镶爪直径与高度** | 直径磨细 $0.10\text{–}0.15\,\text{mm}$ | 爪径预加 $+0.15\,\text{mm}$，爪高预留 $+0.80\text{–}1.50\,\text{mm}$ 供镶石师剪齐修圆 |
| **微镶小钻镶口孔径** | 孔径略微扩大 | CAD 预留钻孔直径比实际副石直径小 **$0.05\text{–}0.10\,\text{mm}$**，由镶石师用对应口径桃针（Setting Bur）精扩至严丝合缝 |

---

## 第七章  贵金属冶金常数、铸造收缩率与计重换算规范

### 7.1 常用贵金属合金物理与铸造参数总表

| 合金 / 介质名称 | 理论密度 $\rho$ ($\text{g/cm}^3$) | 固/液相线 (°C) | 蜡→金换算比 ($\rho/0.96$) | 树脂→金换算比 ($\rho/1.12$) | 金属凝固线收缩 | 冶金与 CAD 工艺特性 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **PT950 铂金（95%Pt + 5%Ru 钌配方）** | 20.70 | 1770–1790 | 21.56× | 18.48× | 1.8–2.2% | 高硬度、适合高定微镶与细爪；浇铸温度极高需磷酸盐包埋料 |
| **PT950 铂金（95%Pt + 5%Co 钴配方）** | 20.10 | 1750–1770 | 20.94× | 17.95× | 1.6–2.0% | 铸造流动性极佳、气孔率低，带轻微铁磁性，高定翻砂首选 |
| **PT900 铂金（90%Pt + 10%Ir 铱）** | 21.55 | 1780–1810 | 22.45× | 19.24× | 1.8–2.2% | 传统欧洲高定配方，密度极高、延展性好但偏软 |
| **Au999 足金（24K）** | 19.32 | 1064 | 20.12× | 17.25× | 1.5–1.8% | 莫氏硬度极低（HV~25），严禁用于细爪镶嵌高价值宝石 |
| **18K 黄金（Au750-Y，Ag/Cu 平衡）** | 15.58 | 905–940 | 16.23× | 13.91× | 1.2–1.5% | 综合强度与延展性最佳，高定彩宝标准材质 |
| **18K 玫瑰金（Au750-R，高 Cu）** | 15.15 | 895–925 | 15.78× | 13.53× | 1.2–1.5% | 时效硬化后硬度高、易脆裂，薄壁与细爪需防应力开裂 |
| **18K 白金（Au750-W，Pd 钯白金）** | 15.95 | 1060–1130 | 16.61× | 14.24× | 1.3–1.6% | 低致敏、延展性优异、色泽偏暖灰，需电镀铑（Rhodium）提亮 |
| **18K 白金（Au750-W，Ni 镍白金）** | 14.80 | 930–980 | 15.42× | 13.21× | 1.2–1.5% | 硬度高、弹性好、适合微镶，受欧盟 REACH 镍释放法规限制 |
| **14K 黄金（Au585-Y）** | 13.05 | 840–895 | 13.59× | 11.65× | 1.2–1.5% | 欧美日常商业珠宝主力，性价比高、耐磨性强 |
| **14K 玫瑰金（Au585-R）** | 12.95 | 850–900 | 13.49× | 11.56× | 1.2–1.5% | 铜含量高，铸造需防氧化皮，抛光亮度高 |
| **14K 白金（Au585-W，Ni/Pd）** | 12.80 | 900–960 | 13.33× | 11.43× | 1.2–1.5% | 刚性高，爪镶吃口不易变形 |
| **925 银（Ag925 + 7.5%Cu）** | 10.36 | 805–893 | 10.79× | 9.25× | 1.5–2.0% | 热导率极高、易氧化变黑、偏软，最小壁厚需较 18K 放宽 20% |
| **标准注塑铸造蜡（参考基质）** | 0.96 | 68–75 | 1.00× | — | 0.5–1.0% | 用于计算金属重量的标准体积基准介质 |
| **3D 打印可铸造光敏树脂（参考基质）** | 1.12 | 升华/烧失 | 1.00× | — | 0.3–0.8% | 灰分需 <0.02%，需使用高强度树脂专用石膏粉防止爆模 |

#### 精确成品金重估算公式（CAD 体积直算）

由水密金属网格求得净体积 $V_{\text{CAD}}$（单位 $\text{mm}^3$）：

$$M_{\text{net,g}} = \frac{V_{\text{CAD}} \times \rho_{\text{metal}}}{1000} \times (1 - \eta_{\text{polish}}), \qquad M_{\text{gross,g}} = M_{\text{net,g}} \times (1 + \eta_{\text{sprue}})$$

* 执模抛光损耗率 $\eta_{\text{polish}} \approx 4\%\text{–}7\%$；
* 浇铸含水口毛重系数 $\eta_{\text{sprue}} \approx 25\%\text{–}40\%$（用于投料算金，水口可回收）。

---

### 7.2 失蜡铸造与胶模收缩率规范（Santa Fe Symposium 实测数据）

珠宝从数字 CAD 文件变为金属成品，经历 **3D 打印 → （可选）压胶模 → 注蜡 → 包埋失蜡 → 金属液凝固冷却** 等多阶段热收缩。依据 **Santa Fe Symposium（*Technical Model Making Part I*, 2007）** 实测工程数据：

| 生产工艺路径 | 胶模/打印线收缩率 | 金属凝固线收缩率 | 累计总线性收缩率 | 适用场景 |
| :--- | :---: | :---: | :---: | :--- |
| **直接 3D 喷蜡打印铸造（Direct Wax）** | $0.0\%\text{–}0.3\%$ | $1.2\%\text{–}1.8\%$ | **$1.5\%\text{–}2.0\%$** | 私人高定孤品、高精度微镶、极薄花托 |
| **直接 3D 光敏树脂铸造（Direct SLA/DLP）** | $0.3\%\text{–}0.8\%$ | $1.2\%\text{–}1.8\%$ | **$1.8\%\text{–}2.5\%$** | 复杂镂空、快速打样与中高端定制 |
| **RTV 室温硫化硅胶模（液体硅胶）** | **$0.0\%\text{–}0.25\%$** | $1.2\%\text{–}1.8\%$ | **$1.5\%\text{–}2.2\%$** | 可直接用树脂/蜡母模翻模，尺寸保真度最高 |
| **LTV 低温硫化硅胶模（约 70–90°C）** | **$0.65\%\text{–}1.40\%$** | $1.2\%\text{–}1.8\%$ | **$2.2\%\text{–}3.2\%$** | 批量中高端款式生产 |
| **HTV 高温硫化硅胶/天然橡胶（约 150–170°C）** | **$3.50\%\text{–}3.66\%$** | $1.2\%\text{–}1.8\%$ | **$4.5\%\text{–}5.5\%$** | 仅限金属银母模压制，用于大批量商业走量款 |

#### 工程严禁陷阱：盲目 3D 整体放大导致的“体积立方暴涨定律”

若直接对整个 CAD 模型执行三维各向同性放大系数 $(1+s)$，线性尺寸变化 $s$ 会引起体积与金属成本按**三次方**放大：

$$\frac{V'}{V} = \frac{M'}{M} = (1 + s)^3 = 1 + 3s + 3s^2 + s^3$$

| 统一线性放大率 $s$ | 放大系数 $(1+s)$ | 体积 / 金重倍率 $(1+s)^3$ | 净金重暴涨幅度 | 原 7.00g (14K) 铸件实重 | 内径 17.50mm 放大后内径 |
| :---: | :---: | :---: | :---: | :---: | :---: |
| +1.0% | 1.010 | 1.0303× | **+3.03%** | 7.21 g | 17.68 mm |
| +2.0% | 1.020 | 1.0612× | **+6.12%** | 7.43 g | 17.85 mm |
| +3.0% | 1.030 | 1.0927× | **+9.27%** | 7.65 g | 18.03 mm |
| +3.5% | 1.035 | 1.1087× | **+10.87%** | 7.76 g | 18.11 mm |
| +4.0% | 1.040 | 1.1249× | **+12.49%** | 7.87 g | 18.20 mm |
| +5.0% | 1.050 | 1.1576× | **+15.76%** | 8.10 g | 18.38 mm |

* **Santa Fe Symposium 工程结论**：盲目将 CAD 模型统一放大 $5\%$ 补偿 HTV 收缩，会导致单件 14K 金戒重量从 $7.00\,\text{g}$ 暴涨至 $8.11\,\text{g}$（**贵金属原料成本平白暴增 $15.8\%$**），同时导致主石镶口与围石排布全面失配。
* **正确参数化补偿规范（定向解耦补偿）**：
  1. **戒圈内径**：按目标工艺收缩率 $s_{\text{total}}$ 单独放大内径参数 $D_{\text{CAD}} = D_{\text{final}} / (1 - s_{\text{total}})$（同时扣除内壁抛光扩大约 $0.15\,\text{mm}$）；
  2. **壁厚与爪径**：仅按抛光损耗定值加厚（$+0.15\text{–}0.20\,\text{mm}$），**不随整体比例无脑放大**；
  3. **主石与副石镶口**：按实际裸石卡尺实测毫米尺寸单独补偿 $s_{\text{total}}$，且微镶钻位仅保留底孔由镶石师精扩。

---

## 第八章  3D 打印切片精度、倒模交付与工程图/石单数据规范

### 8.1 3D 打印（SLA / DLP / 喷蜡）网格导出与切片精度规范

| 导出与打印参数 | 工业级标准要求 | 说明与失效阈值 |
| :--- | :---: | :--- |
| **坐标单位与朝向** | 严格 **毫米（mm）**，Z 轴或 Y 轴向上统一声明 | 严禁英寸/厘米混用或带有非单位缩放矩阵（Scale ≠ 1） |
| **STL 弦高公差（Chordal Tolerance）** | **$\le 0.005\,\text{mm}$**（最高不超 $0.01\,\text{mm}$） | 弦高过大会在抛光戒臂表面留下多边形折面棱线（Faceting） |
| **最大面片夹角公差（Angle Tolerance）** | **$\le 5^\circ$**（光面戒臂推荐 $2^\circ\text{–}3^\circ$） | 确保内弧与爪尖圆顶曲率顺滑 |
| **单件三角面片合理规模** | $50,000 \sim 300,000$ Triangles | 过低显棱角，超过 $1,000,000$ 面易拖垮切片机并无额外物理精度收益 |
| **3D 打印最小凸起细节 / 最小缝隙** | 凸起线宽 $\ge 0.30\,\text{mm}$；凹槽/缝隙 $\ge 0.25\,\text{mm}$ | 低于 DLP 像素尺寸（$25\text{–}35\,\mu\text{m}$）的 8–10 倍时易在后固化中糊死 |
| **水口（Sprue）设计参考** | 主水口直径 $\ge$ 铸件最厚截面处厚度（通常 $2.5\text{–}3.5\,\text{mm}$） | 必须接在铸件**最厚部位**（如戒头底部厚托或戒臂底部），严禁在薄壁处进水口导致缩孔（Shrinkage Porosity） |

---

### 8.2 工厂起版工程图（Tech Report）与石单（Gem Map）标准化交付规范

一套可直接发往起版厂/镶嵌厂生产的标准技术交付包（Tech Pack）必须包含以下三大结构化资产：

#### 1. 四视图正交工程图纸必标尺寸清单
* **正视图（Front View）**：戒圈精确内径 $\varnothing D_{\text{inner}}$、戒圈外径、戒头总高 $H_{\text{head}}$、戒臂底厚 $T_{\text{bottom}}$、主石底尖安全间隙 $C_{\text{safe}}$。
* **俯视图（Top View）**：戒头总长 $\times$ 总宽、主石长宽尺寸、各圈围石排布与**全量石单编号标注（Gem Map）**。
* **侧视图（Side / Profile View）**：戒臂底宽 $W_{\text{bottom}}$、戒臂肩宽 $W_{\text{shoulder}}$、花托侧面镂空结构与爪高。
* **轴测透视图（3/4 Perspective）**：展示整体立体比例、光影与分色金属区域说明。

#### 2. 石单编号编码规则（Gem Map Standard）
* **主石（Center Stone）**：`CS1`, `CS2`, ...
* **内圈梯方钻（Baguette）**：`B1` ~ `Bn`（自 12 点钟方向顺时针连续编号）
* **外圈/光环圆钻（Halo Round）**：`H1` ~ `Hn`（顺时针连续编号）
* **戒臂排石（Shank Melee）**：`S1` ~ `Sn`（按左右肩对称编号）
* **隐藏副石 / 桥位石（Hidden Halo / Bridge）**：`U1` ~ `Un`

#### 3. 标准化生产交付 JSON Schema（Tech Report & BOM Contract）

```json
{
  "schemaVersion": "1.0.0",
  "skuId": "DR-RING-20261227-001",
  "sizing": {
    "standard": "HK",
    "sizeLabel": "13#",
    "innerDiameterMm": 16.80,
    "innerCircumferenceMm": 52.78,
    "comfortFit": true,
    "bandWidthBottomMm": 2.00,
    "bandThicknessBottomMm": 1.75,
    "headTotalHeightMm": 6.45
  },
  "manufacturingSpec": {
    "process": "DIRECT_WAX_CASTING",
    "alloy": "PT950_Co",
    "alloyDensityGcm3": 20.10,
    "cadMeshVolumeMm3": 300.00,
    "estimatedNetWeightG": 6.03,
    "estimatedGrossWeightG": 7.84,
    "appliedLinearShrinkagePct": 1.8,
    "polishingAllowanceMm": 0.15,
    "openGalleryUnderCenter": true,
    "minCuletClearanceMm": 0.42
  },
  "qaTopologyChecks": {
    "watertight2Manifold": true,
    "boundaryEdges": 0,
    "nonManifoldEdges": 0,
    "selfIntersections": 0,
    "eulerGenus": 72,
    "minWallThicknessMm": 0.92,
    "gemMetalInterferencePass": true,
    "maxForbiddenPenetrationMm": 0.000
  },
  "gemBillOfMaterials": [
    {
      "groupCode": "CS",
      "count": 1,
      "species": "Natural Red Spinel",
      "cut": "Cushion",
      "dimensionsMm": [7.00, 8.00, 4.85],
      "settingType": "4-Prong Claw",
      "prongDiameterMm": 1.15,
      "estimatedTotalCarat": 2.15
    },
    {
      "groupCode": "B",
      "count": 20,
      "species": "Natural Diamond (F-G/VVS)",
      "cut": "Tapered Baguette",
      "dimensionsMm": [2.20, 1.10, 0.78],
      "settingType": "Channel / Shared Bar",
      "estimatedTotalCarat": 0.42
    },
    {
      "groupCode": "H",
      "count": 50,
      "species": "Natural Diamond (F-G/VVS)",
      "cut": "Round Brilliant",
      "dimensionsMm": [1.30, 1.30, 0.80],
      "settingType": "Micro-Pave",
      "prongDiameterMm": 0.48,
      "minStoneGapMm": 0.15,
      "estimatedTotalCarat": 0.45
    }
  ]
}
```

---

## 第九章  核心技术书籍与行业标准参考文献详目

| 编号与作者 | 书名 / 论文 / 标准完整题录 | 核心技术贡献 |
| :--- | :--- | :--- |
| **[1] Piegl, L. & Tiller, W. (1997)** | *The NURBS Book* (2nd Edition). Springer-Verlag, Berlin. | 工业 CAD 曲面内核圣经：完整给出 B-Spline/NURBS 求值、节点插入、放样、扫掠与曲面求交算法。 |
| **[2] Botsch, M., Kobbelt, L., Pauly, M., Alliez, P., & Lévy, B. (2010)** | *Polygon Mesh Processing*. A K Peters / CRC Press. | 网格拓扑处理权威著作：半边数据结构、水密二流形修复、重网格化、拉普拉斯公平化与曲面变形。 |
| **[3] Wang, W., Jüttler, B., Zheng, D., & Liu, Y. (2008)** | *Computation of Rotation Minimizing Frames*. ACM Transactions on Graphics (TOG), 27(1), Article 2. | 提出 $O(h^4)$ 四阶精度的双反射旋转最小化标架算法（RMF），根治三维扫掠戒臂与爪部扭曲翻转。 |
| **[4] Issa, R. (2019)** | *Essential Mathematics for Computational Design* (4th Edition). Robert McNeel & Associates. | 参数化计算设计数学指南，系统阐述三维向量、变换矩阵、NURBS 曲率与 $G^0/G^1/G^2$ 连续性。 |
| **[5] Meyer, J. (2022)** | *Advanced Jewellery CAD Modelling in Rhino*. The Crowood Press. | 伦敦哈顿花园资深 CAD 顾问专著，涵盖 NURBS+SubD 珠宝进阶策略与 3D 打印/铸造制造公差。 |
| **[6] Matsuoka, A. & Buscaglia, D.** | *Essential Guide for Digital Jewelry Design* & *Rhino for Jewelry (Vol. I & II)*. | 基于 Rhino/Grasshopper 的参数化首饰组件设计与工业级戒托构造系统教程。 |
| **[7] Santa Fe Symposium (2007–2024)** | *Technical Model Making (Part I & II)* & *Santa Fe Symposium on Jewelry Manufacturing Technology Proceedings*. | 全球珠宝制造工程最高权威论文库，量化实测 RTV/LTV/HTV 胶模与合金收缩率及立方增重陷阱。 |
| **[8] Wooding, R. R. & Wooding, W. J.** | *Diamond Setting: The Professional Approach* & *Invisible Setting* (2021). | 爪镶、包镶、微镶、轨道镶与无边隐秘镶的精密开槽几何、吃口比例与防脆裂工艺标准。 |
| **[9] Revere, A. (2011)** | *Professional Jewelry Making: A Contemporary Guide to Traditional Jewelry Techniques*. Brynmorgen Press. | 传统金工力学结构、底托镂空、铰链与高级珠宝工艺基准教材。 |
| **[10] Herbst, T. (2014–2016)** | *Amateur Gemstone Faceting (Volumes 1 & 2)*. | 现代宝石刻面几何学专著，完整推导折射率、全反射临界角与交点切磨法（Meet-Point）刻面角度。 |
| **[11] ISO 8653 / GB/T 11887 / QB/T 1689** | *Jewellery — Ring-sizes (ISO 8653)*; *首饰 贵金属纯度的规定及命名方法 (GB/T 11887)*; *贵金属饰品术语与尺寸规范*. | 国际手寸内周长定义、贵金属合金成分纯度与国内首饰工业制造强制/推荐标准。 |
