# 首阶段课程覆盖与实测记录

2026 年 12 月 29 日（上海时间）复验。范围包含 [需求第三节](../MASTER_PROMPT.md) 与 [ICPC 实战手册](../ICPC_FIELD_GUIDE.md)。书面课程、例程、练习、解析和验证材料均可随站点部署，运行不需要联网读取这些参考来源。课程编号和备选解法标签只描述内容，个人学习顺序由独立的路线服务决定。

本次 54 课均更新到第 2 版，各增加一道选课问题和一道课后回想题。原 ID、练习与题目版本不变。重新构建独立教材验证容器，以非特权身份、只读根目录、无挂载和断网条件编译 124 个程序，严格比较 1,860 组输出，全部通过。以下历史 Markdown 和外站入口核对沿用 12 月 28 日的结果，新增短问题只作为纯文本显示。

## 核验结果

| 项目 | 本次结果 | 复核方式 |
|---|---|---|
| 课程与技能 | 54 节。其中 45 节面向黄题到绿题，9 节 ICPC 实战 | [独立检查清单](../curriculum/requirements.py) 与 [课程目录](../curriculum/__init__.py) 交叉检查，必要先修无环 |
| 本地练习 | 170 题，包括 54 道引导题和 116 道独立变式 | 每节至少两道独立变式，另有单独的课内理解检查 |
| 编程练习 | 124 道，126 组公开样例，368 组站内自测 | 每道有完整输入输出、范围、样例、带注释的 GNU++17 实现和至少两组额外自测，合计 494 组通过运行器协议校验 |
| 非编程练习 | 46 道 | 手算、找错、反例与决策推演，分别有互异选项、正确项、反馈、三级提示与逐步解析。未计入程序运行数 |
| 教材校验 | 23 项独立测试通过 | `python -X utf8 -m unittest curriculum.test_catalog`，包括故意引入坏链接、先修环、缺失解析、被错误去空格的测试数据与重复变式 |
| 安全 Markdown 渲染 | 2485 个课程、题面、提示及解析字段逐个解析 | 用 Web 端现有的 remark-parse、remark-gfm、remark-math 检查，修复 13 处 C++ 模板被当作 HTML 或乘法被解析为强调的情况。复测无此类意外节点 |
| 教材编译回归 | GCC 15.3.0，124 份源码全部编译成功，1860 / 1860 组验证通过 | 正常构建 `-std=gnu++17 -O2 -Wall -Wextra -Werror`。每组独立启动，非零退出、标准错误非空、输出不同或超时都判失败 |
| 额外独立验证 | 1366 组只在教材 CI 运行的用例 | [确定性小规模对照](../curriculum/small_cases.py) 与 [穷举和规模检查](../curriculum/oracle_cases.py)。不进入学员题库、成长记录和模型请求 |
| 延伸资源 | 19 道洛谷、9 道 Codeforces 直链，16 个 OI Wiki 阅读入口，7 项赛事与诊断参考 | 逐个核对原站链接。无题面转载、代登录、代交、第三方执行或外站成绩推断 |

`python -X utf8 -m curriculum` 检查必修清单、双向关联、先修环、缺失练习、重复题面、解析、样例、推演表、单组体积、独立变式和允许的链接。`--json` 输出每节课明细，`--table` 可重建下表。这个命令只统计可供执行的材料。实际编译和输出验证另用 [容器命令](../curriculum/README.md) 完成。上表的实测来自隔离教材容器，与正式服务、用户工作区接入、真实模型或外站判题分开验收。

### 验证版本

两个摘要分别覆盖当前完整教材，以及按运行顺序拼入的练习 ID、版本、源码、样例、自测和额外验证输入输出。静态清单与容器实际运行打印的摘要相同。修改教材后需重新核对相应证据。

```text
contentSha256 8b1fd2275ee758b29381fd640e77319663cf5ba9b1ca7ba4f29bfe9de93c9e1e
verificationInputsSha256 b40dd83dccc98a4967fefd13b9400ae89b7d95ff0b98c25bdd9bef60ad358dbb
```

