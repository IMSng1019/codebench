"""Short, original exercises which discriminate common causes, not graded exams."""

from dataclasses import dataclass

from django.db import transaction

from .http import Error, api, check_int, choice
from .models import Attempt, Evidence
from .policy import study_allowed
from .roadmap import RESCUE


@dataclass(frozen=True)
class Check:
    prompt: str
    choices: tuple[str, str, str]
    correct: int
    reason: str
    alternative: str


CHECKS = {
    "right": Check(
        "从 1 编号，数组 [1, 2, 2, 2, 5] 里最后一个不大于 2 的位置是多少？",
        ("2，找到相等就够了", "4，下一个数才大于 2", "5，因为有五个元素"),
        1,
        "把边界放在第一项大于 2 的数上，得到位置 5。左移一格得 4。若所有数都大于目标，左移后是 0，表示无解。",
        "想象按身高排队。所有恰好合格的人都能进场。找到第一个不合格的人，再回头看他的前一位。",
    ),
    "monotonicity": Check(
        "按答案从小到大列可行性，哪一列不能用“寻找第一个真”的二分模型？",
        ("假 假 真 真", "假 真 假 真", "假 假 假 假"),
        1,
        "第二列出现真后又出现假，单次失败不能排除整个左侧。全假时依然有单调性，只是没有可行答案。",
        "试着用一个切口把左侧全部假与右侧全部真分开。允许切口在最左或最右。切不开就要重新设计判定。",
    ),
    "overflow": Check(
        "a、b 都是 32 位 int，取值 50000。哪一种写法在乘法前就使用了足够宽的类型？",
        ("long long x = a * b;", "long long x = 1LL * a * b;", "long long x = (long long)(a * b);"),
        1,
        "50000² = 2500000000，超过 INT_MAX。先让 1LL 参与乘法。前缀和最坏需要容纳 200000 × 10⁹ = 2 × 10¹⁴。",
        "先看等号右边的每一步。把结果倒进大容器无法找回之前溢出的部分，第一次乘法就得用大容器。",
    ),
    "adjacent": Check(
        "温度为 [8, 6, 6, 3, 5]，只问 [4, 5]。第 3 天到第 4 天是否计入？",
        ("计入，后一天是 4", "不计入，这对的第一天在区间外", "计入，因为 6 大于 3"),
        1,
        "两天必须同时在区间内。唯一的一对是 3 到 5，没有降温。用后一天编号时，合法终点是 l+1 到 r。",
        "把区间剪成独立纸条，纸条外面的温度已经不可见。只有一天的纸条上找不到任何一对。",
    ),
    "transform": Check(
        "把气温 [2, 2, 1, 3] 换成是否比前一天冷的 0/1 数组，首日用 0。哪项正确？",
        ("0 0 1 0", "0 1 1 0", "0 0 0 1"),
        0,
        "只给严格下降的后一天写 1。相等也写 0。累计这些 1 后才能快速回答区间问题。",
        "每天只回答一个是非问题。把每个“是”当一票，再数指定天数里的票。",
    ),
    "reading": Check(
        "题面要求 at most 3 distinct colors。最多能使用哪种搭配？",
        ("必须出现三种颜色", "红红蓝绿共四件", "红蓝绿黄各一件"),
        1,
        "at most 是至多，distinct 限制不同颜色的个数。第二项四件物品只含三种颜色。",
        "在纸上只写出现过的颜色，重复颜色不增加种数，最后比较列表长度。",
    ),
    "idea": Check(
        "从 5 个带符号的整数中选择一个非空连续区间，求最大区间和。怎样写出可核对的基准解？",
        ("忽略不重叠的要求", "枚举所有合法端点并直接求和", "直接假定取最长最好"),
        1,
        "小规模先列出所有符合约束的候选作对照，再标出重复的求和步骤。最长区间可能夹着负数。",
        "先假装数据少到能手算。把每次做的动作记下来，问哪一项是重复劳动。",
    ),
    "proof": Check(
        "循环中维护“答案始终还在候选区间内”。下面还缺少哪个条件才能保证算法停下？",
        ("候选区间严格缩小", "样例通过", "中点向下取整"),
        0,
        "保持不变量保证没有漏解。每轮区间长度严格缩小才保证最终停止。两者用途不同。",
        "在只剩两个候选时手推一次。若分支后区间完全没变，即使答案还在，程序也会反复检查同一项。",
    ),
    "boundary": Check(
        "数组从 0 开始，长度为 n。哪一段恰好访问每个元素一次？",
        ("i=0; i<=n; ++i", "i=1; i<n; ++i", "i=0; i<n; ++i"),
        2,
        "最后一个合法下标是 n−1。取 n=1 时，只能读取 a[0]。",
        "把下标看作离起点的距离。第一项距离 0，向右走 n 步已经走出数组。",
    ),
    "complexity": Check(
        "20 万个数，20 万次查询。每次扫全表需要读取多少项？",
        ("约 40 万", "约 4000 万", "约 400 亿"),
        2,
        "两层工作量相乘是 4 × 10¹⁰。若一次预处理、每次查询为常数时间，基本迭代量才约为 40 万。",
        "画一张查询为行、数组元素为列的表。每个格子都要访问一次，就要算表格面积。",
    ),
    "initialization": Check(
        "各组本应独立。A、B 单跑都正确，合跑 A B A 只有最后的 A 错。先检查什么？",
        ("跨组残留的容器与计数器", "编译器版本", "是否需要扩大输入数据"),
        0,
        "两次 A 的输入相同，区别在历史状态。检查容器、前缀起点、访问数组有没有按当前组重置。",
        "把上一组想成留在纸上的草稿。若新一组还沿用某些记号，就会读到本组没写过的值。",
    ),
    "testing": Check(
        "要区分严格小于 x 和小于等于 x 的写法，优先构造哪种输入？",
        ("全都比 x 小", "全部远大于 x", "至少一个值恰好为 x"),
        2,
        "只有等于 x 时两个条件的真假不同。再加入多次相等和相等值在首尾的情况。",
        "把两个判断式写成两列，找出哪一行的回答不同。那一行就是反例候选。",
    ),
    "implementation": Check(
        "程序有多次状态更新，最终答案偏大。最有用的第一条调试信息是什么？",
        ("最后一行答案", "最早和手算表不同的更新前后状态", "所有变量每轮都整表打印"),
        1,
        "在最小反例上逐次对齐。最早分歧能区分初始化、读取和更新顺序，避免后续连锁偏差掩盖原因。",
        "比较两本账，不从最后的余额猜错误。找到第一笔不同的账，再对照输入。",
    ),
    "time": Check(
        "还剩 22 分钟。A 没有反例，D 已写好伪代码预计上机 9 分钟，F 尚未证明。如何先分工？",
        ("三人一起盯 A", "先让 D 上机，其他人查 A 和验证条件", "三题每题分 7 分钟"),
        1,
        "先做准备就绪、可在剩余时间内交付的工作。保留 A 的交接信息，发现明确短修复后可重新调整。",
        "把键盘当成唯一的机器。纸上可以同时推进的工作，应让出机器给已想清楚的任务。",
    ),
}


