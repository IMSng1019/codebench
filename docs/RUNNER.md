# CodeBench 隔离自测节点

这里的编译和运行只在站长控制的 Linux 专用节点或虚拟机内进行。没有 Node 地址、双向证书、有效调度心跳、通过自检的语言包或必要隔离条件时，站点拒绝执行并保留编辑与导出。没有远程 OJ 判题、宿主进程执行或浏览器中执行选手代码的备用路径。

## 边界与数据流

| 角色 | 位置 | 可接触的数据 |
| --- | --- | --- |
| Django Web | 业务主机 | 本人的会话、题面和快照，鉴权后入队。管理员只能控制固定语言包动作 |
| `manage.py runworker` | 与 Web 同一数据库的独立进程 | 已固定的任务、允许的目标文件和输入，重验归属与比赛策略，经 mTLS 派发 |
| `python -m runner.service` | 隔离 VM 的内网端口 9443 | 匿名所有者标识、执行包和有界结果，禁止网络转发及下载。结果由受信调度器取回，短租期后自动清理 |
| `python -m runner.service --manager` | 隔离 VM 的独立管理进程，内网端口 9444 | 只接收语言 ID 和五种管理动作，不接触站内源码或业务数据库 |
| 任务容器 | 隔离 VM 内，每角色、编译和每组运行独立创建 | 仅当前目标的显式依赖，或其二进制和本组标准输入。检查器和交互器各有独立容器 |

任务禁用网络与 IPC，共用镜像只读，运行用户和组均为 65534，移除全部能力并禁止提权。除 Docker 默认 seccomp 外，子进程额外拒绝创建套接字、切换命名空间、ptrace 等。容器入口在处理源文件前检查 UID、能力、PID、seccomp、网络命名空间、只读根、tmpfs、cgroup v2、rlimit 和 CPU 上限。用户程序没有宿主目录挂载、容器管理套接字、站点密钥、模型凭据或终端。工具链只接收固定参数和明确的相对路径，所有内容通过限量管道传入，产物仅作为字节在另一沙箱使用。

