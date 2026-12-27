"""Connectivity through additions, rooted trees and nonnegative weighted paths."""

from .schema import STRUCTURES, case, cpp, exercise, quiz, trace, unit, wiki

dsu_class = r"""
    struct DSU {
        vector<int> parent, size;

        explicit DSU(int n) : parent(n + 1), size(n + 1, 1) {
            for (int i = 1; i <= n; ++i) parent[i] = i;
        }

        int find(int x) {
            if (parent[x] != x) parent[x] = find(parent[x]);  // 压缩路径
            return parent[x];
        }

        bool join(int a, int b) {
            a = find(a);
            b = find(b);
            if (a == b) return false;
            if (size[a] < size[b]) swap(a, b);
            parent[b] = a;
            size[a] += size[b];
            return true;
        }
    };
"""

dsu = unit(
    "dsu",
    "并查集与动态连通",
    STRUCTURES,
    18,
    requires=["graph", "recursion"],
    scope="只增加连接，反复询问两个点是否连通、某个集合大小或当前还有几个连通块。",
    keywords=[
        "并查集",
        "DSU",
        "find",
        "union",
        "路径压缩",
        "按大小合并",
        "连通性",
        "重复合并",
        "首次连通",
    ],
    prediction="起初 4 个点各自独立。依次连接 (1,2)、(2,3)、(1,3)、(4,3)。第三次连接会减少连通块数量吗？",
    answer="不会。第三次操作前 1、2、3 已经在同一块内，块数依次为 4、3、2、2、1。",
    steps=[
        "如果每次询问都重新从头搜索，查询多时开销很大。并查集给每个集合选一个代表元，判断连通只要比较两个代表是否相同。",
        "用 parent[x] 记录 x 向代表方向走一步到达的点。初始 parent[x]=x。沿父指针走到指向自身的点就是 find(x) 的结果，称为根。",
        "合并前分别找根。根相同就不改动。根不同就把较小集合的根挂到较大集合的根下面，同时更新大小。只有成功合并时总块数才减一。",
        "路径压缩会在查找返回时把沿途节点直接挂到根上，下次查询更快。这个动作只缩短路径，不改变同组关系。",
        "并查集只保留连通关系，它里面的父指针未必对应原图边。若要还原真实路径必须另外保存原图，删除连接也需要不同的处理方法。",
    ],
    proof="开始时每个点与自己连通。加边只可能把它两端原有的两个连通块合并，或保持同一块不变。按根合并准确实现了这两种变化。路径压缩后每个点仍到达原根，因此集合不变。",
    complexity="初始化 O(n)，父指针和大小 O(n) 空间。仅按大小合并时，每次深度增加，所在集合大小至少翻倍，因此每次查找至多 O(log n)。再加路径压缩，连续操作的均摊时间可达 O(α(n))，α 是增长极慢的反阿克曼函数。",
    pitfall="直接比较 parent[x] 与 parent[y] 可能漏掉同根但父亲不同的点。合并重复边时不能再把块数减一。",
    trace=trace(
        "连接|集合划分|合并成功|块数",
        "初始|1 / 2 / 3 / 4|—|4",
        "1、2|12 / 3 / 4|是|3",
        "2、3|123 / 4|是|2",
        "1、3|123 / 4|否|2",
        "4、3|1234|是|1",
    ),
    quiz=quiz(
        "已有 1—2—3 连通，再增加 1—3。哪种更新正确？",
        ["把块数再减一", "保持块数和集合大小不变", "把集合大小加倍"],
        1,
        "两个端点的代表已经相同，新的边只形成环。",
    ),
    guided=exercise(
        "join-query",
        "接通广播网络",
        22,
        statement="n 个广播站起初互不连通。依次处理两种操作，1 u v 表示新增一条双向通道，2 u v 表示询问能否从 u 到达 v。同一站可以到达自身。",
        input="首行 n q。接下来 q 行，每行三个整数 op u v。",
        output="仅对 2 类操作逐行输出 YES 或 NO。",
        constraints="1 ≤ n,q ≤ 200000，op 为 1 或 2，1 ≤ u,v ≤ n。至少有一次询问。",
        samples=[
            case(
                "样例 1",
                "4 5\n1 1 2\n2 1 3\n1 2 3\n2 1 3\n2 4 2",
                "NO\nYES\nNO",
                "第二条通道使 1 与 3 间接连通。",
            )
        ],
        tests=[
            case("单点", "1 2\n1 1 1\n2 1 1", "YES", "站点和自身连通。"),
            case(
                "重复连接", "3 4\n1 1 2\n1 2 1\n2 1 2\n2 2 3", "YES\nNO", "重复连接不能误合并其他点。"
            ),
            case(
                "合并两组",
                "4 4\n1 1 2\n1 3 4\n1 2 4\n2 1 3",
                "YES",
                "合并的是根，不能只改动两个非根端点。",
            ),
        ],
        hints=[
            "只关心两个站是否同组，不要求输出路径。",
            "为每个集合维护代表元，新增通道时只合并两个代表。",
            "op=1 时 join(u,v)，op=2 时判断 find(u)==find(v)。",
        ],
        solution=[
            "让每个站初始自成一个集合。新增通道按大小连接两个不同的根，查询沿父指针找到最终代表并压缩路径。",
            "每个时刻的集合与当前连通块一致。时间 O(n+qα(n))，空间 O(n)。",
        ],
        mistake="不经过 find 就改 parent[u] 可能把 u 从原集合割裂出来。",
        review="若要同时输出每个广播站所在集合的大小，应该读哪个位置的 size？",
        code=cpp(
            r"""
            int n, q;
            cin >> n >> q;
            DSU sets(n);
            while (q--) {
                int op, u, v;
                cin >> op >> u >> v;
                if (op == 1) sets.join(u, v);
                else cout << (sets.find(u) == sets.find(v) ? "YES" : "NO") << '\n';
            }
        """,
            "vector utility",
            prelude=dsu_class,
        ),
    ),
    variants=[
        exercise(
            "road-time",
            "岛间首航日",
            28,
            statement=(
                "n 座岛之间将陆续开通双向航线。每条航线从标出的第 t 天开始长期运行。"
                "给出的航线未按日期排序。求所有岛屿之间都能经航线相互到达的最早日期。若永远无法实现，输出 −1。只有一座岛时输出 0。"
            ),
            input="首行 n m。接下来 m 行，每行三个整数 u v t 表示第 t 天开通 u 和 v 之间的航线。",
            output="一行，一个整数表示最早日期或 −1。",
            constraints="1 ≤ n ≤ 100000，0 ≤ m ≤ 200000，1 ≤ u,v ≤ n，1 ≤ t ≤ 10⁹。允许重边和自环。",
            samples=[
                case(
                    "样例 1",
                    "4 4\n1 4 9\n2 3 3\n1 2 2\n3 4 5",
                    "5",
                    "第 5 天已能相互到达，不必等全部航线开通。",
                )
            ],
            tests=[
                case("单岛", "1 0", "0", "无需等待开通。"),
                case("重边不连通", "3 3\n1 2 1\n2 1 2\n3 3 3", "-1", "边数足够也不保证所有岛连通。"),
                case(
                    "同一天多条航线", "3 2\n2 3 7\n1 2 7", "7", "同日边内部的处理次序不影响答案日期。"
                ),
            ],
            hints=[
                "先想像时间从早到晚流逝。",
                "只在新航线确实连起两个原来不同的集合时减少组数。",
                "按日期排序，从 n 个集合开始，每次 join 成功就减一，首次只剩一组时输出当前日期。",
            ],
            solution=[
                "按开通日期排序。每处理完一天，已加入的边恰好是当天可用的全部航线。",
                "连通块数首次减到 1 的日期就是答案。相同日期的新增航线不会让原有连通关系失效。时间 O(n+m log(m+1)+mα(n))，空间 O(n+m)。",
            ],
            mistake="仅判断已处理的边数是否达到 n−1，会被自环或冗余边误导。",
            review="若按日期还会停运航线，哪条单调性不再成立？",
            skills=["sorting"],
            code=cpp(
                r"""
            int n, m;
            cin >> n >> m;
            vector<tuple<int, int, int>> edges(m);
            for (auto &[day, u, v] : edges) cin >> u >> v >> day;
            sort(edges.begin(), edges.end());  // 日期是第一关键字
            DSU sets(n);
            int components = n;
            int answer = n == 1 ? 0 : -1;
            for (auto [day, u, v] : edges) {
                if (sets.join(u, v) && --components == 1) {
                    answer = day;
                    break;
                }
            }
            cout << answer << '\n';
        """,
                "algorithm tuple utility vector",
                prelude=dsu_class,
            ),
        )
    ],
    reading=[wiki("并查集", "ds/dsu")],
)

