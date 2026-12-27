"""Exercises where the representation and the goal differ from the worked example."""

from .schema import case, cpp, exercise

EXTRA_GRAPH = {
    "stack": exercise(
        "erase-neighbors",
        "相遇即消失",
        18,
        statement=(
            "小写字母依次从左到右进入一条轨道。每当新字母与轨道末尾的字母相同，这两个字母立即消失。"
            "否则新字母留在末尾。求全部字母进入后轨道上从左到右的内容，若为空则输出 EMPTY。"
        ),
        input="一行小写英文字母。",
        output="一行，输出保留的字母或 EMPTY。",
        constraints="字符串长度在 1 到 200000 之间。",
        samples=[case("样例 1", "abbaca", "ca", "两个 b 消失后，原来隔开的两个 a 也会消失。")],
        tests=[
            case("全部消失", "abccba", "EMPTY", "从中间开始依次抵消。"),
            case("同一个字母出现奇数次", "aaaaa", "a", "每两枚相同字母抵消一次。"),
            case("不相邻不消除", "ababa", "ababa", "相同字母隔着其他保留项时不能消除。"),
        ],
        hints=[
            "每个新字母只需要与哪一个仍存在的字母比较？",
            "尚存的末尾字母可以作为栈顶。若相同，就直接弹出并丢掉新字母。",
            "对字符 c，若答案串非空且 back()==c，就 pop_back()，否则 push_back(c)。",
        ],
        solution=[
            "读入前缀后，用一个栈保存仍留在轨道上的字母。每步只可能与栈顶发生抵消，正好符合追加或弹出规则。",
            "每个字符只进栈一次或触发一次弹出。总时间 O(n)，空间 O(n)。",
        ],
        mistake="只在原始字符串上检查相邻对，忽略消除后才会变成相邻的字符。",
        review="若题目把一对改为三个相同字母才消失，栈内还应保存哪些信息？",
        code=cpp(
            r"""
            string s, kept;
            cin >> s;
            for (char c : s) {
                if (!kept.empty() && kept.back() == c)
                    kept.pop_back();  // 新来的与旧栈顶一同消失
                else kept.push_back(c);
            }
            cout << (kept.empty() ? "EMPTY" : kept) << '\n';
        """,
            "string",
        ),
    ),
    "queue": exercise(
        "two-lines",
        "轮流放行的入口",
        20,
        statement=(
            "两个入口 A、B 各有一支先到先服务的队伍。每次放行一人，正常情况下轮流从 A、B 放行。"
            "初始优先 A。若优先入口为空，改从另一入口放行。每次成功后，下次优先选择刚刚实际放行入口的另一侧。"
            "两侧都为空则输出 0，优先入口保持不变。"
        ),
        input="第一行 n。之后 n 行，每行 A x 或 B x 表示编号 x 的人进入对应队尾，或单个字符 G 表示放行一次。",
        output="每次 G 输出一行，给出实际放行的人员编号，或 0。",
        constraints="1 ≤ n ≤ 200000，1 ≤ x ≤ 10⁹。至少一次放行。",
        samples=[
            case(
                "样例 1",
                "8\nA 4\nA 5\nB 7\nG\nG\nG\nG\nB 3",
                "4\n7\n5\n0",
                "先 A 后 B 再 A，空队放行时输出 0。",
            )
        ],
        tests=[
            case(
                "优先入口为空",
                "7\nB 3\nG\nA 7\nB 8\nG\nG\nG",
                "3\n7\n8\n0",
                "第一次实际从 B 放行，下一次仍应优先 A。",
            ),
            case("两边都空", "5\nG\nB 1\nA 2\nG\nG", "0\n2\n1", "空操作不改变优先级。"),
        ],
        hints=[
            "分开保存两支队伍，只取各自的最早等待者。",
            "记住下一次的优先入口，并区分没有人和实际从另一侧放出。",
            "若优先队为空就试另一队，实际成功后用 1−实际队号 更新优先队。",
        ],
        solution=[
            "分别维护两个先进先出的队列。每次放行先判断优先一侧，再检查备选，只有真正出队才切换优先权。",
            "每条事件只需常数次队列操作，总时间 O(n)，最坏空间 O(n)。",
        ],
        mistake="无条件翻转原优先入口，会在临时改道后弄错下一次的优先队。",
        review="能否构造一组输入，只有两队都空的操作会改变错误程序的优先级？",
        skills=["simulation"],
        code=cpp(
            r"""
            int n;
            cin >> n;
            queue<int> lines[2];
            int next = 0;
            while (n--) {
                char op;
                cin >> op;
                if (op != 'G') {
                    int x;
                    cin >> x;
                    lines[op == 'B'].push(x);
                } else {
                    int side = lines[next].empty() ? 1 - next : next;
                    if (lines[side].empty()) {
                        cout << 0 << '\n';
                    } else {
                        cout << lines[side].front() << '\n';
                        lines[side].pop();
                        next = 1 - side;  // 按实际放行入口更新
                    }
                }
            }
        """,
            "queue",
        ),
    ),
    "recursion": exercise(
        "folded-message",
        "折叠电文",
        22,
        statement=(
            "第 1 层电文只有字母 A。第 i 层电文由第 i−1 层电文、英文字母表中的第 i 个大写字母、再一份第 i−1 层电文顺次拼接而成。"
            "求第 n 层电文从 1 开始编号的第 k 个字母。"
        ),
        input="一行两个整数 n k。",
        output="一个大写英文字母。",
        constraints="1 ≤ n ≤ 26，1 ≤ k ≤ 2ⁿ−1。",
        samples=[case("样例 1", "3 6", "B", "第 3 层为 ABACABA，第 6 位是 B。")],
        tests=[
            case("最小层", "1 1", "A", "只有一个字母。"),
            case("顶层中心", "26 33554432", "Z", "第 26 层正中间是第 26 个大写字母。"),
            case("最右端", "26 67108863", "A", "最右边每次都落在右侧子串。"),
        ],
        hints=[
            "不用真正拼接全部内容，先计算每一层的长度。",
            "若 k 不是中心，就必在一个更小的同类电文里。",
            "中心 m=2^(n−1)，若 k=m 返回第 n 个字母，左侧递归 (n−1,k)，右侧递归 (n−1,k−m)。",
        ],
        solution=[
            "长度满足 L₁=1、Lᵢ=2Lᵢ₋₁+1，所以第 n 层中心位置为 2ⁿ⁻¹。",
            "只进入含目标的那一半，右侧需扣掉左半和中心。每步层数减一，时间与栈空间均为 O(n)。",
        ],
        mistake="落在右半时只扣除左半的长度，遗漏中间字母。",
        review="如果要求第 n 层前 k 项的字母 A 总数，还需要保存哪部分统计？",
        skills=["bits"],
        code=cpp(
            r"""
            int n, k;
            cin >> n >> k;
            cout << letter(n, k) << '\n';
        """,
            prelude=r"""
            char letter(int n, int k) {
                int middle = 1 << (n - 1);
                if (k == middle) return static_cast<char>('A' + n - 1);
                if (k < middle) return letter(n - 1, k);
                return letter(n - 1, k - middle);  // 扣除左半与中心
            }
        """,
        ),
    ),
    "backtracking": exercise(
        "prime-council",
        "小组编号的特殊和",
        25,
        statement="有 n 名学员，每人持有一个正整数标记。选出恰好 k 名组成小组。若所选标记之和为素数，就能得到特殊徽章。不同成员集合分别计数，相同人选换次序仍算同一组。求能得到徽章的组数。",
        input="首行 n k。第二行 n 个正整数标记。",
        output="一个整数表示组数。",
        constraints="1 ≤ k ≤ n ≤ 17，1 ≤ 每个标记 ≤ 500。",
        samples=[case("样例 1", "4 2\n1 2 3 4", "4", "四个组合的标记和分别是 3、5、5、7。")],
        tests=[
            case("一人", "3 1\n1 4 7", "1", "1 和 4 不是素数。"),
            case("相同标记", "4 3\n1 1 1 1", "4", "任取三人均符合。"),
            case("完全平方数", "3 3\n10 14 25", "0", "三人之和 49 不是素数。"),
        ],
        hints=[
            "同一组学员能否只按编号递增的顺序生成一次？",
            "是否为素数只需在选满 k 人后判断，中间和为合数仍可能变为素数。",
            "递归记录 start、还需人数和当前和。选满后试除到平方根，剩余人数不足时剪枝。",
        ],
        solution=[
            "递增选择下标去掉排列造成的重复。每个分支只在人数刚好为 k 时判断一次素性。",
            "部分和不能决定最终素性，只按剩余人数不足剪枝。时间上界 O(n·2ⁿ+C(n,k)√(500k))，栈空间 O(k)。",
        ],
        mistake="部分和一旦为合数就停止，可能错过加一个数后恰好成为素数的方案。",
        review="哪些判定结果可以按最终的和缓存，以减少重复检查？",
        skills=["prime", "combinations"],
        code=cpp(
            r"""
            int n, k;
            cin >> n >> k;
            vector<int> a(n);
            for (int &x : a) cin >> x;
            cout << count_teams(a, 0, k, 0) << '\n';
        """,
            "vector",
            prelude=r"""
            bool prime(int x) {
                if (x < 2) return false;
                for (int d = 2; d <= x / d; ++d)
                    if (x % d == 0) return false;
                return true;
            }

            int count_teams(const vector<int>& a, int start, int need, int sum) {
                if (need == 0) return prime(sum);  // 只检查完整小组
                int n = static_cast<int>(a.size()), total = 0;
                for (int i = start; i <= n - need; ++i)
                    total += count_teams(a, i + 1, need - 1, sum + a[i]);
                return total;
            }
        """,
        ),
    ),
    "graph": exercise(
        "receiver",
        "单向通知的接收员",
        18,
        statement="团队成员编号为 1 至 n。输入若干条通知记录 u v，表示 u 主动通知过 v。接收员必须收到过其他每名成员的通知，并且从未向其他成员发出过通知。重复通知只计一次，自己给自己的记录不影响判断。求接收员编号，若不存在输出 −1。",
        input="首行 n m。接下来 m 行，每行两个整数 u v。",
        output="一个整数表示接收员编号或 −1。",
        constraints="1 ≤ n ≤ 100000，0 ≤ m ≤ 200000，1 ≤ u,v ≤ n。",
        samples=[
            case("样例 1", "3 4\n1 2\n3 2\n3 2\n2 2", "2", "1 和 3 均通知了 2，2 没有通知其他人。")
        ],
        tests=[
            case("重复来源", "3 2\n1 2\n1 2", "-1", "同一来源两次不等于两个来源。"),
            case("只有一人", "1 0", "1", "没有其他成员需要通知。"),
            case("相互通知", "2 2\n1 2\n2 1", "-1", "双方都有对外通知。"),
        ],
        hints=[
            "先写出接收员在有向关系中应该有多少个不同来源和多少个对外终点。",
            "忽略自环，并对同向重复记录去重。",
            "用集合保存已有的 (u,v) 对。每个新对更新出度与入度，最后找入度 n−1、出度 0 的成员。",
        ],
        solution=[
            "只为互不相同的非自环有向边累计次数。所有其他人都通知了候选者等价于入度 n−1，对外没有通知等价于出度 0。",
            "两个不同候选不可能同时满足，因为他们必须互相通知。用有序集合去重，时间 O(n+m log(m+1))，空间 O(n+m)。",
        ],
        mistake="重复通知和自环都会让原始记录条数偏离不同通知者数量。",
        review="若题面保证输入无重复与自环，哪些结构可以去掉？",
        skills=["stl"],
        code=cpp(
            r"""
            int n, m;
            cin >> n >> m;
            vector<int> in(n + 1), out(n + 1);
            set<pair<int, int>> edges;
            while (m--) {
                int u, v;
                cin >> u >> v;
                if (u != v && edges.insert({u, v}).second) {  // 首次出现的有效关系
                    ++out[u];
                    ++in[v];
                }
            }
            int answer = -1;
            for (int i = 1; i <= n; ++i)
                if (in[i] == n - 1 && out[i] == 0) answer = i;
            cout << answer << '\n';
        """,
            "set utility vector",
        ),
    ),
    "dsu": exercise(
        "connected-pairs",
        "可以互访的家庭",
        25,
        statement=(
            "村里有 n 户家庭，开始时没有路。每天新增一条双向道路。若两户不同家庭之间存在一条或多条道路组成的路径，"
            "它们就能互访。每天结束后，输出能够互访的无序家庭对总数。"
        ),
        input="首行 n m。接下来 m 行，每行 u v 表示新连通的两户家庭，允许重复道路。",
        output="每一天输出一行一个整数。",
        constraints="2 ≤ n ≤ 200000，1 ≤ m ≤ 200000，1 ≤ u,v ≤ n，u ≠ v。",
        samples=[
            case("样例 1", "4 4\n1 2\n3 4\n2 3\n1 4", "1\n2\n6\n6", "两组各两户合并时，新增四对。")
        ],
        tests=[
            case("重复道路", "3 3\n1 2\n2 1\n1 2", "1\n1\n1", "原本已经能互访的两组不会产生新对。"),
            case("依次长大", "5 4\n1 2\n2 3\n3 4\n4 5", "1\n3\n6\n10", "每次把一户新家庭接入现有组。"),
        ],
        hints=[
            "新路两端若已经可以互相到达，答案会怎样？",
            "若两端原来分别位于 a 户、b 户的集合中，只有一边各取一户的配对是新增的。",
            "找到不同根后，答案加 size[x]×size[y]，再合并并更新大小。",
        ],
        solution=[
            "两个原本不同的连通块连接后，每一户都能访问对侧的所有人，新增对数是两块大小的乘积。",
            "用按大小合并与路径压缩维护代表，合并之前先用长整数累计贡献。时间 O(n+mα(n))，空间 O(n)。",
        ],
        mistake="合并后再读取两个集合的大小，可能读到已经合并的总数。",
        review="若改问还不能互访的家庭对数，怎样从已有结果直接求出？",
        skills=["counting", "integers"],
        code=cpp(
            r"""
            int n, m;
            cin >> n >> m;
            vector<int> p(n + 1);
            vector<long long> size(n + 1, 1);
            for (int i = 1; i <= n; ++i) p[i] = i;
            long long answer = 0;
            while (m--) {
                int u, v;
                cin >> u >> v;
                int a = root(p, u), b = root(p, v);
                if (a != b) {
                    if (size[a] < size[b]) swap(a, b);
                    answer += size[a] * size[b];  // 先记录新跨组对数
                    p[b] = a;
                    size[a] += size[b];
                }
                cout << answer << '\n';
            }
        """,
            "vector utility",
            prelude=r"""
            int root(vector<int>& p, int u) {
                if (p[u] != u) p[u] = root(p, p[u]);
                return p[u];
            }
        """,
        ),
    ),
    "tree": exercise(
        "tallest-level",
        "信号最后一层",
        22,
        statement="网络是一棵 n 个点的无向树。起点 r 在第 0 秒收到信号，每过一秒信号沿一条边传到相邻点。每条边耗时相同。求所有点最早都收到信号的时刻，以及恰在这个时刻第一次收到的点数。",
        input="首行 n r。接下来 n−1 行每行两个整数 u v 表示树边。",
        output="一行两个整数，依次为时刻和点数。",
        constraints="1 ≤ n ≤ 200000，所有点编号在 1 到 n 之间，输入保证为树。",
        samples=[case("样例 1", "5 1\n1 2\n1 3\n3 4\n3 5", "2 2", "第 2 秒最后两个点 4、5 收到信号。")],
        tests=[
            case("只有根", "1 1", "0 1", "起点在第 0 秒已经收到信号。"),
            case("链中起点", "5 3\n1 2\n2 3\n3 4\n4 5", "2 2", "两端一样远。"),
            case("单个最深叶", "4 2\n1 2\n2 3\n3 4", "2 1", "叶子不一定在同一层。"),
        ],
        hints=[
            "以信号起点为根，沿唯一路径给每个点标上深度。",
            "统计的是最大深度和这层的点数，不能只数所有叶子。",
            "先求 depth，遇到更大深度就把计数重设为 1，相等则累加。",
        ],
        solution=[
            "树中从根到每个点的路径唯一，首次到达时间恰等于沿途边数。最后一批顶点就是深度最大的一层。",
            "一次遍历传播深度，再统计最大值和频数。时间与空间 O(n)。",
        ],
        mistake="根只有一条相邻边时，也不能把起点当作最终接收信号的最深叶子。",
        review="若每条边延迟不同但非负，树的唯一路径性质还能怎样利用？",
        skills=["bfs"],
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
            vector<int> depth(n + 1, -1);
            queue<int> q;
            depth[root] = 0;
            q.push(root);
            while (!q.empty()) {
                int u = q.front();
                q.pop();
                for (int v : g[u]) {
                    if (depth[v] != -1) continue;
                    depth[v] = depth[u] + 1;
                    q.push(v);
                }
            }
            int deepest = 0, count = 0;
            for (int i = 1; i <= n; ++i) {
                if (depth[i] > deepest) {
                    deepest = depth[i];
                    count = 0;  // 更深的一层出现，重设计数
                }
                if (depth[i] == deepest) ++count;
            }
            cout << deepest << ' ' << count << '\n';
        """,
            "queue vector",
        ),
    ),
    "shortest": exercise(
        "dispatch",
        "离救援站最短的时间",
        30,
        statement=(
            "n 个地点之间有 m 条双向公路，沿每条公路行驶需要非负的时间。k 个地点设有救援站。"
            "每次只有一个地点发生求助，各次互不影响。求每个地点能等到任意救援站派车到达的最短时间。"
            "若没有任何救援站可以到达，输出 −1。"
        ),
        input="第一行 n m k。第二行 k 个不同的救援站编号。接下来 m 行，每行 u v w 表示一条耗时 w 的双向路。",
        output="从编号 1 至 n，每个地点输出一行最短时间或 −1。",
        constraints="1 ≤ k ≤ n ≤ 100000，0 ≤ m ≤ 200000，1 ≤ u,v ≤ n，0 ≤ w ≤ 10⁹。允许重边。",
        samples=[
            case(
                "样例 1",
                "5 4 2\n1 5\n1 2 4\n2 3 2\n3 4 7\n4 5 1",
                "0\n4\n6\n1\n0",
                "3 号地点由 1 号站出车只要 6，5 号站需要 8。",
            )
        ],
        tests=[
            case("全为救援站", "3 0 3\n3 1 2", "0\n0\n0", "本站无需行驶。"),
            case("零权边与孤岛", "4 2 1\n2\n1 2 0\n1 3 7", "0\n0\n7\n-1", "不同地点也可能零时间抵达。"),
            case(
                "较远站更快", "4 3 2\n1 4\n1 2 9\n4 3 1\n3 2 1", "0\n2\n1\n0", "最少边数不一定最省时。"
            ),
        ],
        hints=[
            "如果每个救援站都已经在第 0 分钟准备好，初始候选中应该放哪些点？",
            "想象增加一个虚拟起点，用零代价连接所有救援站。",
            "把所有站点的 dist 设为 0 并一起入小根堆，按非负最短路更新其他位置。",
        ],
        solution=[
            "把虚拟源点连到每个站的边权设为 0。这样任一条路径都从某个实际站出发，取最小值即最早到达时间。",
            "无需真的建立虚拟源，只要全部站点以费用 0 入堆，按未过期的最低报价继续扩展。时间 O((n+m) log(n+m+1))，空间 O(n+m)。",
        ],
        mistake="先从第一站跑完后永久锁定已访问点，可能挡住来自另一站的更短路径。",
        review="若不同站点各有准备时间，应把哪一组初值换掉？",
        code=cpp(
            r"""
            int n, m, k;
            cin >> n >> m >> k;
            const long long inf = 1LL << 60;
            vector<long long> dist(n + 1, inf);
            using Item = pair<long long, int>;
            priority_queue<Item, vector<Item>, greater<Item>> pq;
            while (k--) {
                int s;
                cin >> s;
                dist[s] = 0;
                pq.push({0, s});  // 所有救援站同时准备
            }
            vector<vector<pair<int, int>>> g(n + 1);
            while (m--) {
                int u, v, w;
                cin >> u >> v >> w;
                g[u].push_back({v, w});
                g[v].push_back({u, w});
            }
            while (!pq.empty()) {
                auto [d, u] = pq.top();
                pq.pop();
                if (d != dist[u]) continue;
                for (auto [v, w] : g[u]) {
                    if (d + w < dist[v]) {
                        dist[v] = d + w;
                        pq.push({dist[v], v});
                    }
                }
            }
            for (int i = 1; i <= n; ++i)
                cout << (dist[i] == inf ? -1 : dist[i]) << '\n';
        """,
            "functional queue utility vector",
        ),
    ),
}