隔离服务器进程需要操作本机容器引擎，属于可信管理边界。按 [OWASP 容器安全建议](https://cheatsheetseries.owasp.org/cheatsheets/Docker_Security_Cheat_Sheet.html)、[Docker seccomp](https://docs.docker.com/engine/security/seccomp/) 与 [Docker 资源限制](https://docs.docker.com/engine/containers/resource_constraints/) 配置，保持 VM 内核与运行时安全升级。优先采用 [Docker rootless](https://docs.docker.com/engine/security/rootless/) 并确认 cgroup v2 已向独立服务用户委派 CPU、内存与进程数控制。禁用容器引擎的未认证 TCP 监听。不要把业务应用、其他服务、个人文件、开发仓库或模型服务放到此 VM。节点标记只表达部署者确认，无法由程序证明物理主机确实专用。

## Linux 自托管步骤

推荐使用 4 个虚拟 CPU、6 GiB 内存、20 GiB 独立磁盘作为小规模起点，按并发、镜像缓存和运行数据实测调整。当前固定镜像平台为 linux/amd64。控制程序使用 Python 3.13 标准库，不需要 Django。先备好内网与独立服务用户，不开放两个节点端口给浏览器或公网。

下文示例中 Web 主机为 10.20.0.11，隔离节点为 10.20.0.12，服务用户为 cb-node，UID 为 1001。请用实际内网地址、Python 路径与 UID 替换。跨主机使用私有 IPv4 直连。若容器化部署 Web，允许列表应填写隔离服务实际看到的已授权出口地址。禁止把业务数据库或密钥卷共享到节点。

### 1. 签发一对专用证书

在受信管理机的项目根目录，用 OpenSSL 3 和 Python 3.13 执行以下命令。目录必须尚不存在。

```sh
python3.13 -m runner.pki --out /secure/codebench-tls-1 --ip 10.20.0.12 --days 90
```

将 server 目录安全安装到节点的 `/etc/codebench-node/server`，让服务用户能读取。将 client 目录安全安装到 Web 与调度进程的 `/etc/codebench/client`。每一侧只需自己的目录，含 ca.pem、端证书与对应私钥。私钥应由服务用户独占读取。临时 CA 签名密钥在签发结束时由程序清理。当前协议要求 TLS 1.3、IP SAN 校验、受信客户端证书及 codebench-dispatcher 身份。到期前在新目录签发，先等任务结束，在维护窗口协调切换两侧并重启。不要提交或打印证书和密钥。

### 2. 安装控制服务

仅将项目的 `runner/` 目录部署到 `/opt/codebench-node/runner`，源码归管理员所有，服务用户只读。使用专用 Linux VM、启用 seccomp 的 Linux Docker Engine、cgroup v2 和本地 Docker CLI。为服务账户准备空的 `/var/lib/codebench-node`，权限 0700。把 [节点环境示例](../runner/deploy/node.env.example) 安装至 `/etc/codebench-node/node.env` 并改为真实配置。

- `CODEBENCH_NODE=isolated-linux-vm` 仅在已隔离、无业务数据的专用环境声明。若设置错误，不能依靠此标记提供隔离。
- `CODEBENCH_NODE_DIR` 指向绝对路径，存储原子替换的 registry.json 和匿名容器客户端目录。运行节点不使用用户 Docker 凭据或代理配置。
- `CODEBENCH_NODE_TLS` 指向独立服务端证书目录。
- `CODEBENCH_NODE_IP` 与 `CODEBENCH_CLIENT_IPS` 限制监听与来源，多个来源用英文逗号分隔。节点防火墙也应只准受信 Web 主机和派发进程访问。
- `CODEBENCH_ENGINE_SOCKET=unix:///run/user/1001/docker.sock` 指向专用服务用户的本机引擎。仅接受固定结构的本地套接字，不能传远程 Docker URL。
- `CB_RUNNER_PORT` 与 `CB_MANAGER_PORT` 默认分别为 9443 与 9444。普通任务禁止拉取镜像。只有管理员显式安装时管理服务才可由本地引擎从受信源获取固定镜像。

以 cb-node 用户运行下列启动前检查。请勿加载 Web 的环境文件。初次安装需要 Docker 引擎可读取固定镜像。已存在且已验证的同一摘要可以离线使用。

```sh
cd /opt/codebench-node
set -a
. /etc/codebench-node/node.env
set +a
python3.13 -m runner.preflight --install-default
python3.13 -m runner.manager status
```

第一条检查在空注册表安装 GNU++17，逐项核实隔离，再分别在全新容器中编译并运行两组固定的权限、网络和重置实验。以后重启可省略 `--install-default`。如果命令失败，请勿启用执行接口或移除安全检查。身份、网络、seccomp、配额、架构和镜像摘要都需核对。仅测试某个功能失败时，该诊断不会被标记为可用。

安装器按固定官方仓库与摘要查询本机镜像，缺失时才拉取。核对 RepoDigests 后为该内容建立带完整摘要的本机别名，再核验别名的镜像 ID。遇到同名不同内容直接拒绝。构建只使用本机 Docker 引擎的默认 builder、`--pull=false` 和 `--network=none`，并核对派生镜像的根层前缀、上下文指纹和入口配置。这样已缓存的包不必等待远端 FROM 元数据解析。基础镜像属于受信缓存，不参与卸载回收。每个专用注册表具有独立镜像标签与归属标记。切换或卸载时，管理器必须同时匹配当前注册表归属、镜像 ID 与入口指纹，且没有其他活动版本或可回滚版本引用，才会移除对应的单个标签。旧版缺少归属标签的缓存或从其他节点复制的缓存不自动回收，避免误删共享资源。

可在两个独立终端分别运行以下命令，或者使用 [运行服务单元](../runner/deploy/codebench-runner.service) 和 [管理单元](../runner/deploy/codebench-manager.service)。示例系统单元要求系统已创建专用账号和文件目录。若采用 rootless，请确保专用用户的 Docker 服务可在机器启动后独立运行。

```sh
python3.13 -m runner.service
python3.13 -m runner.service --manager
```

使用 systemd 时，以管理员身份安装并启用单元。

```sh
cd /opt/codebench-node
sudo install -m 0644 runner/deploy/codebench-runner.service /etc/systemd/system/
sudo install -m 0644 runner/deploy/codebench-manager.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now codebench-runner.service codebench-manager.service
sudo systemctl status codebench-runner.service codebench-manager.service
```

### 3. 配置业务主机

将 [Web 环境示例](../runner/deploy/web.env.example) 中的变量同时提供给 Django Web 与 runworker。**不要**将 `CODEBENCH_NODE`、Docker 套接字、服务端证书或镜像管理权限给 Web。仅将客户端证书目录只读挂到需要调用私有服务的业务进程。使用同一 Web 数据目录、数据库和站点 SECRET_KEY，执行迁移后启动一个常驻派发器。

```sh
python3.13 manage.py migrate --noinput
python3.13 manage.py runworker
```

未配置时可以不启动 runworker。该进程每隔约 4 秒刷新语言环境，心跳超过 16 秒后前端禁用运行。管理员进入“语言与运行环境”，查看来源、固定摘要、自检结果和进度，勾选 GNU++20 或 Python 3，等待完成。使用常规账号打开站内题，保存并运行样例，再运行整套站内检测。普通账号无权启用新环境。样例状态与原站成绩完全分开。

### 4. 停止、升级与回滚

1. 先停止接收新请求，等待已有任务结束。可从面板取消任务。派发器接收 SIGTERM 后会向节点申请取消在途任务。
2. 确认管理界面没有正在安装或校验的语言。停止 Web 端 runworker，再执行 `sudo systemctl stop codebench-runner.service codebench-manager.service`。手动运行时在命令行按 Ctrl+C，并确认原监听端口已释放。Windows 开发机若使用虚拟环境启动器，要核对实际 Python 子进程和监听 PID，程序使用独占端口防止新旧实例并存。断连的运行任务约 30 秒后被节点撤销，孤立容器还有入口总时限和带过期标记的专属清理。未完成任务不会自动重发。
3. 在节点上以服务账户执行 `docker container ls --all --filter label=app.codebench.task=v1` 核对任务已回收。只检查本项目的容器。不要对共享 Docker 环境执行清理命令。
4. 在停服窗口备份只含语言清单的 `registry.json`，并保留原控制程序版本。工作区、版本和结果在业务 DB 备份内。升级时替换整套 `runner/`，重新校验安装各语言，使用 preflight 验收。CLI 维护命令与管理进程不可同时写注册表。
5. 一个语言切换到不同有效镜像后会保留上一个版本。管理页面“回滚”先验证上一镜像存在并实际执行最小程序，成功后才切换。下载、摘要或测试失败会保留当前版本。禁用拒绝新工作，已启动任务保留原镜像。卸载会延后清理未被其他语言引用的派生镜像，不删除工作区、历史结果或基础层缓存。
6. 若恢复到旧机，请同步还原可信的镜像和对应控制程序，或重新运行固定版本安装。缺镜像时清单本身不能作为可用凭据。系统单元、私有 IP 路由、防火墙和证书须在目标 Linux 主机重新验收。

## 资源上限与结果语义

| 项目 | 默认上限 |
|---|---|
| 可执行目标 | 显式入口及最多 48 个源文件，单文件 512 KiB，单目标 2 MiB，不含测试数据 |
| 单个请求 | 64 组、每组输入 6 MiB、预期输出 4 MiB，测试数据总计 12 MiB，内网请求与报告各 24 MiB |
| 一次编译 | 1 CPU，25 秒，1024 MiB，二进制不超过 12 MiB |
| 一次执行 | 1 CPU，普通单组 100 至 5000 ms，默认 2000 ms，256 MiB，最多 32 个任务进程，普通输出 256 KiB，标准错误 128 KiB |
| 大规模自测 | 性能测试，或输入/期望大于 256 KiB 时，主解、慢解和对照目标可输出至 4 MiB。对拍生成器（含手工单跑）可产出 6 MiB。全站容量、账户、单任务和内存限制仍生效 |
| 文件系统 | 只读镜像，独立 `/work` 128 MiB、`/tmp` 96 MiB，禁止挂载业务目录与管理套接字 |
| 批次总量 | 一批默认 60 秒，范围 5 至 180 秒。对拍最多 500 轮，含编译、生成器、校验、慢解和检查器的总预算 |
| 并发与排队 | 单用户 1 项运行中，最多 3 项运行或等待。站点最多 16 项运行或等待，节点同时最多 2 项。每个任务的用例串行执行，交互器与选手独立运行 |
| 账户预算 | 按站点自然日，每人 300 个任务、3600 秒墙钟预算、运行报告与配置 128 MiB。先预留，完成后释放未使用部分。原始项目、附件与模板另按站点容量管理 |
| 缓存 | 仅本节点进程内，按获授权所有者、构建、工具链镜像、全部声明的源文件内容和有序依赖取键，最多 64 MiB，闲置约 15 分钟后淘汰 |

计时从隔离容器内进程启动开始，峰值内存采用 wait4 的 ru_maxrss（KiB）。压力测试使用竞赛构建。诊断与交互的等待时间不作为正式性能依据。输出限制针对原始流，长报告的界面摘要可提前截断。比较使用完整、未超限的文本。没有预期的行不计通过，空串则确实要求空输出。浮点模式按预期值计算相对误差，同时支持绝对误差，拒绝非有限数。分组用例整组全部通过才给分。生成器、慢解、输入校验器、检查器异常单独标记，不能作为主解 WA。

## 使用与回放

- **课程与样例**。工作台底栏切换样例、自定义、结果和高级。可复制并修改一组或全部样例，开启“保存后自动跑样”才会防抖运行最近已保存的题面样例。大量测试和对拍始终由用户主动触发。只有本次有效练习的整套站内检测可以写入学习证据。
- **降温实验**。点击“创建对拍”，选择双函数或多程序副本。单文件应打印 `19956 4647`，修正后打印 `19956 0`。多程序主解、慢解、生成器和校验器各自编译。种子 1 可复现差异。选择“区间查询”缩减，先手算预期，再确认保存。修改主解后选择“新旧版本重放”，系统复用原始比较规则、构建和原检查器版本，旧版必须确实重现同类错误，新版符合已核对预期才形成回归证据。修改历史记录或导入只读归档不会触发授分。
- **无标准答案**。内置性质包含排序计数、区间计数约束与等价变换、多组 A B A。自定义断言读取首行两个 UTF-8 字节数，紧随两段原始输入与实际输出，打印 PASS 或 WA。定制答案检查器的三个长度和示例见 [协议](RUNNER_API.md)。多解题需独立验证最优性，不能只检查下标合法。自写工具的语义由本人核对。
- **极限验证**。选择“高级 → 生成数据 → 借还记录极限预设”，确认生成后再点“运行这组”或切到“规模与性能”。该预设生成 20 万天和 20 万次查询，按区间长度计算已知答案。浏览器限制大文本预览长度，完整输出与摘要截断有不同标记。
- **交互与函数接口**。交互器先读秘密初始输入，选手每轮发送 `? 内容`，交互器回复一行，选手以 `! 内容` 结束。交互器退出码 0 表示确认，1 表示答案错误，2 是工具错误，3 是协议错误。函数模式固定为 C++ 的 `int solve()` 与 `int ask(int)`，通过专用适配器发送同样的消息。单行 2048 字节，最多 256 轮，最长 12 秒。若正常构建等待超时且预算充足，会单独重放一次关闭输出缓冲的诊断。只有对照试验确实成功通信才提示疑似未刷新，原程序不记通过。
- **调试**。选择“高级 → 断点与单步”，选择目标文件和行，留空则在首个可观察位置停下。动作限单步、继续到下一断点、执行至结束及停止。普通成员、管理员都只能对本人当前任务的有效暂停编号操作。GNU++ 观察点由 GCC 基本块插桩提供，同一块内连续语句可能合并。精确停在指定语句前可在花括号内用下列训练代码。会显示调试快照的源码、栈与已刷新的日志。Python 3 使用主线程逐行跟踪，限量展示普通标量。最多 16 个配置断点、30 次暂停，调试面板默认 120 秒，含等待。诊断不提供指令交互、宿主终端、任意表达式或 ptrace。
- **导出与模板**。主解展开只读取当前目标的本地依赖，拒绝条件包含、不明确路径和多个翻译单元。核对单文件后点击“干净构建复测”，在无旧产物的环境重编并运行。模板自测绑定目标、依赖与测试，变更后需重测，可打印清单。用户归档中的历史摘要是只读文字，不能恢复成已验证任务。

```cpp
#ifdef CODEBENCH_OBSERVE
std::cerr << "i=" << i << '\n';
CB_BREAK();
#endif
```

## 记录、审计与验证

- 配额、所属用户、快照引用、比较规则、环境与结果保存在 Django 数据库。审计仅记录任务状态、模式和受限操作名。模型、外站、题面和其他工作区无权直接成为运行目标。证书、源码、测试文本和输出不会被写入普通服务日志。
- 面向验收的命令、覆盖表和限制见 [RUNNER_TESTS.md](RUNNER_TESTS.md)。代码层的测试替身不属于真实用户程序执行。当前在本地 Linux VM 上进行的验证不能代替正式服务器、生产防火墙、备份恢复及 systemd 的上线演练。
- 受信输入和依赖见 [Docker Library GCC](https://hub.docker.com/_/gcc)、[Docker Library Python](https://hub.docker.com/_/python) 和 [软件供应链建议](https://cheatsheetseries.owasp.org/cheatsheets/Software_Supply_Chain_Security_Cheat_Sheet.html)。固定摘要在 [manager.py](../runner/manager.py)。GNU++ 协作式观察使用镜像内 Debian GCC 附带的 [libbacktrace](https://github.com/ianlancetaylor/libbacktrace) 读取当前进程源码位置，结合 [GCC 插桩选项](https://gcc.gnu.org/onlinedocs/gcc/Instrumentation-Options.html) 实现。镜像不随项目源码分发。请保留第三方软件自己的版权与许可声明。
