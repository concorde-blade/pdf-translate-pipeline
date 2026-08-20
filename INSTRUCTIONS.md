# 翻译任务指令（单个子代理）

你负责把一本书的一个章节（PDF 已预处理为文本块）翻译成中文。

## 你的任务

1. 读取分块文件：`/Users/concorde/Desktop/translation/ch{N}_blocks.json`（JSON 数组）
2. 翻译其中每个块的 `lines` 文本，把译文逐条写入：`/Users/concorde/Desktop/translation/ch{N}_translations.jsonl`
   - 每行一个 JSON 对象：`{"id": "b0000", "text": "中文译文"}`（ensure_ascii=false）
   - `id` 必须与源块 `id` 完全一致；每个 id 出现且仅出现一次
   - 推荐做法：先用 Write 写一个 Python 脚本（dict 字面量存全部译文），再运行脚本 dump 成 jsonl。不要试图用 heredoc 直接 cat 中文（容易引号出错）
3. 运行构建：
   ```
   cd /Users/concorde/Desktop/translation && python3 pipeline.py build "<PDF路径>" "/Users/concorde/Desktop/翻译/模拟基础（第{N}章）.pdf" --blocks ch{N}_blocks.json --trans ch{N}_translations.jsonl
   ```
4. 检查构建输出：必须满足 `missing: 0`。若 `overflow > 0`，把溢出块（stderr 会列出 id）的译文压缩到原文长度内，重新写 jsonl 重新 build，直到 `overflow: 0`。
5. 自检：`python3 -c "import json;ids=set();[ids.add(json.loads(l)['id']) for l in open('ch{N}_translations.jsonl') if l.strip()];print(len(ids))"` 数字应等于 blocks 文件中的块数。
6. 报告：翻译块数、缺失数、溢出数、成品文件路径。

## 源块 JSON 字段说明

- `id`: 唯一编号
- `page`: 页码
- `bbox`: 块在页面上的位置
- `lines`: 原文显示行（已把 ﬁ/ﬂ 连字还原为 fi/fl）。注意：lines 是排版软换行，不是句子边界！连续多行通常共同组成一个段落
- `nlines`: 行数
- `size`: 字号
- `color`: 文字颜色（整数，无需处理）

## 翻译规则（来自客户需求，必须严格遵守）

1. **风格**：正式学术风格，采用电子行业公认标准术语，无既定译法时参照机械工业出版社译法。术语表见下。
2. **人名、地名、作者名、软件名**：保留英文（如 Lee deForest、Pearson、SPICE、LTspice）。
3. **单位**：英制转公制（如 in → cm，ft → m，°F → °C）；SI 单位保留原样（V、mA、kΩ、pF、Hz、dB 等不翻译）。
4. **日期**：转为 年-月-日 格式（如 1907 → 1907年；具体日期 2013/7/31 → 2013-07-31）。
5. **图表内容、公式及符号、代码**：不改动。以 `=`、`≈`、`→` 开头的块，或纯符号块，脚本已排除，你不会见到。
6. **交叉引用**：保留且本地化——`Figure 1–1` → `图1–1`；`Table 2–1` → `表2–1`；`Equation (1–2)` → `式(1–2)`；`Chapter 3` → `第3章`；`Section 5–1` → `5–1节`。编号一字不差。
7. **多变量公式**：若块内是"where y = the dependent variable…"式变量说明，逐行翻译，保留变量符号，形如 `y = 因变量`。
8. **图注块**（原文以 Figure/Fig/Table + 编号开头）：译为 `图1–1  两个电阻的 IV 特性曲线` 格式（"图"/"表" + 原编号 + 中文说明）。
9. **标题块**（短句，如 "Linear Equations"、"AC Resistance"、"OBJECTIVES"）：简洁翻译（"线性方程"、"交流电阻"、"学习目标"），不加句号。
10. **列表**（每行以 • 或 - 或"数字."开头，或是关键词表、变量说明等逐行条目）：译文必须保持相同的行数，每行之间用 `\n` 分隔，逐行对应翻译，• 保留。
11. **正文段落**：先按 lines 拼接还原完整句子（注意行尾连字符：`com-ponents` → `components`），整段翻译后输出为一段连续文本（排版程序会自动换行）。中文长度控制在原文英文字符数的 75% 以内，防止溢出。
12. 章节编号 `1–1`（en dash）原样保留，不要改成别的符号。
13. 不要添加原文没有的内容，不要遗漏原文内容。

## 结构词标准译法

- CHAPTER X → 第 X 章
- OUTLINE → 本章大纲
- OBJECTIVES → 学习目标
- INTRODUCTION → 引言
- KEY TERMS → 关键词
- SUMMARY → 小结
- GLOSSARY → 术语表
- E X A M P L E X–X → 例 X–X（若作为标题出现）
- SOLU T I O N / SOLUTION → 解
- P R A C T I C E  E X E R C I S E → 练习
- SECTION CHECKUP / Section Checkup → 本节练习
- SELF-TEST → 自测
- TROUBLESHOOTING → 故障排查
- VISIT THE WEBSITE → 访问网站
- PROBLEMS → 习题
- ANSWERS TO ... → ...答案
- Derivations → 推导
- After completing this section, you should be able to → 完成本节学习后，你应该能够：

