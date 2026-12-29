# Linux 部署、备份与恢复

本版面向小组自托管。支持 Linux x86-64、Python 3.13、Node.js 22.18 及 npm 10 或兼容版本。使用支持带条件的 depends_on 和 env_file.format 的 Docker Compose 插件。开发期使用 Docker Desktop 的 Linux 虚拟机进行本地验收。正式服务器上的 DNS、证书签发、出网和隔离条件需独立核实。

若使用 [预构建部署包](../deploy/OFFLINE.md)，请按包内 README 导入镜像并初始化配置，跳过本页的源码构建步骤。此包只包含 Web 和反向代理两个成品服务镜像，隔离执行节点需要独立部署。发布前查看 [安全复核与后续事项](SECURITY.md)。

## 1. 规划边界

- **业务机**可从 2 核、4 GiB 内存、20 GiB 可用 SSD 起步。SQLite 数据目录使用本机持久化文件系统，不能多机共享同一个文件。预留备份与导入时的额外空间。图片存入数据库。每次保存记录可恢复的多文件快照，使用大文件频繁保存时增长较快。监测磁盘、备份耗时、任务队列与峰值内存。
- **隔离机**独占一台 Linux 主机或虚拟机。建议起点为 4 核、6 GiB 和 20 GiB 磁盘，详见 [隔离节点手册](RUNNER.md)。不要把 Docker 套接字、模型密钥或站点数据交给编译/执行容器。Caddy、Web、worker 均没有 Docker 套接字。
- **公网**只开放反向代理 TCP 80、443。域名解析到业务机，防火墙仅允许业务机访问隔离机的 9443、9444。模型出口只放行已经核准的服务商。不要公开 Web 8000、数据库、管理器或执行端口。
- **开发和验收**必须使用不同数据库、密钥、项目名、任务网段和证书。本机演练用本机 CA，未将其加入系统信任库。证书私钥和数据库备份必须单独加密保管。

## 2. 准备可复现发布包

在可信构建机从干净检出开始。下列命令以 Linux shell 为例，域名替换为实际站点。不要把域名写成带路径的 URL。首次准备过程中会下载已锁定的 npm 依赖、Linux wheel 及 Caddy 官方二进制。Node 只在构建期使用。

```sh
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python deploy/prepare.py --init study.example.org
python -X utf8 -m curriculum
docker compose config --quiet
docker compose build migrate proxy
```

`--init` 只用于新站安装，生成随机 CB_SECRET_KEY 和权限受限的 .env，拒绝覆盖已存在文件。后续升级用 `python deploy/prepare.py`。仅初始化配置可使用 `--config-only`。若已下载依赖且已构建前端，可运行 `python deploy/prepare.py --offline --skip-web`。准备脚本按 [Linux 锁](../deploy/linux-amd64.lock) 验证 wheel，核对 Caddy v2.11.9 官方发布包 SHA-256，只复制白名单文件至 .cache/release。构建上下文不包含用户库、密钥、测试代码或其他仓库。不得在发布产物中包含本机验收数据。

[Compose 文件](../compose.yaml) 设置了构建阶段的 network: none。Docker 引擎仍可能尝试解析基础镜像元数据。可在联网的构建机按 Dockerfile 内固定摘要取得 python:3.13-slim-trixie 的 amd64 镜像，核验 docker image inspect 中的 RepoDigests 与架构，再给它加专用本地标签并在 .env 指定 CB_BASE_IMAGE。只有摘要匹配时才能复用，禁止借此引入未核验的源。也可在可信机上构建完两个成品镜像后，用受控制品库或经完整性核对的 docker save/load 离线传输。业务机保留 compose.yaml 并指定同样的 CB_IMAGE 和 CB_PROXY_IMAGE，用 `--no-build --pull never` 启动。可用 git commit ID 作发布标签，保留上一版本成品镜像。

[域名与运行环境模板](../.env.example) 中各项如下。