## 逐技能清单

每个课程 ID 对应同名主技能。练习 ID 可在 PROBLEMS 中反查适用范围、关联技能、先修、估时、版本、来源、三级提示、解答、错因和复盘问句。每课的引导题提供教学例程或推演，独立题的参考解只在请求帮助或复盘时开放。最后一列为该课所有编程题的样例数、自测数和额外离线核对数，均已计入上方运行总数。

### 读题与建模

| 课程与技能 ID | 必要先修 | 引导练习 | 独立变式 | 样例 / 自测 / 离线 |
|---|---|---|---|---|
| 把题意写成五行 · modeling | 无 | adjacent-pairs | door-state、sum-limits | 推演与找错 |
| 估算时间与内存 · complexity | modeling | scan-budget | memory-budget、nested-moves | 推演与找错 |

### GNU++17 与实现

| 课程与技能 ID | 必要先修 | 引导练习 | 独立变式 | 样例 / 自测 / 离线 |
|---|---|---|---|---|
| 读入、分支与循环 · io | 无 | positive-days | finish-line、stop-signal | 3 / 9 / 30 |
| 数组与区间下标 · indices | io | seat-values | mirror-shelf、cut-deck | 3 / 7 / 30 |
| 整数范围与中间溢出 · integers | io | poster-area | supply-bill、altitude-energy | 3 / 8 / 30 |
| 整数除法与浮点精度 · precision | integers | quarter-scores | ratio-order、rounded-rate | 3 / 9 / 30 |
| 函数、引用与副本 · functions | indices | water-tank | exchange-bins、calibration | 3 / 8 / 30 |
| 容器、迭代器与常用算法 · stl | functions、complexity | visitor-counts | active-cards、open-seat | 3 / 6 / 30 |
| 初始化与多组清空 · initialization | indices | batch-colors | night-peaks、rain-streak | 3 / 6 / 30 |

### 基础算法与技巧

| 课程与技能 ID | 必要先修 | 引导练习 | 独立变式 | 样例 / 自测 / 离线 |
|---|---|---|---|---|
| 模拟与事件顺序 · simulation | io、modeling | hallway | message-cycle、compass | 3 / 9 / 30 |
| 枚举变量与去重 · enumeration | indices、complexity、integers | pair-cards | tile-frames、podium | 3 / 9 / 30 |
| 排序与严格比较器 · sorting | stl | ranking | station-gap、common-stop | 3 / 9 / 30 |
| 前缀和 · prefix | indices、integers、complexity | library | cooling、segments、ring、trail、weighted | 7 / 22 / 18 |
| 差分与批量修改 · difference | prefix | light-levels | patrol-overlap、shift-batches | 3 / 9 / 30 |
| 把条件变成计数 · counting | enumeration、initialization | color-pairs | symmetric-badges、anagram | 3 / 9 / 21 |
| 二分查找与重复值边界 · binary | indices、complexity | first-ge | last-le、price-window、shelves、nearest | 5 / 17 / 75 |
| 贪心选择与交换论证 · greedy | sorting | meetings | photo-times、fuel-stops | 3 / 9 / 30 |
| 二分答案 · binary-answer | binary、monotonicity、greedy、integers | shipping | cord、printers、spacing、splitting | 5 / 19 / 141 |
| 双指针与候选排除 · pointers | sorting、integers | exact-load | common-parts、earlier | 3 / 9 / 30 |
| 滑动窗口与非负条件 · window | pointers、monotonicity | budget-walk | urgent-shift、limited-kinds | 3 / 9 / 30 |
| 离散化与排名映射 · compression | sorting、binary、counting | dense-ranks | sparse-ledger、paint-length | 3 / 8 / 30 |
| 位运算与小集合 · bits | integers、enumeration | switches | pick-parcels、unpaired-ticket | 3 / 9 / 30 |

### 正确性与调试