tree = unit(
    "tree",
    "树的遍历与子树汇总",
    STRUCTURES,
    18,
    requires=["dfs", "integers"],
    scope="无向图连通且无环。指定一个根后，需要计算父子关系、深度、叶子或子树中的合计量。",
    keywords=["树", "根", "父节点", "子节点", "深度", "子树", "先序", "后序", "长链", "遍历"],
    prediction="边为 1—2、1—3、3—4、3—5，根是 1。点 3 的子树里有几个点？点 4 的深度是多少条边？",
    answer="点 3 的子树含自己、4 和 5，共 3 个点。点 4 到根经过两条边，深度为 2。",
    steps=[
        "树是一张连通且无环的图，任意两点间恰有一条简单路径。指定根以后，沿唯一的路径走向根所遇到的第一个邻居叫父节点，其他朝下的邻居是子节点。",
        "根深度为 0。遍历父亲时给每个孩子记录 parent 和 depth=父亲深度+1。已知输入确实是树时，只要跳过父边就不会绕回。",
        "先处理父亲再处理孩子，适合向下传递深度或路径和。需要孩子的信息才能算父亲时，用后序思路，先算所有孩子，最后计算父亲。",
        "避免长链递归过深，可以把任意父亲先于孩子的遍历顺序存入数组，再倒过来处理。每个点初始大小为 1，把它的大小累加给父亲即可。",
        "树上叶子指没有孩子的点。只有一个节点的树，根自己就是叶子。改变根以后子树和深度都可能变化。",
    ],
    proof="每个点的子树由它自己和各个孩子的子树组成。孩子的子树两两不相交，否则会有两条不同路径到同一点。反序计算时各个孩子已得到完整结果，累加恰好覆盖整个子树。",
    complexity="对每个点单独搜索后代最坏 O(n²)。树有 n−1 条边，一次定向和一次反序汇总总时间 O(n)，父节点、顺序和邻接表共 O(n) 空间。",
    pitfall="直接按编号从大到小累加，只有当父编号一定比子编号小时才可靠。例子 1—3—2 中，先处理 3 会漏掉 2 的贡献。",
    trace=trace(
        "反序取点|本点大小|影响父亲",
        "5|1|3 的大小变 2",
        "4|1|3 的大小变 3",
        "3|3|1 的大小变 4",
        "2|1|1 的大小变 5",
        "1|5|根，无父亲",
    ),
    quiz=quiz(
        "要计算每个点到根的边数，应该先知道谁的信息？",
        ["全部叶子的大小", "该点的父亲深度", "所有节点的编号顺序"],
        1,
        "根先设为 0，再沿父到子的方向传播，深度逐层增加一。",
    ),
    guided=exercise(
        "subtree",
        "树屋的覆盖范围",
        22,
        statement="n 座树屋通过 n−1 条双向道路连成一棵树。指定 r 为根。对于每座树屋 u，计算从根前往哪些树屋时会经过 u，起点和终点也算经过。输出这样的树屋数量。",
        input="首行 n r。随后 n−1 行每行两个整数 u v 表示一条双向道路。",
        output="按编号 1 到 n 输出 n 行，每行一个整数。",
        constraints="1 ≤ n ≤ 200000，1 ≤ r,u,v ≤ n。输入保证形成一棵树。",
        samples=[
            case("样例 1", "5 1\n1 2\n1 3\n3 4\n3 5", "5\n1\n3\n1\n1", "去 3、4、5 的路都经过 3。")
        ],
        tests=[
            case("只有根", "1 1", "1", "根也在自己的子树中。"),
            case("编号乱序", "3 1\n1 3\n3 2", "3\n1\n2", "编号逆序不等同于子节点优先。"),
            case("非一号根", "4 3\n1 2\n2 3\n3 4", "1\n2\n4\n1", "根由输入指定。"),
        ],
        hints=[
            "一条根到目标的路径经过 u，说明目标与 u 有怎样的祖先关系？",
            "可以先知道父子关系，再从最深处向上累加。",
            "记录父在子之前的 order，令 size 都为 1，反序对每个非根 u 执行 size[parent[u]]+=size[u]。",
        ],
        solution=[
            "所求恰好是含自身的子树大小。先从指定根出发，保存每个点的父亲和遍历顺序。",
            "逆序累加每个非根点对子树父节点的贡献。时间和空间 O(n)，不需要递归。",
        ],
        mistake="给每个节点初值 0 会漏掉自身，叶子数量也会错误。",
        review="若每座树屋有不同人数，如何在相同遍历上求每个子树总人数？",
        code=cpp(
            r"""
            int n, root;
            cin >> n >> root;
            vector<vector<int>> g(n + 1);
            for (int i = 1; i < n; ++i) {
                int u, v;
                cin >> u >> v;
                g[u].push_back(v);
                g[v].push_back(u);
            }
            vector<int> parent(n + 1), order{root}, size(n + 1, 1);
            for (int i = 0; i < n; ++i) {
                int u = order[i];
                for (int v : g[u]) {
                    if (v == parent[u]) continue;
                    parent[v] = u;
                    order.push_back(v);
                }
            }
            for (int i = n - 1; i > 0; --i) {
                int u = order[i];  // 子节点先汇总，跳过根
                size[parent[u]] += size[u];
            }
            for (int u = 1; u <= n; ++u) cout << size[u] << '\n';
        """,
            "vector",
        ),
    ),
    variants=[
        exercise(
            "root-fees",
            "路过收费点",
            20,
            statement="一棵树的每个节点都要收取不同金额的通行费，负值表示返还。每次从指定起点 r 沿唯一简单路径走到目标 t，沿途每个点的金额都要计算一次，包括起点和终点。求各次行程费用。",
            input="首行 n q r。第二行 n 个整数费用。接下来 n−1 行为双向边 u v。最后 q 行每行一个目标 t。",
            output="每次行程一行，一个整数表示总费用。",
            constraints="1 ≤ n,q ≤ 200000，节点编号在 1 到 n 之间，每个费用绝对值不超过 10⁹，输入保证为树。",
            samples=[
                case(
                    "样例 1",
                    "4 3 2\n4 -1 5 8\n2 1\n2 4\n4 3\n2\n3\n1",
                    "-1\n12\n3",
                    "到 3 的路径是 2、4、3，费用为 −1+8+5。",
                )
            ],
            tests=[
                case("起终点重合", "1 1 1\n5\n1", "5", "同一点只收费一次。"),
                case(
                    "累加大额",
                    "3 2 1\n1000000000 1000000000 1000000000\n3 2\n2 1\n3\n1",
                    "3000000000\n1000000000",
                    "路径和需要长整数。",
                ),
            ],
            hints=[
                "所有路径共用起点，同一段靠近起点的费用无需重复计算。",
                "到一个孩子的费用等于到其父节点的费用加上孩子自身的值。",
                "将 r 作为根，初值为 fee[r]。按父先子后的顺序传播 path[v]=path[u]+fee[v]，询问直接读取。",
            ],
            solution=[
                "从起点给无向树定根。任一非根目标的唯一路径由其父亲路径再加一个点组成。",
                "遍历一次预处理路径和，再逐个回答。时间 O(n+q)，空间 O(n)。",
            ],
            mistake="初始把根的费用设为 0 会使所有答案都漏掉起点。",
            review="若询问变成任意两点，直接相加两条根路径会重复统计哪些点？",
            code=cpp(
                r"""
            int n, q, root;
            cin >> n >> q >> root;
            vector<long long> cost(n + 1);
            for (int i = 1; i <= n; ++i) cin >> cost[i];
            vector<vector<int>> g(n + 1);
            for (int i = 1; i < n; ++i) {
                int u, v;
                cin >> u >> v;
                g[u].push_back(v);
                g[v].push_back(u);
            }
            vector<int> order{root}, parent(n + 1);
            for (int i = 0; i < n; ++i) {
                int u = order[i];
                for (int v : g[u]) {
                    if (v == parent[u]) continue;
                    parent[v] = u;
                    cost[v] += cost[u];  // 父亲的路径费用已完整
                    order.push_back(v);
                }
            }
            while (q--) {
                int t;
                cin >> t;
                cout << cost[t] << '\n';
            }
        """,
                "vector",
            ),
        )
    ],
)

