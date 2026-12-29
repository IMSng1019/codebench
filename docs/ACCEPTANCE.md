# CodeBench 验收证据

## 原站读题 · 未发布

2026-12-29（上海），源码 `c1008ae`，Windows、Python 3.13.15、Node 22.18.0、npm 10.9.3、Edge。使用开发库检查迁移，临时数据库和浏览器上下文执行验收。当前更新不在下方 rc.2 包中。

| 检查 | 结果和复查入口 |
| --- | --- |
| 入口与原稿 | [题号与导入](../core/tests/test_problems.py)、[权限及响应头](../core/tests/test_boundaries.py) 15/15。列表外的 P1001 能按题号和链接复用同一账号的工作区，不产生题面版本、通过记录或求助。另一个账号即使为管理员也不能打开该私人条目 |
| 真实网页 | 另用全新 Edge 上下文和临时站点，在打包的「题库」输入 P8218。点击「显示原题」前未出现外站请求，点击后浏览器向[洛谷原题](https://www.luogu.com.cn/problem/P8218) 发起一次无参数、无来源页、无正文的文档 GET，返回 200。确认原站渲染题面、公式、输入输出和样例，左栏滚动时右侧编辑器保留。页面自身还会加载导航、广告和其他资源。检查 1366×768、1920×1080 和 390×844，没有登录、提交或将原站内容打包 |
| 受限站点 | 空白 Edge 会话直达 [CF 474/B](https://codeforces.com/problemset/problem/474/B) 本次收到 403 验证页及 `X-Frame-Options: SAMEORIGIN`。未操作验证页，未核验登录后的内容。柒行未使用校内题目或账号实测。两站只提供规范原题链接 |
| 可重复回归 | [原站阅读](../web/tests/original.spec.ts) 10 项与[教师预览](../web/tests/tutor.spec.ts) 新增 1 项通过。拦截 OJ 请求，在测试跨域文档确认 `window.credentialless`，另测原站拒绝嵌入、浏览器缺少支持、独立直达、切题和刷新、保留私人内容、输入更换后旧响应、比赛规则和 AI 材料。屏幕覆盖 1366×768、1920×1080、390×844、320×640 和 320×720。这些测试不依赖 OJ 在线，不把替身结果算作原站实测 |
| 其余回归 | `manage.py check`、`makemigrations --check --dry-run`、`python -m curriculum` 通过。54 节课、170 个练习和 28 条原题索引保留。`manage.py test --noinput` 270 通过、30 项跳过。前端 `npm run check`、`npm run format:check`、`npm test` 20/20、`npm run build` 通过。Ruff 检查和格式通过 |
| 全站浏览器 | `npm run e2e -- --output=test-results-original-full` 70 通过、9 项跳过，7.3 分钟。本轮未接独立执行节点或真实模型。浏览器快速切页时出现一次图标字体请求重置，另在全新临时站点逐字节回读全部 100 个静态文件，均与生产构建一致，字体返回 200、154520 字节。构建仍提示按需加载的 Monaco 分包较大 |

页面操作见[使用指南](STUDY.md)，其中的图片仅展示本站入口。下面保留以前版本各自的验收范围。

## 0.2.0-rc.2 · 日常学习体验

2026 年 12 月 29 日，Windows，Python 3.13.15、Node 22.18.0、npm 10.9.3、Edge。课程说明和日常操作见[图文指南](STUDY.md)，实际改动见[七步前后对照](USABILITY.md)。所有用户、凭证和课程作答均为专用验收数据。

| 检查 | 结果和复查入口 |
| --- | --- |
| Django | 开发库执行 `manage.py migrate --noinput`，本次未改变表结构。`manage.py check`、`makemigrations --check --dry-run` 通过。`manage.py test --noinput` 发现 298 项，268 项常规通过，30 项按设计分开执行 |
| 前端 | 在 web 目录用项目缓存 `npm ci --offline --cache ../.cache/npm --no-audit --no-fund` 重新安装 176 个包。`npm test` 16 项通过。严格类型、Prettier、生产构建、Ruff 检查与格式通过。入口约 90 KiB gzip，按需加载的 Monaco 约 1 MiB，构建仍会提示大分包 |
| 隔离执行 | 空闲 Linux Docker 测试虚拟机，cgroup v2、seccomp、固定来源镜像和新签发的测试证书。按[独立测试要求](RUNNER_TESTS.md) 用临时注册表单独跑 23 个节点和 7 个双向证书传输场景。没有在 Web 进程或宿主机执行提交程序 |
| 教材 | `python -X utf8 -m curriculum` 与断网教材容器摘要一致。54 节第 2 版课程、108 个开场和回想问题、170 道练习、28 个原题索引。124 个程序共 1,860 组校验全部通过，详见[覆盖表](COURSE_COVERAGE.md) |
| 个人进度 | [课程清单](../core/tests/test_course_progress.py)、[归档](../core/tests/test_archive.py)、[复盘争写](../core/tests/test_review_edits.py)、[手算争写](../core/tests/test_lesson_drafts.py) 与[推演题](../core/tests/test_paper_practice.py) 检查并发、回读、身份、独立检测与撤销。手工标记不创建题目尝试、讲解曝光、通过记录或经验 |
| 页面 | [版面回归](../web/tests/layout.spec.ts) 实际访问 12 个页面，覆盖 1366×768、1720×950、390×844 和 320×720。逐节翻过全部课程、展开推演表，逐题打开所有推演题。另有主题切换、键盘操作和跨设备恢复测试。这是浏览器调整视口的结果，未覆盖实体手机或读屏器 |
| 浏览器全量 | `npm run e2e` 使用专用隔离节点并启用选装测试，Edge 68/68 通过，用时 9.0 分钟。首轮 66/68，更新两条依赖旧文字的断言，分别要求「可用时间」组内的精确分钟选项、复盘标签为「提示后完成」且包含「已采纳修正」。再次运行全部场景通过 |
| 依赖 | npm audit 报告 0。发布锁的 pip-audit 报告 1 条 Pillow 公告，修复版供应状态见[安全记录](SECURITY.md)。保留告警，不作通过处理 |
| 成品 | [交付记录](RELEASE.md)列明离线包的摘要。新装和从 rc.1 升级均可在重启后读回，另验证整站备份、校验和另目录还原。Edge 的临时开发测试站切页时曾报图标字体连接重置，两套成品测试站均重新下载该字体及所有其他静态文件，100/100 与生产构建逐字节一致 |

浏览器验收依照本文末的临时节点设置。额外设置 `CB_CAPTURE=review` 和 `CB_TUTOR_SCREENSHOTS=review` 可把当前运行的截图写入忽略目录 `.cache/learning-walkthrough/final`，复核后再选择性纳入文档。模型只在测试进程替换上游，不使用真实密钥。外部 OJ 请求测试在浏览器侧拦截。没有向公网发布。

这一轮实际画面包括[学习地图](screenshots/study-map.png)、[隔天重练后的成长页](screenshots/study-recall-growth.png)、[前缀和双栏编程](screenshots/study-workspace.png)、[五步讲题与差异预览](screenshots/study-teacher.png)、[多程序对拍发现差异](screenshots/study-stress.png)和[同一输入修正前后重放](screenshots/study-replay.png)。跨日训练的日期由临时服务推进一天，讲题截图明确标注为协议测试模型。

## 0.2.0-rc.1 · 历史记录

环境为 Windows、Python 3.13、Node.js 22、Edge、Linux amd64 Docker 虚拟机。验收时间为上海 2026-12-28。每次浏览器测试从临时数据库开始，测试用户和密钥不进入发布镜像。教师上游使用测试进程内明确标注的协议替身。编译、对拍、诊断、保存、权限与额度测试走真实代码。

## 最近一轮实测

| 项目 | 命令与结果 |
|---|---|
| Python 与 Django | `python manage.py test` 发现 267 项，常规 237 项通过，30 项仅在专用节点独立运行 |
| 节点组 | `python -m unittest runner.tests.test_node -v` 在临时隔离注册表和固定镜像上 23/23 通过，用时 124.788 秒。另运行 LivePrivateTransport，7/7 通过，用时 49.820 秒 |
| 教材 | `python -X utf8 -m curriculum` 与 [独立教材验证](COURSE_COVERAGE.md)，124 个程序共 1860/1860 组严格比较通过 |
| 前端 | TypeScript 严格检查与生产构建通过，11/11 单测通过。全新目录 npm ci 构建与工作区的 96 个产物逐文件摘要一致。Vite 仍提示 Monaco 分包较大，按需加载约 1 MiB gzip，入口约 87 KB gzip |
| 浏览器 | `npm run e2e` 启用回环专用节点和选装测试，Edge 36/36 通过，7.6 分钟。6 赛训、1 语言安装、2 课程、4 自测面板、10 站点、11 AI 与归档、2 整体编程流程 |
| 站点 | 先留整库副本，再重建镜像。迁移 core.0002 和 core.0003 后，通过本地受信 CA 回读原数据。另在新目录验证整库恢复且旧会话无效 |
| 检查 | Ruff、迁移漂移、Git 差异空白与 npm audit 检查通过。pip-audit 仍报告 Pillow 的 [1 条未修复依赖公告](SECURITY.md)，测试覆盖与公告相关的未使用模块和拒绝格式 |

浏览器测试过程中出现过快速切页时临时服务的图标字体连接重置，未影响页面操作和断言。在交付镜像上另外逐字节回读该字体，得到 HTTP 200，154520 字节与实际构建内容完全一致。站点验收脚本另外检查了 HTTPS 跳转、证书验证、强制 Cookie、未授权 CSRF、管理员登录、未启用运行器的关闭状态、真实附件和登录后恢复。原环境回滚命令未执行，自动审批拒绝原因是可能影响主服务。回滚与镜像回收改在临时注册表副本执行，结束后断言原暂存注册表不变。

## 对照 MASTER_PROMPT 第八节

| 场景 | 可复查的证据与结论 |
| --- | --- |
| 受邀用户 | [账号](../core/tests/test_auth.py)、[并发](../core/tests/test_concurrency.py)、[浏览器](../web/tests/site.spec.ts) 验证单次核销、拒绝过期与撤销、密码轮换、设备撤销、权限隔离。老师、编辑器和节点各有账号串读负例 |
| 首次学习 | [今日页面](screenshots/today.png) 和 [路线测试](../core/tests/test_learning.py) 验证 15、45、60 分钟选择不同，建议去重、带依据。手动调整与自动证据分开。先修可查、可跳学 |
| 只访问本站 | [二分答案](../web/tests/learning.spec.ts) 阻断浏览器外部请求，查看贪心先修、推演、示例修改、版本恢复、挂绳与打印室两题，取得 [掌握](screenshots/binary-mastery.png) 和 [回忆证据](screenshots/recall-growth.png)。跨日由隔离测试子进程的时钟推进 24 小时，未修改系统时间或生成虚假通过记录 |
| 同成绩不同路线 | [推荐与纠错](../core/roadmap.py) 在两人同题同总成绩时分别选择重复右端点和单调性，先手推、再独立验证。[短诊断测试](../core/tests/test_diagnostics.py) 核对作答后消除多余诊断 |
| 修正判断 | [学习测试](../core/tests/test_learning.py) 验证已固定任务、推迟草稿、口径更正、重复提交、不同目标、课后查看解析与延迟独立重做。未通过服务器验证的浏览器自述不产生站内通过证据 |
| 课程完整性 | [覆盖表及逐题验证](COURSE_COVERAGE.md)。54 课，170 练习，每课 1 引导、至少 2 独立变式，124 个 GNU++17 程序，1860 组运行验证。28 个扩展原题只供导航。进阶算法列为规划中 |
| AI 五步讲题 | [五步截图](screenshots/teacher-five-steps.png)、[提示词与样本](AI_TEACHING.md)。按既定顺序，支持行号和样例回链。无真实模型密钥，未验证线上模型的内容质量 |
| 修改与复测 | [补丁预览](screenshots/teacher-patch-preview.png)、[联合浏览器测试](../web/tests/tutor.spec.ts)。真实降温错误先在沙箱复现，经预览授权，只将一行修改写入副本，真实复测通过，原稿逐字相同。测试还覆盖撤销、延迟响应和冲突保护 |
| AI 与路线 | [教学测试](../tutor/tests/test_teaching.py) 只接收核验后的候选，保留学生主动确认权。复盘与首次成功分开，应用补丁不会获独立奖励 |
| 接口与额度 | [管理页](screenshots/teacher-setup.png)、[并发预留](../tutor/tests/test_meter.py)、[本地 HTTPS](../tutor/tests/test_local_tls.py) 覆盖两类协议、流与非流、超时、重定向、中断、计数及估算结算 |
| AI 隐私与比赛 | [撤回与竞态](../tutor/tests/test_privacy.py) 和 [正式比赛](../web/tests/contest.spec.ts)。开赛停用，服务端检查权限，丢弃迟到内容。跨标签页也刷新比赛限制 |
| 长期记忆 | [记忆页](screenshots/teacher-memory.png)、[记忆测试](../tutor/tests/test_memory.py)。更正、暂停、撤回、源会话联删、跨模型授权、旧证据失效和长期改善 |
| 成长与技能树 | [地图](screenshots/map.png)、[经验明细](screenshots/growth.png)。同事件唯一记账、旧记录更正、归档合并、并发和规则改版不重发。重复跑样不计经验 |
| 首次模拟 | [九课及工具](ICPC.md)、[赛训测试](../core/tests/test_contests.py)、[交接](screenshots/contest-handoff.png) 和 [时间轴](screenshots/contest-timeline.png)。标准示例 2 题 92 分钟。交接、机器队列、分题复盘、手记更正和真实一分钟到期封场有浏览器覆盖 |
| 多文件与导出 | [工作区单测](../core/tests/test_workspaces.py)、[面板端到端](../web/tests/runner.spec.ts)。含头文件和多目标、当前版本冲突、部分恢复、ZIP、边界校验、依赖变更、模板验证、单文件展开及干净复测 |
| 自动对拍 | [发现反例](screenshots/stress.png)、[新旧重放](screenshots/replay.png)。真实生成、校验、首差暂停、合法缩减、确认回归、修复再测。穷举 19956 个查询，错误版 4647 次不同，修正后 0 |
| 其他检查 | [源码与运行器对照表](RUNNER_TESTS.md) 列明浮点、自定义检查器、性质、多测、极限、交互、模板、调试和分组测试。GNU++ 采用受控插桩、基本块或显式断点，不提供任意调试命令 |
| 同屏做题 | [1366×768](screenshots/workspace.png)、[溢出首差](screenshots/overflow.png)、[宽屏深色](screenshots/wide-dark.png)、[窄屏](screenshots/mobile.png)。左右独立、比例重置、离线重试和资源缺失时基础编辑均有浏览器测试 |
| 三站与私有题面 | [解析和私图测试](../core/tests/test_problems.py)。CF 两种入口和后缀、洛谷 P 题、校站域身份、保留原文、图像重编码。未核验授权的外站全文不自动加载 |
| 跨设备与复盘 | [站点测试](../web/tests/site.spec.ts) 与 [多程序主流程](../web/tests/workspace.spec.ts)。两个独立浏览器上下文直接读写同一数据库，实测拒绝覆盖、旧版恢复、后退隔离、按证明与独立性调整路线 |
| 语言包 | [实机语言页面](screenshots/languages.png) 和 [选装测试](../web/tests/languages.spec.ts)。从仅 GNU++17 开始安装 GNU++20、Python 3，三者实际运行，切回原稿，卸载新包。失败保持旧版另有单测 |
| 运行器 | [23 个隔离场景](../runner/tests/test_node.py)、[7 项 mTLS 联调](../runs/tests/test_api.py) 单独通过。含取消回收、无网络、只读根、超限、全量性能数据、混合语言和中断。正式节点仍需部署前检查 |
| 禁止 RMJ | [出站清单](SECURITY.md) 与 [回归](../core/tests/test_boundaries.py)。浏览器拦截测试确认复制无网络，原题直达只产生独立、无参数、无 Referer、无请求体的 GET |
| 部署与恢复 | [启动与恢复步骤](DEPLOYMENT.md)、[实机脚本](../deploy/test_release.py) 与 [备份用例](../core/tests/test_backup.py)。本机独立 Compose 完成首次迁移、初始化、证书校验、写入、重启、还原与升级回读。没有发布至真实服务器 |

## 交付包独立验收

从 [交付记录](RELEASE.md) 中指定的 ZIP 重新启动。未使用构建目录、原测试数据卷或原管理员。除命令行 HTTPS 读写外，[浏览器复核脚本](../deploy/verify_browser.cjs) 先以导出的本机公开 CA 验证服务器证书，然后只在临时浏览器信任这张已经核验的站点证书，并拦截所有其他 HTTP 来源。已验证真实的 Secure、HttpOnly 与 Strict 会话 Cookie、编译节点未配置时禁用执行、带头文件的历史稿、受保护的 PNG 与退出登录。脚本固定连接 127.0.0.1 对应的 localhost:18443 测试站点，不应用于生产账号。

## 复测方法

在完整源码目录按 [首页](../README.md) 安装环境与构建。运行 `python manage.py test` 时只有显式指定的测试节点才会运行隔离组。常规命令会显示跳过，不能把跳过计作普通通过。隔离组的单独命令和环境要求在 [节点验收](RUNNER_TESTS.md)。测试中禁止接入日常使用的运行环境。

从 web 目录使用 `npm run e2e` 执行本机临时测试。只有独立、空闲、仅启用 GNU++17 的验收节点才设置以下环境。CB_INSTALL_TEST 会真实安装并卸载本次添加的选项。CB_RUNNER_TLS 是本机客户端证书目录的绝对路径。设置 CB_CAPTURE 和 CB_TUTOR_SCREENSHOTS 为 1 可重取截图，操作会更新工作区文件。

```sh
export CB_E2E_RUNNER=1
export CB_RUNNER_IP=127.0.0.1
export CB_RUNNER_PORT=9543
export CB_MANAGER_PORT=9544
export CB_RUNNER_TLS=/absolute/path/to/test-client
export CB_INSTALL_TEST=1
npm run e2e
```

这是一套本机协议验收配置。生产应使用另一组私有地址和证书。服务商真实性、连续教学效果、真实费用、线上 DNS、真实公网证书和独立 Linux 物理部署还需用户提供资料后验证。依赖风险及默认域名策略见 [安全复核](SECURITY.md)。