| 字段 | 用途 |
| --- | --- |
| CB_DOMAIN | 公开的单个域名。证书与 Django 主机校验共同使用 |
| CB_SECRET_KEY | 只在可信服务进程使用，至少 50 个高熵字符。长期保管，恢复站点时需要原值 |
| CB_BIND / CB_HTTP_PORT / CB_HTTPS_PORT | 代理监听地址和宿主端口。开发演练用 127.0.0.1、18480、18443，同时设置 CB_PORT_SUFFIX=:18443 |
| CB_IDLE_SECONDS | 默认空闲 14400 秒，绝对期限 30 天 |
| CB_MODELS_FILE | 默认 .env.models，仅 Web 容器读取。按 [AI 配置](AI.md) 设置每个服务商的引用与密钥 |
| CB_RUNNER_IP / CB_RUNNER_CLIENT_DIR | 未配置时拒绝执行。配置后为独立隔离 VM 的内网 IP 及 Web 机客户端证书目录，挂入容器只读路径 /etc/codebench/client |
| CB_RUNNER_PORT / CB_MANAGER_PORT | 隔离执行与部署管理端口，默认 9443 和 9444 |
| CB_HSTS_SUBDOMAINS / CB_HSTS_PRELOAD | 默认均为 0。仅当自己控制各子域并确认长期 HTTPS、确实计划预加载时启用 |

Web 以 UID/GID 10001 运行。给该服务用户授予客户端证书目录读取权，私钥不要放宽到全局可读。未接运行器时可创建空的 .private/runner-client 目录。Compose 的 site、certificates、backups 使用独立命名卷。保留相同项目名才能重用相应卷。

## 3. 初始化站点和邀请

在配置文件、DNS 和防火墙就绪后执行。首次初始化管理员时，命令会安全提示输入两遍密码。避免在参数或日志传入密码。

```sh
docker compose run --rm --no-deps migrate
docker compose run --rm --no-deps maintenance initadmin 管理员
docker compose up -d --no-build --pull never --wait
docker compose ps
curl --fail --silent --show-error https://study.example.org/healthz
docker compose run --rm --no-deps maintenance check --deploy
```

可使用受信密钥管理器向 `initadmin 管理员 --password-stdin` 标准输入传入一行密码。脚本环境可为 compose run 加 -T。该途径不在环境变量或进程参数中传密码。已有用户的数据库会拒绝重复初始化。管理员在「管理中心」发限时邀请，成员无需邮箱。停用账号会撤销设备会话和在途模型调用。

默认生产配置强制 HTTPS，Cookie 具有 Secure、HttpOnly 会话保护和 SameSite，写操作检查 CSRF。反向代理替换 X-Real-IP 和 X-Forwarded-Proto，不能让外部用户直接访问 Web 服务。默认仅给本站域名启用一年 HSTS，未自行把其他子域一起纳入。Django 的部署检查会因此报告 security.W005 和 security.W021，不能为消除提示而盲目开启。Caddy 配置见 [Caddyfile](../deploy/Caddyfile)，采用单独的 128 MiB 归档上限、40 MiB 普通请求上限、禁用流缓冲。仅静态资源压缩，不记录请求体和访问凭证。Gunicorn 使用 2 个工作进程，每个 6 个线程，避免少量模型长响应阻碍停止和撤权请求。提高模型并发前需按实测给普通接口留有余量。

## 4. 启用执行与教学

先按 [节点部署与自检](RUNNER.md) 建立专用 VM。客户端和服务端证书分别存放，CB_RUNNER_IP 对应服务端证书 IP SAN。填写 .env，重建 Web 配置并启用 worker。检查管理中心的语言页和一组实际编译任务。

```sh
docker compose --profile runner up -d --no-build --pull never --wait
docker compose --profile runner ps
```

不要在未连接节点时启用该 profile。worker 是独立调度进程，与 Web 共用数据库，不持有模型密钥。站点健康检查只证明 Web 和数据库可用，实际运行环境以账号登录后的运行状态为准。对接 [AI](AI.md) 时先准备 .env.models，限制文件权限，重建 Web 容器使变更生效，再在管理中心启用并测试服务商、模型与成员授权。

## 生成交付包

完整源码仓库可在本机打包已构建且经过验证的 Web 与代理镜像。镜像标签须与 web/package.json 中的版本一致，不得导出容器快照、用户数据卷、TLS 证书或 .env。下面以 0.2.0-rc.2 为例，生成的 ZIP 包和独立校验文件位于 releases/。发布工具还会校验两张镜像的架构、用户和敏感环境变量，并逐文件回读核对摘要。