| 课程与技能 ID | 必要先修 | 引导练习 | 独立变式 | 样例 / 自测 / 离线 |
|---|---|---|---|---|
| 单调性与可行性判断 · monotonicity | modeling | truth-table | ticket-hole、fixed-gap | 推演与找错 |
| 不变量、归纳与反证 · invariants | modeling、io | sum-loop | candy-parity、shrinking-range | 推演与找错 |
| 最小反例与边界测试 · counterexample | modeling、enumeration | strict-equal | shrink-index、pair-oracle | 推演与找错 |
| 从首条诊断到第一次偏差 · debugging | io、indices、integers、complexity | trace-prefix | stuck-loop、name-scope、second-case | 推演与找错 |

### 数学与字符串

| 课程与技能 ID | 必要先修 | 引导练习 | 独立变式 | 样例 / 自测 / 离线 |
|---|---|---|---|---|
| 整除、商与上下取整 · division | integers | pack-boxes | bell-times、low-temperature | 3 / 8 / 30 |
| 用因数对判断素数 · prime | division、functions、complexity | prime-check | prime-pairs、prime-window | 3 / 9 / 30 |
| 最大公约数与辗转相除 · gcd | division | equal-strips | aligned-lamps、uniform-markers | 3 / 9 / 30 |
| 余数与循环位置 · modulo | division | wheel | serial、whole-weeks | 3 / 9 / 30 |
| 组合计数与贡献 · combinations | counting、division | cross-group | all-journeys、camera-triples | 3 / 9 / 30 |
| 字符串读入、扫描与匹配 · strings | indices、complexity | stencil | subsequence、word-length | 3 / 10 / 30 |

### 搜索、数据结构与图

| 课程与技能 ID | 必要先修 | 引导练习 | 独立变式 | 样例 / 自测 / 离线 |
|---|---|---|---|---|
| 栈与逆序撤销 · stack | stl、strings | brackets | undo-line、erase-neighbors | 4 / 9 / 30 |
| 队列与按序处理 · queue | stl | print-turns | recent-log、two-lines | 3 / 8 / 30 |
| 递归、分治与调用栈 · recursion | functions、stack、division | digit-sum | fold-maximum、folded-message | 3 / 9 / 30 |
| 回溯与安全剪枝 · backtracking | recursion、enumeration | fixed-picks | no-neighbors、prime-council | 3 / 9 / 30 |
| 图的表示与邻接表 · graph | modeling、stl | departures | second-stop、receiver | 3 / 8 / 30 |
| 深度优先搜索与连通块 · dfs | graph、stack、backtracking | islands | ink、small-maze | 3 / 8 / 30 |
| 广度优先搜索与最少步数 · bfs | graph、queue | station-hops | number-panel、escape | 3 / 9 / 32 |
| 并查集与动态连通 · dsu | graph、recursion | join-query | road-time、connected-pairs | 3 / 8 / 30 |
| 树的遍历与子树汇总 · tree | dfs、integers | subtree | root-fees、tallest-level | 3 / 8 / 21 |
| 非负权最短路 · shortest | bfs、integers、stl | fare | to-hub、dispatch | 3 / 9 / 34 |

### 动态规划

| 课程与技能 ID | 必要先修 | 引导练习 | 独立变式 | 样例 / 自测 / 离线 |
|---|---|---|---|---|
| 线性 DP 的状态与转移 · dp | indices、integers、complexity、recursion | rest-days | best-spell、value-garden | 3 / 9 / 54 |
| 0/1 背包与倒序更新 · knapsack | dp | field-bag | free-space、lightest-team | 3 / 9 / 54 |
| 完全背包与精确容量 · unbounded | knapsack | repeating-kits | exact-panels、postage | 3 / 11 / 46 |

### ICPC 从零实战