@api("POST")
@transaction.atomic
def diagnose(request):
    user = request.user
    data = request.data
    study_allowed(user)
    cause = choice(data.get("cause"), CHECKS)
    row = None
    if data.get("attempt") is not None:
        row = Attempt.objects.get(pk=check_int(data["attempt"]), user=user)
        if row.cause != cause or not row.finished_at:
            raise Error("卡点已经调整，回到今天查看新的建议。", 409)
    check = CHECKS[cause]
    skill, title, _, _ = RESCUE[cause]
    body = {
        "title": title,
        "skill": skill,
        "question": check.prompt,
        "options": check.choices,
        "alternate": check.alternative,
        "ref": row.problem_id if row else None,
    }
    if "answer" in data:
        answer = check_int(data["answer"], 0, 2)
        ok = answer == check.correct
        body.update(correct=ok, reason=check.reason)
        if row:
            stable = f"diagnostic:{row.created_at.isoformat()}:{cause}"
            fact, _ = Evidence.objects.get_or_create(
                user=user,
                key=stable,
                defaults={
                    "ref": row.problem_id,
                    "kind": "diagnostic",
                    "attempt": row,
                    "detail": {"cause": cause, "first": answer, "correct": ok},
                },
            )
            if ok and not fact.detail["correct"]:
                fact.detail["correct"] = True
                fact.save(update_fields=["detail"])
    return body
