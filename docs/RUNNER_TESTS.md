# 隔离自测验收与源码对照

记录日期为 2026-12-28（上海）。以下是开发期实测，不代表已经部署到正式服务器。

## 实际检查

| 层次 | 本次结果 | 验证路径 |
|---|---|---|
| 数据协议与权限 | 36 项通过 | `python manage.py test runs.tests.test_api.RunAPI runs.tests.test_api.ConcurrentRunAPI runner.tests.test_units --noinput`，包括账号隔离、角色、课程证据、关闭执行、限额、导入、比较和缓存 |
| 隔离容器 | 23 项通过，114.896 秒 | [test_node.py](../runner/tests/test_node.py)。Windows 控制端连接本机 Linux Docker 虚拟机，Engine 29.7.2、cgroup v2、内置 seccomp。实际使用 GCC 15.3.0 和 Python 3.13.18 |
| Django 到容器 | 7 项通过，69.898 秒 | [test_api.py](../runs/tests/test_api.py) 的 LivePrivateTransport。真实 mTLS、独立临时库、固定 Docker 目标，不包含模型或 OJ 请求 |
| 前端 | 面板逻辑 7 项通过，TypeScript 检查通过 | [logic.test.ts](../web/src/runs/logic.test.ts) 与 [generation.test.ts](../web/src/runs/generation.test.ts) |
| 浏览器 | 专属 4 项通过，49.2 秒 | [runner.spec.ts](../web/tests/runner.spec.ts)。无头 Edge、临时 Django 实例和真实节点，断点暂停、单步、继续、文件批量配对、模板自测、干净重编、过期状态、打印布局、390×844 窄屏、20 万规模和函数交互、多解检查 |
| 部署前检查 | 暂存节点通过 | `python -m runner.preflight` 编译并执行两组检查。程序验证非特权身份、只读根、禁止创建套接字、看不到控制套接字、编译源与另一个运行留下的文件 |

### 可复现命令

先读 [隔离部署指南](RUNNER.md)。软件自身测试用例与选手运行代码是不同入口。没有明确开启隔离验收开关时，对应集成测试会标为 skipped，不能算成通过。

在业务端项目根目录运行普通测试与前端检查。

```sh
python3.13 manage.py test runs.tests.test_api.RunAPI runs.tests.test_api.ConcurrentRunAPI runner.tests.test_units --noinput
ruff check runner runs
ruff format --check runner runs
cd web
npm run check
npm test -- src/runs
```

在**与线上服务完全分开的暂存 Linux 节点**执行下列命令。配置节点环境和证书，指定独立的空 `CODEBENCH_NODE_DIR`。切勿对生产注册表运行安装/回滚验收。

```sh
python3.13 -m runner.preflight --install-default
python3.13 -m runner.manager install cpp20
python3.13 -m runner.manager install python3
CB_SANDBOX_TESTS=1 python3.13 -m unittest runner.tests.test_node -v
```

常规全新环境不运行第 14 项回滚和第 23 项跨注册表回收实验。若要复验回滚，在名为 `runner-stage` 的专用暂存目录中先部署上一可信版本的节点入口，再安装当前版本的 GNU++17，保留两份经自检的不同镜像。将上面的最后一行增加 `CB_STAGING_ROLLBACK=1`。测试会创建**一次性临时注册表副本**，只在副本中切到旧镜像，重新做真实自检，最后断言原暂存注册表未发生变化。第 23 项同时创建两份一次性目录，为 Linux 容器镜像添加彼此独立的归属标记。验证只回收第一份测试目录刚创建的专属标签后，第二份仍可执行 Python 再回收。没有在业务主注册表上做回滚破坏测试。

在配置了私有 mTLS 地址和客户端证书的测试业务环境中执行以下命令。该 Django 验证使用测试数据库，不导入个人帐号。不要与生产服务共用安装操作。

```sh
CB_RUNNER_INTEGRATION=1 python3.13 manage.py test runs.tests.test_api.LivePrivateTransport --noinput
```

仅当独立测试节点完全没有其他用户或执行中任务时，增加 `CB_TEST_INSTALL=1`。这个测试通过管理员 API 安装并实际运行 GNU++20 与 Python 3，验证禁用后拒绝执行，在结束时恢复本轮测试前的启用状态并卸载本轮新安装的条目。下载失败的原子性另用可控失败注入单测覆盖；真实环境未破坏下载源。已缓存的基础镜像可复用。

