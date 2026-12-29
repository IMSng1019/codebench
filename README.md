# CodeBench

最近交付版本为 **0.2.0-rc.2**。`delivery/` 中的安装包和源码包不包含下方的原站读题更新。使用此更新需从当前源码重新构建前端并重启 Web 服务。旧站升级请先备份，按[升级说明](deploy/OFFLINE.md)保留原有用户、数据卷和密钥。

给自己和受邀同学用的中文算法竞赛工作台。站内课程、个人草稿、编辑器资源、学习记录和复盘都保存在站点。模型服务可选。只有配置好站长控制的隔离节点后，浏览器才能提交站内自测任务。

[交付版本与验证](docs/RELEASE.md) · [预构建包说明](deploy/OFFLINE.md) · [开发计划](DEVELOPMENT_PLAN.md) · [当前进度](PROGRESS.md) · [架构](ARCHITECTURE.md) · [上线手册](docs/DEPLOYMENT.md) · [课程覆盖](docs/COURSE_COVERAGE.md) · [验收证据](docs/ACCEPTANCE.md)

**直接做 OJ 原题**。在「题库 → 从原站做题」输入 `P8218`、`CF 474B` 或柒行题目链接，点「进入工作台」。列表外的题同样可以开稿。洛谷 P 题可在支持凭据隔离的浏览器中点「显示原题」，在左栏读原站网页。三站都能点「在原站看题」，无需导入题面。[查看步骤与分屏办法](docs/STUDY.md#直接做-oj-原题)。

**已经会了一部分？** 从「课程与技巧」直接选课。已会的内容可以单节或按章标记，想先看看后面则点「下一节」。只有几分钟时，点「今天 → 推演热身」，不用配置编译器或模型。[看图了解选课、跳学和草稿保存](docs/STUDY.md)。

![真实学习首页](docs/screenshots/study-today.png)

## 从空目录配置到登录

### 本机开发

准备 Python 3.13、Node.js 22.18 或同系列更新版本、npm。下面的示例从本仓库根目录开始。首次安装需要下载依赖。

Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix web ci
npm.cmd --prefix web run build
.\.venv\Scripts\python.exe manage.py migrate --noinput
.\.venv\Scripts\python.exe manage.py initadmin 管理员
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
```

Linux

```sh
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
npm --prefix web ci
npm --prefix web run build
python manage.py migrate --noinput
python manage.py initadmin 管理员
python manage.py runserver 127.0.0.1:8000 --noreload
```

打开 [本机站点](http://127.0.0.1:8000/)。初始化只在空库执行一次，密码由你交互输入，没有默认账户。日后重启只需运行最后的启动命令。数据在 `data/`，如需隔离实例可通过绝对路径 `CB_DATA` 指定其他目录。不要把开发服务监听到公网。修改前端可在另一个终端执行 `npm --prefix web run dev`，开发服务器将本站 API 代理到回环 8000 端口。

### 正式环境

按 [部署与恢复手册](docs/DEPLOYMENT.md) 准备 Linux 主机、DNS、HTTPS 和受控的私有执行节点。容器只将 Caddy 的 Web 端口对外公布。仓库无线上账号、服务令牌或已签发的私钥。真实服务器信息未提供，本次没有推送或远程部署。请阅读 [安全复核与未修复依赖公告](docs/SECURITY.md)。

## 用站内功能完成第一次学习

1. 登录管理员，在个人菜单的「管理中心 → 账号与邀请」签发一次性凭证。成员在「有邀请码，创建账号」中使用。新成员的模型权限默认关闭。
2. 「今天」选 45 分钟。新用户可从「前缀和」开始，预测借还净量并点「算下一格」，再做课后小测。首页点「这节我会了」会换一项建议，手动标记不改练习成绩。
3. 在「图书馆的借还记录」中编辑代码。Ctrl + S 保存，Ctrl + Enter 运行样例。展开底部自测面板的「高级」可比较版本、生成用例、设置多目标、性能测试或创建对拍。完整检测使用站内独立测试数据。外站 AC 只能手记。
4. 在「复盘」记下自己的思路、卡点和下次要试的办法，也可以换一道没见过的题。检测求助需要先确认转练习。按学习记录调整后续建议，可在「我的成长」查看奖励依据。
5. 按 [AI 老师配置](docs/AI.md) 在服务器绑定安全地址与密钥引用，管理中心添加模型、主动测试、按账号赋权和限额。发送前核对本轮材料。参阅 [五步讲题示例与回归](docs/AI_TEACHING.md)、[长期记忆与归档](docs/ARCHIVE.md)。
6. 按 [隔离运行器](docs/RUNNER.md) 配置独立 Linux 虚拟机、GNU++17 和 mTLS。成员端自行安装编译器没有作用。隔离服务停用时，仍能读课、保存和下载。管理员可在「语言与运行环境」选装 GNU++20 和 Python 3。
7. [ICPC 实战](docs/ICPC.md) 包含九节短课、纸面清单和个人模拟。正式参赛时先查本场规定。网站在赛时关闭 AI，关闭功能本身不能代替赛事许可。

![站内双栏编辑与检测](docs/screenshots/study-workspace.png)

## 关键约束

严格禁止 RMJ。只识别洛谷、Codeforces、柒行 OJ 的原题身份。仅在本人点击后由浏览器导航，复制代码单独操作。本站不读取原站网页内容、不接收 OJ 登录凭据、不代交、不轮询结果。个人导入仅限有权使用的材料。模型没有执行、提交或直接改成绩的权限。

账号切换会销毁浏览器中未保存的内容。断网时编辑器和课程手算保留本页待同步的改动，恢复连接后自动重试。笔记和复盘需主动点保存，工作台笔记及复盘草稿可跨站内页面暂存，整页刷新前记得保存。离线时先下载代码副本再关闭浏览器。服务器需要可靠的持久化存储与备份。

## 复查

```sh
python -X utf8 -m curriculum
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
ruff check .
npm --prefix web run build
npm --prefix web test
npm --prefix web run e2e
```

Windows 使用虚拟环境内的 python.exe、ruff.exe 和 npm.cmd。端到端测试会启动临时数据库，不读取正式模型密钥。Windows 默认选择已安装的 Edge，其他环境按 Playwright 安装 Chromium 或设置 `CB_BROWSER_CHANNEL`。默认不执行对接真实隔离节点的测试，跳过项不是成功记录。见 [真实节点验收](docs/RUNNER_TESTS.md) 与 [站内教材验证](curriculum/README.md)。

接手开发请先阅读 [项目规范](AGENTS.md)、[完整需求](MASTER_PROMPT.md) 和 [实战手册](ICPC_FIELD_GUIDE.md)。
