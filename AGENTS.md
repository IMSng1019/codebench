# CodeBench 开发约定

每次接手先完整阅读 [MASTER_PROMPT.md](MASTER_PROMPT.md) 与 [ICPC_FIELD_GUIDE.md](ICPC_FIELD_GUIDE.md)。二者是共同的产品基线。查阅 [进度](PROGRESS.md)、[开发计划](DEVELOPMENT_PLAN.md)、[架构](ARCHITECTURE.md)、[变更记录](CHANGELOG.md)，再检查 git status 与当前分支。不可丢弃未提交改动。参考资料见 [源码核对](docs/REFERENCES.md)。

## 界限

- 严禁 RMJ。没有代登录、代交、第三方执行、OJ Cookie、凭据采集、自动化传送或隐藏开关。只给用户两个独立动作，复制主解与导航到去掉参数的原站题目，CF 直接到原站。
- 编译和运行均只到本人部署的隔离节点。Web 与宿主不得直接运行用户程序，无合格隔离时拒跑并说明。运行器没有业务数据或模型密钥。安装仅限经过校验的清单。
- 数据逐请求按会话归属过滤，包括管理员、异步任务、缓存、导入和附件。接口写操作要 CSRF。日志不得记录私有正文、令牌或凭据。测试账号仅在临时库。
- AI 必须先授权，按轮预览材料。禁止自动上传、越权读取、替换代码、伪造验证或自动改成绩。正式比赛在服务端阻断并取消在途 AI，独立检测求助须经确认并保留之前的独立片段。
- 课程可离线完成，语义不变保留 ID。样例、自测、手记成绩、求助和能力分别存取。奖励基于幂等证据。规划中功能、测试替身、未联调接口不得冒充已验证产品能力。

## 开发循环

优先打通可用路径，保持数据迁移向前兼容。新增权限、CAS、推荐、奖励、隐私、安全和编译边界必须有可重复的正常与失败测试。先在开发库执行迁移，运行相关测试，复查变更差异，再跑回归、类型检查和生产构建。触及界面时在实际浏览器验证笔记本、宽屏和窄屏。各阶段记录环境、命令、测试数量、缺口和修正，更新根目录文档，分主题本地提交。不要自动推送、部署、创建生产账号或提交密钥、数据库、外部仓库、构建产物。


## 常用验收入口

- Python 3.13，Windows 使用 `.venv/Scripts/python.exe`。正式数据库不用于测试。运行 `python manage.py check`、`python manage.py makemigrations --check --dry-run`、`python manage.py test` 和 `python -m curriculum`。
- 在 web 目录执行 `npm ci`、`npm run build`、`npm test`、`npm run e2e`。UI 验收使用打包静态文件，修改源码后必须先重建。验收临时用户不属于日常开发库。保持 TypeScript 严格检查和 Prettier、Ruff 格式。
- [隔离节点测试](docs/RUNNER_TESTS.md) 只在明确的独立测试 VM、测试证书和临时注册表运行。任何时间都不得直接在宿主运行用户提交。进入容器真实执行前必须具备全部隔离条件。没有真实模型时，只允许在测试进程替换上游，并在说明中写明边界。
- 构建产物与成品镜像包在忽略目录。发行版本与锁文件一致，先核对 [安全复核](docs/SECURITY.md)、[验收结果](docs/ACCEPTANCE.md) 和 [运维手册](docs/DEPLOYMENT.md)。