| 课程与技能 ID | 必要先修 | 引导练习 | 独立变式 | 样例 / 自测 / 离线 |
|---|---|---|---|---|
| 第一次看榜与算罚时 · icpc-1 | 无 | penalty-92 | penalty-112、freeze-choice | 推演与找错 |
| 三个人共用一台电脑 · icpc-2 | icpc-1 | queue-22 | handoff、last-minutes | 推演与找错 |
| 从英文限制推到解法 · icpc-3 | modeling、complexity | paper-five | paper-state、paper-proof | 推演与找错 |
| 用降温题练六种检查 · icpc-4 | prefix、counting | cooling-witness | lab-segments、lab-strict | 推演与找错 |
| 按手里的证据选测试 · icpc-5 | counterexample | choose-check | float-near-zero、tree-generator | 推演与找错 |
| 第一次搭对拍 · icpc-6 | icpc-4、icpc-5 | first-mismatch | broken-generator、repeat-seed | 推演与找错 |
| 按判题结果查错 · icpc-7 | debugging | triage-queue | triage-assert、triage-protocol | 推演与找错 |
| 提交前最后一分钟 · icpc-8 | icpc-1 | submit-files | final-build、receipt | 推演与找错 |
| 把失分变成下一次练习 · icpc-9 | icpc-1 | next-training | first-stall、transfer-proof | 推演与找错 |

## 技巧与实例核对

