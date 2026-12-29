# CodeBench · Linux x86-64 本地部署包

仅供站点维护者使用。此包包含两个已构建的 Docker 镜像、部署模板和独立自测节点实现。它不含站点数据、运行中的会话、真实 API 密钥、正式证书或预设管理员。来源版本与文件摘要见 manifest.json。

给学习者的[图文使用指南](../docs/STUDY.md)介绍选课、跳学、手算、笔记和复盘。

## 从 0.2.0-rc.1 升级到 0.2.0-rc.2

已在使用本站的维护者请先核对原 Compose 项目名、镜像标签和卷名。在维护窗口备份数据库，并安全保留原来的配置和密钥，参阅[备份与恢复](../docs/DEPLOYMENT.md)。此版本没有新增数据库迁移，所有课程及题目 ID 均保留。

1. 把新版解压到另一个目录，核对清单后导入新版 images.tar。保留旧包、旧镜像和原站配置。
2. 在原站的配置中仅更新 Web 和代理的镜像标签，分别为 `CB_IMAGE=codebench-web:0.2.0-rc.2` 和 `CB_PROXY_IMAGE=codebench-proxy:0.2.0-rc.2`。核对原站正在使用的 Compose 文件与本包一致。保留原项目名、数据卷、CB_SECRET_KEY、模型配置和运行器证书。已有站点无需重新执行初始化或创建管理员。
3. 在原项目目录先运行 `docker compose config --quiet`，核对项目和卷，再用 `docker compose up -d --no-build --pull never --wait` 更新。原站使用独立节点时保留 `--profile runner`，同步更新 worker。
4. 用原账号登录，确认原草稿、笔记、练习与新课程进度入口，检查服务状态。页面若仍旧，先保存未提交的内容再刷新。需要回退时按运维手册从备份在新卷验证恢复，保留现有数据卷。

## 第一次启动站点

1. 从可信渠道核对压缩包 SHA-256，解压后进入本目录。准备 Linux amd64 主机、Docker Compose、Python 3.13 和自己的域名。DNS 解析及防火墙放行本机入站 80 和 443。保持本目录只对维护者可读。
2. 导入镜像并创建随机站点密钥。以下命令中的 study.example.org 要改为你的真实域名。

```sh
docker load -i images.tar
python3.13 deploy/prepare.py --init study.example.org --config-only
mkdir -p .private/runner-client
docker compose config --quiet
docker compose run --rm --no-deps --pull never migrate
docker compose run --rm --no-deps --pull never maintenance initadmin 管理员
docker compose up -d --no-build --pull never --wait
docker compose ps
```

3. 用浏览器访问自己的 HTTPS 域名。首位管理员可从个人菜单签发邀请。反向代理默认向受信 CA 自动申请证书，需要相应网络条件。彻底离线的内网需要自行配置受信证书和代理。
4. 业务镜像采用只读根、非特权账号与独立持久卷。此包没有 Node 源码构建目录，请一直使用 `--no-build`。部署时请固定项目名及数据卷。不要把迁移回滚等同于删除卷。

## 开启可选服务

- [独立运行节点](../docs/RUNNER.md) 必须单独部署。只把 runner/ 放到专用 Linux VM，在可信管理机生成 mTLS 证书。工具链镜像需按固定摘要安装或预先导入。它们没有混入 Web 镜像。未接通时编辑、课程、归档可用，执行入口关闭。设置 .env 后使用 `docker compose --profile runner up -d --no-build --pull never --wait`。
- [AI 老师](../docs/AI.md) 先在 Web 侧的 .env.models 绑定地址和密钥，再通过管理页面配置模型与额度。没有模型密钥时不产生任何演示回答。
- 参考 [运维手册](../docs/DEPLOYMENT.md) 的备份还原和 [个人归档](../docs/ARCHIVE.md)。密钥和数据备份要分别加密保管。

本包与完整 Git 源码工作区分开，开发文档、自动化回归和更详细的本机验收证据见与 manifest.json 相同的 Git 提交。