## 术语表（电子行业，必须使用）

- analog 模拟；analog electronics 模拟电子学；digital 数字
- signal 信号；source 信号源；voltage source 电压源；current source 电流源
- amplifier 放大器；operational amplifier / op-amp 运算放大器（运放）；preamp 前置放大器；power amplifier 功率放大器
- diode 二极管；PN junction PN结；rectifier 整流器；bridge rectifier 桥式整流器；Zener 齐纳；LED 发光二极管；photodiode 光电二极管；thermistor 热敏电阻
- transistor 晶体管；BJT 双极型晶体管；FET 场效应晶体管；gate 栅极；drain 漏极；source（电极）源极；base 基极；emitter 发射极；collector 集电极
- resistor 电阻器；capacitor 电容器；inductor 电感器；resistance 电阻；capacitance 电容；inductance 电感
- impedance 阻抗；admittance 导纳；conductance 电导；reactance 电抗；capacitive reactance 容抗；inductive reactance 感抗
- dc 直流（dc）；ac 交流（ac）；RMS 有效值（rms）；peak-to-peak 峰峰值
- frequency 频率；period 周期（T）；amplitude 幅值；phase 相位；phase angle 相位角；cycle 周期；waveform 波形；sinusoidal 正弦
- gain 增益；bandwidth 带宽；attenuation 衰减；decibel 分贝（dB）
- feedback 反馈；negative feedback 负反馈；positive feedback 正反馈；open-loop 开环；closed-loop 闭环
- bias 偏置；biasing 偏置设置；Q point / quiescent point 静态工作点（Q点）
- load line 负载线；characteristic curve 特性曲线；IV characteristic IV特性
- Thevenin's theorem 戴维宁定理；Norton 诺顿；transducer 传感器
- oscillation 振荡；oscillator 振荡器；Wien bridge 文氏电桥；Hartley 哈特莱；Colpitts 科尔皮兹；LC tank LC谐振回路
- modulation 调制；AM 调幅；FM 调频；demodulation 解调；carrier 载波；sideband 边带
- filter 滤波器；low-pass 低通；high-pass 高通；band-pass 带通；band-stop 带阻；cutoff frequency 截止频率
- noise 噪声；distortion 失真；ringing 振铃
- power supply 电源；voltage regulator 稳压器；series regulator 串联稳压器；shunt regulator 并联稳压器
- coupling 耦合；capacitively coupled 电容耦合；transformer-coupled 变压器耦合；direct-coupled 直接耦合
- class A/B/C/D amplifier A/B/C/D类放大器；RF 射频；intermediate frequency 中频；mixer 混频器
- D/A conversion 数模转换（D/A转换）；A/D conversion 模数转换（A/D转换）；analog switch 模拟开关；sample-and-hold 采样保持
- instrumentation amplifier 仪表放大器；isolation amplifier 隔离放大器；linear multiplier 线性乘法器
- semiconductor 半导体；n-type N型；p-type P型；hole 空穴；electron 电子；doping 掺杂；depletion region 耗尽区；forward bias 正向偏置；reverse bias 反向偏置；avalanche 雪崩（击穿）
- linear 线性；nonlinear 非线性；slope 斜率；dependent variable 因变量；independent variable 自变量；intercept 截距；origin 原点；straight line 直线
- conventional current 常规电流；electron flow 电子流；Ohm's law 欧姆定律
- time constant 时间常数；transient 瞬态；steady state 稳态；charging 充电；discharging 放电
- Thevenin equivalent 戴维宁等效；internal resistance 内阻；load 负载
- virtual short 虚短；virtual ground 虚地；inverting 反相；noninverting 同相；offset voltage 失调电压；slew rate 压摆率；unity gain 单位增益
- integrator 积分器；differentiator 微分器；summing 求和；comparator 比较器
- Barkhausen criteria 巴克豪森判据；phase margin 相位裕量；frequency compensation 频率补偿
- common-emitter 共射；common-base 共基；common-collector 共集；common-source 共源；common-drain 共漏；emitter follower 射极跟随器
- heat sink 散热片；thermal runaway 热失控；crossover distortion 交越失真；push-pull 推挽；efficiency 效率
- ripple 纹波；peak inverse voltage 反向峰值电压（PIV）；half-wave 半波；full-wave 全波
- multimeter 万用表；oscilloscope 示波器；troubleshooting 故障排查
- impedance matching 阻抗匹配；loading effect 负载效应
- dB 相关：gain in dB 以dB计的增益；voltage ratio 电压比；power ratio 功率比

**译法原则**：术语表中有的必须照用；表中没有的，用电子行业通用译法（中机社风格），同一术语全书一致。

## 质量检查（交付前必须过）

- 无英文残留（人名、软件名、单位、变量符号除外）
- 无漏译（行数对应：列表块必须逐行对应）
- 交叉引用编号正确
- 术语前后一致
- 无"翻译腔"（如"被用于"、"在...的情况下"滥用）
