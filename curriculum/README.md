# CodeBench 的本地教材

`from curriculum import LESSONS, PROBLEMS, EXTERNAL, validate`

这是随发行包一起更新的只读资料。导入模块不写数据库、不访问网络。教材作者给每课及每题分配唯一永久 ID。更新正文提高 version，改名沿用 ID，题意或能力根本变化则新建 ID。用户进度按 ID 关联，推荐逻辑由学习服务单独维护。不要把这里的字典直接当成公开接口响应，更不要在请求中原地修改它们。

## 接口

LESSONS 与 PROBLEMS 分别是 `dict[str, Lesson]`、`dict[str, Problem]`。EXTERNAL 是 `list[External]`。值均可直接进行 JSON 序列化。validate() 返回错误列表，校验通过为空。除下列特别标出的字段，其余值均为字符串。

| 对象 | 字段 |
|---|---|
| Lesson | id, title, chapter, version: int, minutes: int, skills: string[], prerequisites: string[], source, scope, intro, recall, keywords: string[], prediction, predictionAnswer, steps: string[], proof, complexity, pitfall, trace: Trace, quiz: Quiz, guided, variants: string[], tools: string[], offline, reading: Link[] |
| Trace | columns: string[], rows: string[][] |
| Quiz | question, options: string[], answer: int, explanation |
| Link | title, url |
| Problem | id, title, lesson, version: int, minutes: int, source, skills: string[], prerequisites: string[], scope, kind: "code" / "quiz", independent: bool, statement, input, output, constraints, samples: Case[], tests: Case[], hints: string[3], solution: string[], mistake, review, code, quiz: Quiz / null |
| Case | name, input, expected, explanation |
| External | id, title, platform: "luogu" / "cf", url, skills: string[], difficulty, difficultySource, reason, minutes: int |

每个技能有一节主课，技能 ID 等于课程 ID。prerequisites 为必要先修课程 ID，直接缺项可点击补课。需求中的关联题可以有多项 skills，练习结果只更新实际解法涉及的能力。课程 guided 是引导题 ID，variants 是独立题 ID 列表，练习的 lesson 可反查主课。tools 是工具或操作入口名称，offline 是关掉工具后的替代办法。reading 只提供可选的站外阅读。

## 分步展示

1. 先问 prediction，学生手算后再展开 predictionAnswer。状态表按 rows 的前缀逐步揭示。steps 为讲解段落，配套证明、代价和易错点。关键字用于症状、术语和代码片段检索。
2. 课内 quiz 为理解检查，选项的 answer 从 0 编号，正确项和 explanation 留在服务端，作答后按需返回。非编程题 kind 为 quiz，同样过滤答案。此时 statement 给背景，quiz.question 给问句，输入输出与代码字段为空。
3. 编程课的可运行例程来自 PROBLEMS[lesson.guided].code。仅在手动打开示例时交给教学副本。题面给出 samples，tests 是服务器自测数据。两者都带输入、含换行的预期输出、组名和观察说明。未运行不能推断通过。
4. 独立检测期间只展示必要题面和样例，不下发技能、出处提示、旧解、测试答案或帮助内容。在确认转为练习后依次开放 hints 中的观察、性质、伪代码或推演。solution、mistake、review 和完整 code 在复盘或明确请求参考解时开放。看完参考解的记录与独立完成分开。
5. EXTERNAL 与站内题始终分开，id 采用 P8218、474/B 等原站编号。只能从给定原题链接单独导航，不附带站内资料或访问第三方判题。

## 内容维护

课程文件由独立的 unit 组成。每个单元显式给出导入问题、解法、反例、状态表、理解检查和至少两份不同情境的练习。帮助函数只组织字段、补齐代码外壳和格式化样例，不根据章序生成课程。校验与参考解测试见 [覆盖报告](../docs/COURSE_COVERAGE.md)。


## 新增或修订练习

- 第 2 版课程在 [questions.py](questions.py) 维护每节课的两个短问题。intro 用具体场景说明为什么学这节课，会进入目录搜索。recall 留给课内读者用自己的话回答，可以自愿保存到个人手册。都不能直接给出独立练习的解法。课程、练习的版本各自维护。

- 每节现有课有一题引导练习、至少两题独立变式。新增情境可在对应单元定义，也可以在 `transfer_*.py` 里按主课 ID 补充。后者由 `with_transfers` 合并，不改动原有 ID。
- `practice_goals.py` 写每道题专属的适用场景和迁移差异。学习模式下老师可以解释推荐理由。独立检测不下发这个字段。
- `LESSON_EXPOSURES` 和 `PROBLEM_EXPOSURES` 是“已直接讲解其他某题”的映射，键为来源课程或练习 ID，值为受到影响的独立题 ID 列表。例如已做过设备分段的同题推演，就不宜再把同一情境当作全新的盲测。
- `requirements.py` 从需求列出首阶段技能、原站编号与阅读范围，只用于检查覆盖。修改内容不能仅从检查表中删除相应要求。需要新增可选阅读时，先核对目标主机、路径与授权范围。
- `oracle_cases.py`、`small_cases.py` 只供离线校验教材使用。增加新程序时配一份独立推导、朴素枚举或已知结果的规模检查，不要复制程序里的关键逻辑作为唯一预期。它们不出现在浏览器、站内自测记录或老师的请求材料中。

## 本地静态检查

在仓库根目录运行下列命令。默认输出课程、站内题和额外测试输入的数量与摘要，出现覆盖缺口时返回非零状态。`--json` 增加每课明细，`--table` 生成覆盖报告所用的表格。统计本身不会编译或执行程序。

```sh
python -X utf8 -m unittest curriculum.test_catalog
python -X utf8 -m curriculum
python -X utf8 -m curriculum --json
python -X utf8 -m curriculum --table
```

## 离线教材验证

仅在独立 Linux 容器环境校验随仓库审查的教材源码。以下命令使用固定摘要的 GCC 镜像，预先获取基础镜像后，运行阶段使用断网、无特权、只读容器，按题编译一次，逐组单独启动程序。没有工作区挂载。不要将学员源码、外部导入、凭据或数据库放进构建上下文。

```sh
docker build -t codebench-lessons:verify -f curriculum/Dockerfile.verify curriculum
docker run --rm --network none --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp:exec,size=256m,mode=1777 --memory 768m --cpus 2 --pids-limit 80 codebench-lessons:verify python3 -B -m curriculum.verify_cpp
```

校验脚本拒绝外部入参，不接收文件路径、命令、用户代码或 API 请求。只有在全部程序都通过后才输出内容与运行输入的摘要，便于和静态报告交叉核对。运行条件不符时应先检查容器配置，不得改为在宿主执行。正式站内运行必须走专用隔离运行器，详见 [运行器说明](../docs/RUNNER.md)。
