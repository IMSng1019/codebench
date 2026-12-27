# 运行器接口契约

这是前后端协作约定。实现和实测状态单列在 [RUNNER.md](RUNNER.md)。所有路径挂在 `/api/runs/`，JSON 请求使用当前站内会话，写操作必须带 CSRF。所有 UUID 都传含连字符的小写字符串。任何操作都不会联系 OJ。

## 数据

工作区快照来自 `core.models.Snapshot`，包含 `id,user,workspace,version,language,files,targets,cases,created_at`。文件是相对路径到 UTF-8 文本的映射。运行目标包含完整编译单元和头文件闭包，示意如下。

```json
{"id":"main","role":"main","language":"cpp17","entry":"main.cpp","sources":["main.cpp","common.hpp"]}
```

- 语言 ID 为 `cpp17`、`cpp20`、`python3`，角色有 `main`、`brute`、`generator`、`validator`、`checker`、`property`、`interactor`。多个目标各自编译，每个目标只收到声明的文件。C++ 可有多个翻译单元，主解导出只允许一个翻译单元。
- 用例为 `{name,input,expected?,group?,points?}`。省略 `expected` 或传 `null` 表示没有预期，空串表示期望无输出。若提供分组和整数分值，同组各行分值必须一致，组内预测均通过才得分。
- 比较器 `{mode}` 支持 `strict`（仅统一换行）、`lines`（再去行尾水平空白）、`tokens`（默认）、`float`（含 `abs` 和 `rel`，相对误差相对预期值）、`checker`（独立程序）。课程测试固定使用站内数据与比较规则。
- 构建 `build` 为 `release`、`debug`、`asan`、`ubsan`。所有性能数据用 release 构建。任何字段都不接受 shell、镜像、编译器路径、额外参数或 URL。

## 接口

| 方法与路径 | 请求和响应 |
| --- | --- |
| GET `status` | `{available,reason,languages}`。语言列表是可运行 ID 数组。离线可编辑 GNU++17，按钮显示禁用原因 |
| GET `admin` | 仅管理员。工具链来源、摘要、安装状态、进度、占用和可回滚版本 |
| POST `admin` | 仅管理员。传 `{language,action}`，动作限 `install`、`disable`、`enable`、`rollback`、`uninstall`，安装失败可重试 |
| GET `lesson` | 返回原创降温实验的单文件、分程序两条路径，含说明、目标、文件和示例 |
| POST `pairs` | `{files}`。返回配对用例，允许改配，`.ans` 优先于 `.out` |
| POST `bundle` | `{snapshot,target?}`。只预览主解单文件展开，返回 `{code,files}`，不会触发编译 |
| POST `start` | 提交下述运行请求，入队后返回任务摘要 |
| GET `list` | 按本人快照 `?snapshot=` 或题目 `?problem=` 获取任务摘要 `{runs}` |
| GET `<uuid>` | 任务摘要、配置、用例、编译信息、运行结果及差异 |
| POST `<uuid>/cancel` | 仅本人可取消，终止后不记成功证据 |
| POST `<uuid>/save` | 保存对拍差异为个人回归用例。须本人核对慢解并确认 |
| GET `regressions?problem=...` | 本人保存的反例，可一键重放 |
| GET 或 POST `templates` | 当前用户的模板自测单元。绑定快照、目标、边界用例和依赖 |
| POST `templates/<uuid>/verify` | 用选定快照重测并记录验证环境。仅更新对应单元 |

任务摘要含 `id,snapshot,version,mode,state,done,total,verdict,message,created`。状态有 `queued,compiling,running,cancelling,cancelled,finished,error`。结果通过 `result` 返回。用例通过记为 `PASS`，无预期单独记为 `NO_EXPECTED`，不计入通过数。其他状态含 `WA,CE,RE,TLE,MLE,OLE,TOOL_ERROR,ERROR`。自测结论与原站成绩完全分离。

## 运行请求

```json
{
  "snapshot":12,
  "mode":"cases",
  "target":"main",
  "build":"release",
  "cases":[{"name":"样例 1","input":"4 3\n3 -2 5 4\n2 4\n1 1\n2 2\n","expected":"7\n3\n-2\n"}],
  "compare":{"mode":"tokens"},
  "timeMs":2000,
  "budget":60
}
```

- `cases` 可选跑、全跑、重跑失败项。可用其他目标 ID 直接测试生成器等程序。`course` 只接收快照及主解，后端从题号取全部站内自测，通过时才提供课程证据。普通样例、回归、调试不充当课程检测。
- `stress` 指定 `brute,generator,validator` 的目标 ID 以及 `seed,rounds`。生成器从标准输入读非负种子并输出完整实例。校验器读该实例，合法返回 0，非法返回 1。慢解和快解独立读取相同输入。首个差异保存完整证据，不推断错误方。
- `compare` 对传入用例分别运行两份实现，`other` 指定第二个目标。`replay`、`shrink` 指定原始任务 `source`，回放保存的输入或用相同版本缩减。另有 `prepare` 在干净竞赛构建复测展开后的主解。
- `property` 只检验指定性质，`performance` 输出正常构建实测时间、可用时的峰值内存。`interactive` 用隔离选手与交互器，限流保存对话。受控模式的协议见运行指南。
- `checker` 角色的标准输入由一个三整数首行（原始输入、选手输出、参考输出的 UTF-8 字节长度）和紧随的三串原始数据组成。返回 0 并输出 `PASS` 或 `WA` 才识别。仅校验合法性但无法判断最优性时输出 `UNKNOWN`，不计通过。

## Django 约定

`runs.urls` 由主站挂载，`runs.services.languages()` 返回可编辑语言 ID 列表。`runs.services.export_data(user)` 输出可序列化的反例、模板数据，`runs.services.import_data(user,data,preview=True)` 可预览合并。恢复的数据永不直接形成新运行证据或经验奖励。授权与成绩桥接仅通过 `core.policy.guard_run`、`record_result`、`record_regression`。
