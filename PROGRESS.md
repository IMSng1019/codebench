# 开发进度

上海时间 2026-12-28。本地首版候选 0.2.0-rc.1 已完成集成和分组回归，待真实模型与正式服务器联调。开发库与正式部署分开。

- 原始需求提交为 7dc4bed。已核对指定源码，记录在 [源码核对](docs/REFERENCES.md)。
- Windows 工作区原无代码。已检测 Python 3.13、Node 22 和 Linux Docker 引擎。Docker 可用不等于隔离运行器已验收。
- 同步开发 core、curriculum、tutor、runs 和 runner，前两条接口契约见 [课程](curriculum/README.md)、[运行器](docs/RUNNER_API.md)。按开发计划逐项集成与回归。

## 01 · 身份与数据

Django 初始迁移已在开发库执行。python manage.py test core.tests 通过 8 项，含真实 SQLite 文件双线程争用同一邀请码、拒绝重复与过期、CSRF、限速、密码和会话轮换、撤销与停用。Ruff 复查无报错。前端依赖覆盖修复 DOMPurify、KaTeX 间接版本，npm audit 报告 0。隔离教材首批 6 个程序通过 31/31 用例。仍需整站回归、权限专项和页面检查。

## 02 · 后端纵向集成

core 中加入原题规范化、题面原文和版本、私有图片、工作区 CAS、多目标、教学副本和 ZIP、证据、路线、独立检测与成长。python manage.py test core tutor runs 发现 96 项，93 通过、3 项需单独启用隔离节点。课程全量校验仍因后续课程未挂接外站索引而失败，保留断链检查。隔离节点已在 Linux Docker 虚拟机单独实测，必要时复跑，勿把节点证书纳入仓库。前端与赛训、归档、部署仍在开发。真实模型未联调。

## 03 · 课程索引和比赛

42 课、101 练习时全量索引校验通过，原有 15 个扩展题关联缺口已解除。92 个程序通过 371 组教材验证。增加比赛隔离与个人资料、笔记、模板，收紧账号切换和 AI 上下文。python manage.py test core tutor curriculum runs runner.tests.test_units 共 137 项，134 通过、3 项隔离联调需另跑。待补课程和前端均在继续。

## 04 · 课程和 Web 集成

- [课程覆盖](docs/COURSE_COVERAGE.md) 已达 54 门、170 题、28 个原题索引，124 个 C++ 程序经隔离容器 1860 组检验。后续改教材须重跑。
- 首轮构建及浏览器验证已接通全部六个入口。前缀和溢出→修复→独立变式→复盘、降温多程序对拍→缩减→回归→新旧重放各一次 Edge 完整通过。修正独立交卷时的过期导航、定时刷新重置对拍结果和旧版本通过标记。构建入口 JS 分包至 gzip 约 86 KB，Monaco 约 1 MB 延迟加载。
- 常规回归命令 python manage.py test core tutor curriculum runs runner.tests.test_units 共 191 项，185 通过，6 项需隔离联调。npm test 10 项，npm audit 未报问题。另见 [节点实测](docs/RUNNER_TESTS.md)、[AI 教学](docs/AI_TEACHING.md)、[归档](docs/ARCHIVE.md)。模型上游由测试替身提供，绝未启用演示接口。
- 接着验收网页选装语言、跨设备会话与冲突，补部署演练、文档、系统边界复核。启动真实节点测试需独立测试目录及 mTLS，未经配置的执行请求应当失败。

## 05 · 跨模块审查、迁移与部署验收

- 上一完整代码检查点 93b09ee。已增加题目级短诊断、延期与原训练方式、统一复习和奖励计算、讲解曝光控制，修正换语言时晚到的输入、浏览器后退冲突、历史成绩合并和教师草稿竞争。新增 core.0002 迁移与 runs.0002 迁移，请先运行 migrate。
- 当前普通 Python 全库检查共 252 项，222 通过，30 项接真实沙箱时另外执行。真实隔离单测 23 项、mTLS 7 项已独立跑过。前端构建和 11 项单测通过，npm audit 未报风险。全套浏览器结果见后续验收记录。前缀和 20 万规模完整输入与输出实测已通过。
- 按 [上线手册](docs/DEPLOYMENT.md) 在本机 Linux 虚拟机做了离线镜像构建、生产设置、HTTPS 与 CA 校验、首位管理员、重建、重启回读、在线整库备份及异目录恢复。修复遗漏的输入解析模块、只读根启动错误、Windows 权限下构建目录遍历。默认 HSTS 保留子域和预加载两项可选提示。
- 目前的浏览器测试实例使用独立用户和独立数据库，不是生产数据。请勿把 .private、.cache、data、.env、证书、sqlite 文件或 .research 纳入 Git。未接真实模型、未向用户服务器发布。

## 06 · 最终候选与后续接手

- 上一个集成提交为 1d83f3b。此后加入 core.0003 的版本化成长规则。改规则只影响新学习事件。增加按文件与目录恢复、光标轻量同步、语言切换与教师应用时的竞态保护。正式比赛跨页同步，闲置过期不受后台轮询干扰。
- Web 发布包已接通 36 项浏览器集成测试（7.6 分钟全部通过）。真实隔离节点运行程序，测试专用模型只代替上游回复。分项结果与限制详见 [验收矩阵](docs/ACCEPTANCE.md)。
- 运行 `python manage.py test` 得 237 项常规通过、30 项条件跳过。专用 Linux Docker 节点 23/23 和 Django mTLS 7/7 另行通过。Edge 集成 36/36，含多设备、真实程序检测、教学副本、比赛、独立回忆和对拍。Vite 构建、前端单测 11/11、Ruff、无迁移漂移、npm audit 通过。部署锁的 Pillow 公告、HSTS 策略、诊断和平台边界见 [安全](docs/SECURITY.md)。
- 实测与截图见 [验收](docs/ACCEPTANCE.md)，入口见 [README](README.md)。完整源码的当前版本使用 `git rev-parse HEAD`，本地交付包的源码点记录在其 manifest.json。下一次开始请先 `git status --short`，切勿移除未提交文件或用户运行数据。
- 下一阶段需要用户的真实服务商与部署资料。按 [模型配置](docs/AI.md) 绑定 HTTPS 目标，使用无个人信息质量探测再开通成员。按 [运维](docs/DEPLOYMENT.md) 复核域名、反代、备份、资源预算和私网证书。已知升级动作是跟进 Pillow 修复版、重新锁定 wheel 与镜像并跑验收。进阶题、更多语言、公开成绩同步保持规划状态，任何扩展仍禁 RMJ。

下次接手从 git status、git log 和 [任务清单](DEVELOPMENT_PLAN.md) 核对当前进展。无用户 API Key，无正式部署信息。任何未列实测的功能均不得认定为已验收。