在已构建的 Web 目录做浏览器验证。临时测试服务仅连接 127.0.0.1 上受双向证书保护的本地专用节点，业务库和用户凭据每轮重新创建。需要已安装 Playwright 所选的浏览器。

```sh
npm run build
CB_E2E_RUNNER=1 npm run e2e -- tests/runner.spec.ts --output test-results-runner
```

## 选手功能与参考实现核对

阅读了 [xcpc-workstation 的指定版本](https://github.com/lihaoze123/xcpc-workstation/tree/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2) 中 `crates/xcpc-judge/src` 的相关路径、内联测试和多角色集成测试。此表的行号对应该版本。本站独立实现，未复制 Rust 源码、题面、判题器或第三方评测逻辑。其他参考项目见 [REFERENCES.md](REFERENCES.md)。

| 参考位置 | 本站实现与证据 | 差异与边界 |
|---|---|---|
| [practice.rs 第 56–302 行](https://github.com/lihaoze123/xcpc-workstation/blob/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2/crates/xcpc-judge/src/practice.rs#L56-L302) 的编译参数、样例与报告 | `runner/protocol.py`、`runner/sandbox.py`、`runs/dispatcher.py`。节点 01、02、07、15 验证 CE、RE、TLE、MLE、OLE、诊断与无预期输出 | 固定 GNU++17 默认。未开放自定义编译器、任意参数、宿主 shell 或 Windows 链接选项 |
| [practice.rs 第 418–584、1497–1591 行](https://github.com/lihaoze123/xcpc-workstation/blob/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2/crates/xcpc-judge/src/practice.rs#L418-L584) 的内容缓存和本地头文件 | `sandbox.digest` 与 `BuildCache`。节点 06 真实验证头文件修改强制重编。单测覆盖所有者、镜像、构建、内容和过期 | 用户私有内存缓存，不在 Web 生成二进制。未启用预编译头，避免跨账号共享私有内容 |
| [practice.rs 第 585–902 行](https://github.com/lihaoze123/xcpc-workstation/blob/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2/crates/xcpc-judge/src/practice.rs#L585-L902) 的自然排序、答案优先级和进度 | `paired_cases`、`Execution.samples`、`Cases.tsx`。浏览器验证 2、10 的顺序和 .ans 优先；节点 02、19 验证无预期计数与整组计分 | 无预期只记运行，不参与通过数。小规模部署每任务串行用例，账号与节点双重并发限制 |
| [practice.rs 第 903–1180 行及测试 2174 行起](https://github.com/lihaoze123/xcpc-workstation/blob/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2/crates/xcpc-judge/src/practice.rs#L903-L1180) 的三程序对拍、种子与反例 | `execution.py`、`reduction.py`、`lesson.py`。节点 03、04、06、10、16、17 实测原错误 19956 次中差 4647 次，修正后 0，混合语言、合法缩减、新旧重放和工具错误均有独立断言 | 标准输入传种子。输入校验器必需。用户需手算或核对慢解后确认回归。缩减只保留同类失败，不承诺全局最小 |
| [practice.rs 第 1182–1352 行](https://github.com/lihaoze123/xcpc-workstation/blob/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2/crates/xcpc-judge/src/practice.rs#L1182-L1352) 的行差异与大输出限制 | `comparison.difference`、`Results.tsx`，首个有效差异含行列、片段、空白与截断标记。节点 15 及单测覆盖 UTF-8 异常、空行、严格、行尾、token 和浮点容差 | 使用并排视图与线性首差定位，避免对大文本计算二次空间的完整 LCS |
| [practice_bundle.rs](https://github.com/lihaoze123/xcpc-workstation/blob/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2/crates/xcpc-judge/src/practice_bundle.rs) 的依赖精简与重编 | `runner/bundle.py`、`runs.services._expand`。服务实测 02 与浏览器测试确认展开、排除无关私有文件并独立重编 | 拒绝歧义、循环、条件宏中的本地包含和多翻译单元。不会失败后展开全部文件。Python 只导出单文件主解 |
| [snippet_verify.rs 第 103–205、425–735 行](https://github.com/lihaoze123/xcpc-workstation/blob/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2/crates/xcpc-judge/src/snippet_verify.rs#L425-L735) 的编译身份、传递依赖与失效；测试 1973、2459、2576 行起 | `Template`、`runs.views._template`、`Library.tsx`。测试验证依赖变动、环境、跨用户、导入未验证和重测。浏览器已在真实容器执行模板并修改后确认过期 | 可独立重测受影响单元，未接远程 Library Checker 数据，不支持引用其他账号的模板 |
| [functional_grader.rs](https://github.com/lihaoze123/xcpc-workstation/blob/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2/crates/xcpc-judge/tests/functional_grader.rs)、[phase_3c.rs](https://github.com/lihaoze123/xcpc-workstation/blob/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2/crates/xcpc-judge/tests/phase_3c.rs) 的交互、函数式接口与回放 | `interactive.py` 的两个独立容器和固定 C++ 函数适配器。节点 05、13、18、19 涵盖正常通信、查询次数、缓冲、阻塞、错误协议与分组 | 支持有界的选手先问、逐行答复和固定 solve/ask 接口。未开放任意判题脚本或生成式协议 |
| [实践构建诊断](https://github.com/lihaoze123/xcpc-workstation/blob/1a8ab0bed3a28ca4e5aa60c86ed7d2d570c5f5f2/crates/xcpc-judge/src/practice.rs#L656-L900) 与手册第 7 节 | `image/trace.cpp`、`image/observe.cpp`、`image/observe.py`、`observation.py`。节点 07、11、12 和浏览器实测断点、一步、继续、栈、日志、ASan 和 UBSan | C++ 使用基本块或显式断点，Python 为主线程行事件。没有宿主任意调试命令、附加他人进程或任意表达式求值 |

## 审查与修复记录

- 在已缓存的镜像上，直接使用原站带摘要的 FROM 时，BuildKit 的 load metadata 与 resolve 曾各耗时 42.1 秒。改为先核验官方摘要、映射到本地别名、拒绝覆盖同名异物并核对镜像根层后，这两项约为 0.0 秒，缓存构建 1.159 秒。含真实自检的独立安装曾测得 GNU++17 14.10 秒、GNU++20 7.37 秒、Python 3 5.51 秒。这些时间依赖此机缓存和系统负载，不能据此推断网络下载速度。
- 原先 2 MiB 输入和 256 KiB 输出无法覆盖借还记录的最大规模。现已按角色分级限流，同时保留总时限、内存、队列、报告和每日容量上限。节点 20、21 和 Django 07 验证 n=q=200000，固定输入 5,200,014 字节，输出 200,000 行共 3,400,000 字节未截断。一次真实进程记录为 208 ms、5,076 KiB，含编译和整批调度 1,541 ms。等值序列单独验证了生成、独立校验及两种求和方法。普通小输入输出 400,000 字节仍判 OLE。
- 一次并行验收中发现，旧管理器回收未被本注册表引用的镜像时，可能影响同一引擎中另一份测试注册表。现按注册表绑定独占标签，回收前复核归属、镜像 ID 和入口指纹，保留无法证明归属的旧缓存。第 23 项已真实验证跨注册表互不影响。另将 MLE 测试夹具的时限放到 5 秒，避免在高负载下先触发 TLE。正常用例的时限设置不变。
- 第 22 项确认重放时自定义检查器与浮点容差保持一致。第 21 项还覆盖手动单跑大生成器。两条内网监听均已验证未提供客户端证书时无法取得响应，正确证书可读取状态。
- 反例和模板按每页 16 条读取摘要，按授权单独加载源码和样例。五线程同请求去重和并发队列测试均已通过。

- 把实验菜单与实际教学源码分离，只有选择实验才会请求副本并按同一来源记帮助。独立检测禁止读取历史工作区与运行材料，服务端隐藏站内检测输入、期望和差异。
- 限制跨角色入口，校验编译与运行环境，不接受用户指定 URL、镜像、命令、参数或路径前缀。对不可信编译器诊断使用有界扫描，只跳到当前目标已有文件。
- 按账号对请求内容去重。队列中申请时预留时长和记录容量，完成后按实释放。取消、撤权、跨比赛和不完整报告都不产生课程成绩。断点指令仅接受本人当前仍有效的编号。
- 对练习自测保留无预期和空预期的区别，检查器异常、非法输入和慢解超时独立报告。自测与原站成绩分开。保留差异后需重现原错误并验证修正版，重复重放不会重复发奖。
- 归档中的反例、原始输入、快慢解输出与模板环境只能作为个人只读历史。导入不会建立可信 Run 或经验事件。

## 仍需目标环境确认

目标 Linux 主机的 rootless 委派与系统单元、生产防火墙、真实远程私网证书轮换、磁盘容量与备份回滚尚需在正式服务器具备后验收。执行隔离只针对本站专用节点，不能把本机通过结果视作对所有宿主或容器运行时的安全保证。