shortest = unit(
    "shortest",
    "非负权最短路",
    STRUCTURES,
    20,
    requires=["bfs", "integers", "stl"],
    scope="从一个出发点到多个点，边的耗时或费用非负但不一定相同。使用 Dijkstra 算法。",
    keywords=[
        "最短路",
        "Dijkstra",
        "迪杰斯特拉",
        "优先队列",
        "小根堆",
        "松弛",
        "INF",
        "负权",
        "过期条目",
    ],
    prediction="从 A 到 B 直达花 10，A 到 C 花 1，C 到 B 花 2。第一次看到 B 的代价 10 能直接确定吗？",
    answer="不能。先抵达 C 再去 B 只需 3。边数最少的路径不一定花费最低。",
    steps=[
        "距离 dist[v] 保存目前找到的最小费用。起点为 0，其他位置先用足够大的 INF 表示尚未到达。对边 u→v 权 w，若 dist[u]+w 更小就更新 v，这一步叫松弛。",
        "每次选当前候选费用最小的点处理。逐点扫描找最小值需要 O(n²) 总时间。优先队列可以让最小项先出来，像每次取出一张最低报价的小票。",
        "C++ 的 `priority_queue` 默认先出最大值。使用 `greater<pair<long long,int>>` 构造小根堆，把 (当前费用,节点) 入队，pair 会先比较费用。",
        "一个点可能先后收到多个报价。每次改进都追加新条目，取出旧报价 d 时，若 d!=dist[u] 就跳过。不要求在堆中定位并删除旧条目。",
        "若只求一个终点，取出该终点且确认条目未过期后才能提前结束。遇到负权边不能再使用这条保证。不可达的 INF 要按题意翻译成 −1 等标记。",
    ],
    proof="假设首次取出未过期的 u 时还有更短路径。在该路径上找到第一个尚未确定的点 v，前一个点处理时已把真实前缀费用放入候选。后续边权非负，v 的费用不超过这条更短路径的总费用，因此应比 u 先被选中，矛盾。",
    complexity="懒删除堆中每次成功松弛增加一个条目，至多 O(m+1) 个。时间 O(n+(m+1) log(m+2))，邻接表与堆共 O(n+m) 空间。距离上限按简单路径最多 n−1 条边估计。",
    pitfall="把 BFS 的入队即确定照搬过来会保留 10，漏掉后来的 3。若允许负边，A→B 为 1、A→C 为 3、C→B 为 −5，提前取出 B 就可能得到错误答案。",
    trace=trace(
        "取出|B 的候选值|C 的候选值|堆中剩余",
        "A，0|10|1|C 1、B 10",
        "C，1|3|1|B 3、B 10",
        "B，3|3|1|B 10",
        "B，10|3|1|旧报价，跳过",
    ),
    quiz=quiz(
        "一个顶点先以代价 12 入堆，随后以 7 入堆。弹出 12 时，dist 已是 7。怎样处理？",
        ["把 dist 改回 12", "跳过旧条目", "将所有边权减 5"],
        1,
        "该条目没有携带最新的最优费用。跳过它可避免无意义地重复扫描邻边。",
    ),
    guided=exercise(
        "fare",
        "单向车票的最低费用",
        28,
        statement="n 座城市之间有 m 条单向线路。乘坐一条线路需支付非负费用。可换乘任意次。给定出发城市 s，求到每座城市的最低费用，无法到达输出 −1。",
        input="首行 n m s。随后 m 行，每行 u v w 表示从 u 到 v 需要费用 w。",
        output="按城市编号 1 至 n 依次输出最低费用，每行一个整数。",
        constraints="1 ≤ n ≤ 100000，0 ≤ m ≤ 200000，1 ≤ s,u,v ≤ n，0 ≤ w ≤ 10⁹。允许重边与自环。",
        samples=[
            case(
                "样例 1", "4 3 1\n1 2 10\n1 3 1\n3 2 2", "0\n3\n1\n-1", "去第 2 城经第 3 城换乘更便宜。"
            )
        ],
        tests=[
            case(
                "零费用与环",
                "3 4 2\n2 1 0\n1 2 0\n1 3 3\n2 3 5",
                "0\n0\n3",
                "只有严格变小时才添加新报价。",
            ),
            case(
                "长整数",
                "4 3 1\n1 2 1000000000\n2 3 1000000000\n3 4 1000000000",
                "0\n1000000000\n2000000000\n3000000000",
                "多段代价可能超过 int。",
            ),
            case("同向重边", "2 2 1\n1 2 5\n1 2 2", "0\n2", "同一个终点可以反复被改进。"),
        ],
        hints=[
            "某条边直接到达的代价，可能比绕一站更高。",
            "按已知费用从小到大取出候选，用它尝试更新邻居。",
            "小根堆先放 (0,s)。取出 (d,u) 时跳过 d!=dist[u] 的条目，若 d+w<dist[v] 就更新并入堆。",
        ],
        solution=[
            "有向邻接表保存终点和费用，长整数 INF 大于本题中任意简单路径费用。",
            "非负权使每个当前最小的有效条目都能最终确定。只在严格改进时松弛，时间 O(n+(m+1) log(m+2))，空间 O(n+m)。",
        ],
        mistake="条件写成 ≤，零权环会一直产生相同报价。",
        review="如果所有费用都相同且为正，哪种队列足以替换小根堆？",
        code=cpp(
            r"""
            int n, m, s;
            cin >> n >> m >> s;
            vector<vector<pair<int, int>>> g(n + 1);
            while (m--) {
                int u, v, w;
                cin >> u >> v >> w;
                g[u].push_back({v, w});
            }
            const long long INF = 1LL << 60;
            vector<long long> dist(n + 1, INF);
            using Item = pair<long long, int>;
            priority_queue<Item, vector<Item>, greater<Item>> pq;
            dist[s] = 0;
            pq.push({0, s});
            while (!pq.empty()) {
                auto [d, u] = pq.top();
                pq.pop();
                if (d != dist[u]) continue;  // 舍弃过期报价
                for (auto [v, w] : g[u]) {
                    if (d + w < dist[v]) {
                        dist[v] = d + w;
                        pq.push({dist[v], v});
                    }
                }
            }
            for (int i = 1; i <= n; ++i)
                cout << (dist[i] == INF ? -1 : dist[i]) << '\n';
        """,
            "functional queue utility vector",
        ),
    ),
    variants=[
        exercise(
            "to-hub",
            "能赶回总站的分站",
            30,
            statement="一组分站以单向路连接，所有节点各有一辆车。各车可以同时出发，均希望在不超过 B 分钟内到达总站 t。总站本身的车需要 0 分钟。求能按时到达的车辆数。",
            input="第一行 n m t B。接下来 m 行每行三个整数 u v w，表示 u 到 v 的单向路需要 w 分钟。",
            output="一个整数，表示能按时到达的车辆数。",
            constraints="1 ≤ n ≤ 100000，0 ≤ m ≤ 200000，1 ≤ u,v,t ≤ n，0 ≤ w ≤ 10⁹，0 ≤ B ≤ 10¹⁵。允许重复线路。",
            samples=[
                case(
                    "样例 1",
                    "4 4 3 5\n1 3 9\n1 2 2\n2 3 3\n3 4 1",
                    "3",
                    "1 号经 2 号刚好五分钟。4 号无法回到 3 号。",
                )
            ],
            tests=[
                case("只有总站", "1 0 1 0", "1", "不需要移动的车一定满足。"),
                case("方向陷阱", "3 2 1 10\n1 2 1\n1 3 1", "1", "总站能出去不代表车辆能回来。"),
                case("零费用多跳", "4 3 4 0\n1 2 0\n2 3 0\n3 4 0", "4", "时间上限包含等号。"),
            ],
            hints=[
                "所有车有同一个目的地，能否只进行一次搜索？",
                "把所有单向边反转。原图中的一条回程路径会变成反图中从总站出发的路径。",
                "对 v→u 存原边权，从 t 做非负最短路，统计距离≤B 的点数。",
            ],
            solution=[
                "每条原图中到 t 的路径对应反图中从 t 出发的逆序路径，边权总和保持不变，反向也成立。",
                "在反图上求单源最短路，按预算统计可达站点。时间 O(n+(m+1) log(m+2))，空间 O(n+m)。",
            ],
            mistake="在原图上从总站出发会得到出站代价，无法回答反向的可达性。",
            review="若有多个总站，允许到达任一站，怎样初始化优先队列？",
            code=cpp(
                r"""
            int n, m, t;
            long long budget;
            cin >> n >> m >> t >> budget;
            vector<vector<pair<int, int>>> g(n + 1);
            while (m--) {
                int u, v, w;
                cin >> u >> v >> w;
                g[v].push_back({u, w});  // 反向存边，保留原费用
            }
            vector<long long> dist(n + 1, 1LL << 60);
            using Item = pair<long long, int>;
            priority_queue<Item, vector<Item>, greater<Item>> heap;
            heap.push({0, t});
            dist[t] = 0;
            while (!heap.empty()) {
                auto [d, u] = heap.top();
                heap.pop();
                if (d != dist[u]) continue;
                for (auto [v, w] : g[u]) {
                    if (d + w >= dist[v]) continue;
                    dist[v] = d + w;
                    heap.push({dist[v], v});
                }
            }
            int count = 0;
            for (int i = 1; i <= n; ++i)
                if (dist[i] <= budget) ++count;
            cout << count << '\n';
        """,
                "functional queue utility vector",
            ),
        )
    ],
)