```sh
docker image save --output .cache/codebench-rc2-images.tar codebench-web:0.2.0-rc.2 codebench-proxy:0.2.0-rc.2
python deploy/bundle.py .cache/codebench-rc2-images.tar
```

若当前构建使用 :local 标签，先分别核对对应镜像 ID、测试与构建记录，再为其添加独立版本标签。前端依赖的许可保存在发布静态资源 THIRD_PARTY_NOTICES.txt，Caddy 的许可在代理镜像和交付包中各一份。

仅在一次性 localhost 测试项目运行成品核验。先用 `deploy/test_release.py` 写入测试资料和手算，再用 `deploy/verify_browser.cjs` 通过已核验的临时证书访问发行版，完成标记和推演测试。最后重启项目，用 `deploy/test_release.py --read-back` 读回手算、代码、附件、课程标记和复盘。如果演练从 rc.1 升级，首次写入可在旧版本完成，浏览器验收和回读在新版执行。勿将这些检查指向已有用户的站点。

## 5. 一致备份

```sh
docker compose run --rm --no-deps maintenance backup_site /var/backups/codebench
```

命令使用 [SQLite 在线备份 API](https://www.sqlite.org/backup.html)，只清理备份副本中的活跃会话、一次性凭证和心跳，并将未结束的运行、AI 请求记为中断。实际账号、密码哈希、邀请后的个人数据、历史版本、私有题面、附件、对话和记忆均有保留。每次新建带 UTC 日期与随机后缀的目录。清单包含 SHA-256、文件大小、关键表计数，另执行数据库完整性与外键检查。备份包含隐私数据，摘要不能证明文件出自可信来源。必须从可信渠道加密保存到异机，定期实际恢复。不要只备份同机命名卷。另备份原站密钥与配置，切勿把它们随数据包公开。

把输出目录中的命名部分替换到以下示例。用短生命周期维护容器从命名卷导出副本，宿主目标目录须为新目录且权限仅维护者可读。

```sh
umask 077
mkdir -m 700 ./offsite-copy
docker compose run --rm --no-deps -T --entrypoint tar maintenance -C /var/backups/codebench -cf - codebench-BACKUP_ID > ./offsite-copy/backup.tar
```

个人 JSON 归档仅用于个人资料迁移，不能替代整站备份。见 [归档说明](ARCHIVE.md)。

## 6. 恢复演练与上线切换

只在隔离环境处理可信备份。先验证，再恢复到新目录。用兼容版本读取，最后升级和迁移。

```sh
docker compose run --rm --no-deps maintenance restore_site /var/backups/codebench/codebench-BACKUP_ID --verify-only
docker compose run --rm --no-deps maintenance restore_site /var/backups/codebench/codebench-BACKUP_ID --to /var/backups/codebench/restored
docker compose run --rm --no-deps -e CB_DATA=/var/backups/codebench/restored maintenance migrate --noinput
```

要替换站点，在维护窗口停止原站，另建具有独立 site 卷的 Compose 项目和安全的 .env，使用原 CB_SECRET_KEY。将已核验的 site.sqlite3 与 manifest.json 放在新项目的受限备份卷内，首次迁移前调用 `restore_site /var/backups/codebench/codebench-BACKUP_ID --to /var/lib/codebench`。命令拒绝覆盖已有站点文件。再调用迁移、启动、检查登录和草稿、插图、复盘、成长、隔离自测与 AI 授权。核对完再切换域名或端口。原库应离线保留，回滚时切回原镜像与对应备份。不要对新架构数据库直接降级代码。禁止使用 down -v 作为升级步骤。

每次升级前备份，记录 Git 哈希、镜像标签、内容摘要和配置版本。停止接收新任务，待 worker 空闲后停止，先在恢复副本检验新迁移与核心流程，再在维护窗口执行正式切换。运行 `python manage.py clearsessions` 可清理数据库过期会话。监测队列、调用失败率、磁盘、CPU、内存和剩余证书寿命。生产部署前重新核对 [Django 发布清单](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/) 和 [Caddy 反代配置](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy)。