- [建模](../curriculum/modeling.py) 和 [实现细节](../curriculum/cpp.py) 处理五行草稿、复杂度、引用、迭代器、精度与多组清空。检索“多组数据第二组错”定位 initialization。检索“long long 还是溢出”定位 [integers](../curriculum/basics.py)。
- [前缀和](../curriculum/prefix.py) 的四天示例、两组图书馆输入和大整数输出按原要求核对。降温、设备状态段、环形步道、双向爬升和逐日加权分别改变计数对象、边界或权重。已展开讲解的同题示例由曝光映射提供给独立检测服务。
- [二分查找](../curriculum/binary.py) 可按“二分死循环”检索。重复值靠右边界与真假表不单调分别落到 binary 与 monotonicity。后续 [二分答案](../curriculum/optimization.py) 要求先区分检查过程的正确性和可行方向。变式包含无解、多个周期同时完成、最大最小间隔与最少拆分。
- [基础算法](../curriculum/linear.py)、[排序与贪心](../curriculum/ordering.py)、[区间与位运算](../curriculum/scanning.py) 中分别有事件先后、枚举去重、交换证明、滑动窗口、坐标差、位宽和空集的误用例子。
- [数学](../curriculum/arithmetic.py)、[组合与文本](../curriculum/combinatorics.py)、[动态规划](../curriculum/dynamic.py) 覆盖平方边界、符号、余数、贡献、重叠匹配、状态定义、初始化、遍历方向和不可达状态。
- [栈和队列](../curriculum/containers.py)、[递归回溯](../curriculum/search.py)、[图搜索](../curriculum/graph.py) 和 [树与带权图](../curriculum/networks.py) 区分入队时标记、路径上暂时标记、连通性永久标记与堆中的过期条目。
- [正确性与调试](../curriculum/reasoning.py) 包含不变量、归纳、反证、输入缩减、编译诊断和首次状态偏差。[每道题的训练差异](../curriculum/practice_goals.py) 独立编写，避免将同一个章节简介用于所有题目。
- 实战手册拆成 [规则与分工](../curriculum/contest.py)、[六种检查与对拍](../curriculum/experiments.py)、[排错、提交前检查与复盘](../curriculum/finish.py)。每节给出适用条件、推演表、易误判之处、工具入口、纸笔替代和独立挑战。罚时小测原例为 2 题 92 分钟，变式为 2 题 112 分钟。按 [2026 年世界总决赛规则](https://worldfinals.icpc.global/2026/about/) 核对计分示例，另列 [现场环境](https://icpc.global/worldfinals/programming-environment) 与 [2026 Asia EC 网络预选赛手册](https://icpc.pku.edu.cn/docs/2026-08/77ea6405152140158e9730cac73e04ed.pdf) 的适用范围。参赛时以所在场次的正式规则为准。

### 教材回归的边界

在降温题上先用 Python 逐对扫描 1 至 6 天、温度取 −1、0、1 的所有 1092 个数组。遍历全部闭区间得到 19956 次询问，错误公式有 4647 次差异，修正公式没有差异。为了另外核验 GNU++17 参考解，把这些数组打包到一次合法输入中，每块前放一个低值，查询不跨块。直接数相邻对产生预期，另有单测验证打包后仍可复现同样数量的差异。教材程序这一整批计作一个进程用例，不把 19956 次询问冒充 19956 次独立编译或启动。

其他离线检查覆盖对切分方案穷举求最优、线性扫描核对二分、枚举子集核对背包、全点对距离核对最短路、20 万项与 20 万查询、20 万节点长链等。小规模生成使用固定种子，运行时不访问网络。规模用例只检验课程程序在这组输入上的结果，不代表不同运行器时限、内存或其他用户程序均已验收。选择题的结构和标答范围经过单测，教学表述仍需后续真实学习反馈。

## 可选原题与训练理由

编号和标题来自需求提供的题表。逐一访问时只核对公开元信息。洛谷评级取 [daily-oi 的原站公开评级快照](https://github.com/Linglu233/daily-oi/blob/37243c5ae23f906632f42d27a0e5cd3ea411788e/题库核验清单.csv) 中 2026 年 12 月 25 日的数值。Codeforces Rating 采用下表每个原题 Problem tags 的标注。两种标尺不互相转换，原站日后可调整难度。没有可核验的校内题号，不创建虚构校内题。可由本人在私有题库中挂接。

| 原题 | 难度快照 | 关联技能 | 练习理由 |
|---|---|---|---|
| [339/A Helpful Maths](https://codeforces.com/problemset/problem/339/A) | Rating 800 | sorting、strings | 把数字和分隔符分开处理。检查排序后怎样恢复原有格式。 |
| [P1177 排序](https://www.luogu.com.cn/problem/P1177) | 洛谷评级 2 | complexity、sorting | 从元素个数估算平方次比较的代价，再用同一输入验证非降次序。 |
| [P2241 统计方形](https://www.luogu.com.cn/problem/P2241) | 洛谷评级 2 | enumeration、counting、integers | 画小网格，分别按两个角、按长宽统计。解释每个长宽能放几次。 |
| [P8218 求区间和](https://www.luogu.com.cn/problem/P8218) | 洛谷评级 2 | prefix | 迁移图书馆的累计量，留意查询数在输入中的位置和第一天的编号。 |
| [313/B Ilya and Queries](https://codeforces.com/problemset/problem/313/B) | Rating 1100 | prefix、strings | 把区间内的相邻关系变成计数，区分字符下标和相邻对的编号。 |
| [P2367 语文成绩](https://www.luogu.com.cn/problem/P2367) | 洛谷评级 2 | difference | 先登记所有区间变化，再还原期末状态并求最小值。留意最后一名。 |
| [295/A Greg and Array](https://codeforces.com/problemset/problem/295/A) | Rating 1400 | difference、integers | 同时观察操作编号和数组下标上的区间。先求每个操作被用几次。 |
| [P2249 查找](https://www.luogu.com.cn/problem/P2249) | 洛谷评级 2 | binary | 遇到重复值时要定位最早的出现位置。试一个落在两数之间的询问。 |
| [706/B Interesting drink](https://codeforces.com/problemset/problem/706/B) | Rating 1100 | sorting、binary | 先把价格排序，再从可买的数量反推最后一个满足条件的位置。 |
| [474/B Worms](https://codeforces.com/problemset/problem/474/B) | Rating 1200 | prefix、binary | 用各堆的累计数量构造有序边界。挑一个刚好落在堆末尾的编号。 |
| [P1873 砍树](https://www.luogu.com.cn/problem/P1873) | 洛谷评级 2 | binary-answer、integers | 固定高度后再比较总量。画出锯口升高时真假变化的方向。 |
| [P1182 数列分段 II](https://www.luogu.com.cn/problem/P1182) | 洛谷评级 3 | binary-answer、greedy | 猜定每段的和上限，论证延后切段不会增加段数。想清非负条件的作用。 |
| [P2678 跳石头](https://www.luogu.com.cn/problem/P2678) | 洛谷评级 3 | binary-answer、greedy | 将距离要求变成移走石头数的限制，单独检查最后一跳的处理。 |
| [160/A Twins](https://codeforces.com/problemset/problem/160/A) | Rating 900 | sorting、greedy | 固定拿走的枚数，尝试把小面额换成大面额。比较条件中的等号不能省略检查。 |
| [P1803 线段覆盖](https://www.luogu.com.cn/problem/P1803) | 洛谷评级 2 | sorting、greedy | 构造让最早开始策略失败的例子，用交换论证检查按结束时间选择。 |
| [P1036 选数](https://www.luogu.com.cn/problem/P1036) | 洛谷评级 2 | prime、backtracking、combinations | 把每组被选下标按递增顺序生成，再验证总和的素性。 |
| [P1605 迷宫](https://www.luogu.com.cn/problem/P1605) | 洛谷评级 2 | dfs、backtracking | 对比统计所有路径和判断可达两种任务。什么时候要恢复访问标记？ |
| [P1443 马的遍历](https://www.luogu.com.cn/problem/P1443) | 洛谷评级 2 | queue、bfs、graph | 把合法跳法看作等代价的边，标出初始位置和不可达格子。 |
| [P1162 填涂颜色](https://www.luogu.com.cn/problem/P1162) | 洛谷评级 2 | bfs、graph | 从边界出发标记与外部连通的格点。先用一条狭缝检验判断。 |
| [520/B Two Buttons](https://codeforces.com/problemset/problem/520/B) | Rating 1400 | modeling、bfs | 试把数字当作状态、按钮当作转移，在搜索前证明需要保留多大的范围。 |
| [P3367 并查集](https://www.luogu.com.cn/problem/P3367) | 洛谷评级 3 | dsu | 核对代表元与原编号的区别，连续合并后再做一次重复合并。 |
| [P1111 修复公路](https://www.luogu.com.cn/problem/P1111) | 洛谷评级 3 | sorting、dsu | 按时间加入公路，跟踪连通块数量何时降到一，考虑始终不连通的情形。 |
| [P1115 最大子段和](https://www.luogu.com.cn/problem/P1115) | 洛谷评级 2 | dp | 比较以某处结尾的最优值与全局最优值，先手算全负数组。 |
| [455/A Boredom](https://codeforces.com/problemset/problem/455/A) | Rating 1500 | dp、counting、integers | 把频数变成每种取值的收益，推导相邻取值不能同选时的状态转移。 |
| [P1048 采药](https://www.luogu.com.cn/problem/P1048) | 洛谷评级 2 | knapsack | 把时间看成容量，追问一次更新中前一层的值会不会被覆盖。 |
| [P1049 装箱问题](https://www.luogu.com.cn/problem/P1049) | 洛谷评级 2 | knapsack | 从最少剩余反推最大使用量，用同一件物品解释倒序循环。 |
| [P1616 疯狂的采药](https://www.luogu.com.cn/problem/P1616) | 洛谷评级 2 | unbounded、integers | 从每种可用多次出发重新推导遍历方向，同时核对收益范围。 |
| [189/A Cut Ribbon](https://codeforces.com/problemset/problem/189/A) | Rating 1300 | unbounded | 把容量上限改为恰好达到，区分不可达长度和已经用零段取得的长度。 |

## 维护与范围

上表按 v1 课程内容核对。引导题是教学例程的唯一编程来源，示例未调用外站判题。没有已写课程的后续方向（如树状数组、线段树、进阶 DP）仍属规划范围。新增题目不会自动判定旧技能退步。课程修订后保留稳定 ID，运行 [课程测试](../curriculum/test_catalog.py) 和独立容器验证，记录新的摘要与缺口后再更新本表。
