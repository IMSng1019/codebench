"""Mixed transfer tasks for the first core algorithms."""

from .schema import case, cpp, exercise

EXTRA_BASIC = {
    "simulation": exercise(
        "compass",
        "地面巡线车",
        15,
        statement=(
            "小车从坐标 (0,0) 出发，初始朝北。L 表示原地左转 90 度，R 表示原地右转 90 度，F 表示前进一步。"
            "东为 x 正方向，北为 y 正方向。执行全部指令后，输出最终坐标。"
        ),
        input="一行由 L、R、F 组成的指令序列。",
        output="一行两个整数 x y。",
        constraints="指令数为 1 至 200000。",
        samples=[case("样例 1", "FFRFLF", "1 3", "先向北走两格，再向东一格、向北一格。")],
        tests=[
            case("初次左转", "LFF", "-2 0", "从朝北向左转会面向西。"),
            case("整圈", "FRFRFRFR", "0 0", "走完四条边回到原点。"),
            case("只转向", "LRR", "0 0", "转向指令不改变位置。"),
        ],
        hints=[
            "把当前朝向也作为状态，左转时只改变朝向。",
            "按北、东、南、西编号，转一圈后回到原编号。",
            "方向编号 d 从 0 开始，R 用 (d+1)%4，L 用 (d+3)%4，F 加入对应位移。",
        ],
        solution=[
            "按顺时针给四个方向编号，分别保存横纵坐标的单位变化。",
            "逐条处理，每条只修改朝向或坐标之一。时间 O(指令数)，除输入外空间 O(1)。",
        ],
        mistake="在 d=0 时用 (d−1)%4 得到负余数，不能作下标。",
        review="如果同一秒还允许一条转向命令，怎样明确操作顺序？",
        skills=["modulo"],
        code=cpp(
            r"""
            string commands;
            cin >> commands;
            int x = 0, y = 0, d = 0;
            int dx[] = {0, 1, 0, -1}, dy[] = {1, 0, -1, 0};
            for (char c : commands) {
                if (c == 'L') d = (d + 3) % 4;  // 避免负下标
                else if (c == 'R') d = (d + 1) % 4;
                else {
                    x += dx[d];
                    y += dy[d];
                }
            }
            cout << x << ' ' << y << '\n';
        """,
            "string",
        ),
    ),
    "enumeration": exercise(
        "podium",
        "三层展台",
        18,
        statement="展台由低、中、高三层组成，高度是互不相同的正整数，且任意一层不能高于 M。三层高度之和必须恰好为 S。求有多少种不同的高度组合。",
        input="一行两个整数 M S。",
        output="一个非负整数表示组合数。",
        constraints="1 ≤ M ≤ 3000，1 ≤ S ≤ 9000。",
        samples=[case("样例 1", "6 9", "3", "三种高度依次为 (1,2,6)、(1,3,5)、(2,3,4)。")],
        tests=[
            case("只有两种高度", "2 4", "0", "不能用等高的两层。"),
            case("唯一极限", "3 6", "1", "只能取 1、2、3。"),
            case("顶端不足", "5 15", "0", "最大的三种不同高度也只能达到 12。"),
        ],
        hints=[
            "按从低到高的顺序写出 x、y、z。",
            "x 和 y 确定后，第三层已被总和唯一决定。",
            "枚举 1≤x<y≤M，令 z=S−x−y，仅在 y<z≤M 时加一。",
        ],
        solution=[
            "固定前两层后求第三层，不需要三重循环。",
            "严格递增既保证互异，也让每种组合恰好枚举一次。时间 O(M²)，空间 O(1)。",
        ],
        mistake="最后一步只检查 z≤M，会把 z≤y 的非法或重复情形也统计进去。",
        review="若允许两层同高，三个不等号应该如何修改？",
        code=cpp(r"""
            int m, target;
            cin >> m >> target;
            int ways = 0;
            for (int x = 1; x <= m; ++x)
                for (int y = x + 1; y <= m; ++y) {
                    int z = target - x - y;  // 最后一项由前两项决定
                    if (y < z && z <= m) ++ways;
                }
            cout << ways << '\n';
        """),
    ),
    "sorting": exercise(
        "common-stop",
        "集合点搬运费",
        22,
        statement=(
            "仓库在同一条数轴上，每个仓库有一箱物品。需要从现有仓库中选一个作为集合点。"
            "搬运费用为每箱原坐标到集合点坐标的绝对差。求所有箱子搬到同一处的最小费用总和。"
        ),
        input="第一行 n，第二行 n 个整数坐标，可以重复。",
        output="一个整数表示最小总费用。",
        constraints="1 ≤ n ≤ 200000，所有坐标绝对值不超过 10⁹。",
        samples=[case("样例 1", "5\n1 10 4 2 2", "11", "集合点选 2，花费 1+8+2+0+0。")],
        tests=[
            case("两端", "2\n-8 3", "11", "选任一仓库费用都为 11。"),
            case("全部重合", "3\n4 4 4", "0", "不需要搬动。"),
            case(
                "大跨度",
                "4\n-1000000000 -1000000000 1000000000 1000000000",
                "4000000000",
                "总费用需要长整数。",
            ),
        ],
        hints=[
            "先把仓库按坐标排序，给最左和最右的仓库配对。",
            "对一对端点，集合点落在两者之间时总距离最小。不断给两端配对，这些区间有没有公共位置？",
            "排序后取中间值 a[n/2]，累加全部 |x−a[n/2]|。",
        ],
        solution=[
            "任意两个端点到集合点的距离和至少是两端之差，集合点在它们之间时取等。按最外到最内配对，所有区间都包含中间的仓库。",
            "若 n 是奇数，单独留下的中间仓库也无需搬动。故中间值达到所有下界之和。时间 O(n log(n+1))，空间 O(n)。",
        ],
        mistake="选择离平均数最近的点不一定使绝对距离之和最小，例如 0、0、1、2、100。",
        review="若 n 为偶数，两个中间坐标之间的任意点费用是否相同？",
        skills=["integers"],
        code=cpp(
            r"""
            int n;
            cin >> n;
            vector<long long> a(n);
            for (auto &x : a) cin >> x;
            sort(a.begin(), a.end());
            long long cost = 0;
            for (auto x : a) cost += abs(x - a[n / 2]);  // 取中间仓库
            cout << cost << '\n';
        """,
            "vector algorithm cstdlib",
        ),
    ),
    "difference": exercise(
        "shift-batches",
        "分批执行的调度单",
        32,
        statement=(
            "有 n 个初值为零的计数器和 m 条操作。第 i 条操作使编号在 [lᵢ,rᵢ] 内的每个计数器加 vᵢ。"
            "另有 k 张调度单，每张要求把操作编号从 a 到 b 的所有操作各执行一次。"
            "同一操作出现在几张单中就执行几次。求全部调度单结束后每个计数器的值。"
        ),
        input="第一行 n m k。接下来 m 行，依次给出 l r v。最后 k 行，每行两个整数 a b。",
        output="按编号输出 n 行，每行一个整数。",
        constraints="1 ≤ n,m,k ≤ 100000，1 ≤ l ≤ r ≤ n，1 ≤ a ≤ b ≤ m，−10⁶ ≤ v ≤ 10⁶。",
        samples=[
            case(
                "样例 1",
                "4 3 2\n1 2 1\n2 4 3\n3 3 -2\n1 2\n2 3",
                "1\n7\n4\n6",
                "第二条操作执行两次，其他操作各执行一次。",
            )
        ],
        tests=[
            case("只用最后一条", "3 2 1\n1 3 9\n3 3 2\n2 2", "0\n0\n2", "有的操作从未执行。"),
            case("完全重合", "1 2 3\n1 1 5\n1 1 -3\n1 2\n1 2\n1 2", "6", "两条都执行三次。"),
            case(
                "两种编号长度不同",
                "2 4 2\n1 1 1\n2 2 2\n1 2 3\n1 1 4\n2 4\n3 3",
                "10\n8",
                "处理操作编号和计数器编号要建两种大小的表。",
            ),
        ],
        hints=[
            "先别急着更新计数器。单独问每条操作总共出现了几次。",
            "第一层区间在操作编号上，第二层在计数器编号上，二者长度可以不同。",
            "给每张单在 times[a] 加一、times[b+1] 减一。前缀还原次数后，对每条操作按 v×次数做第二次差分，最后还原计数器。",
        ],
        solution=[
            "把全部调度单合并为每条操作的执行次数，用操作编号的差分表求出。",
            "对每条操作把 v 乘以次数，在计数器下标上登记一次闭区间修改。两个差分表分别预留越界后的撤销位置。时间 O(n+m+k)，空间 O(n+m)。",
        ],
        mistake="混淆操作编号和数组下标，在 m 比 n 大时尤其容易越界。乘以执行次数前就用长整数。",
        review="若原始计数器非零，应该在第几步加入初值？",
        skills=["integers"],
        code=cpp(
            r"""
            int n, m, k;
            cin >> n >> m >> k;
            vector<int> l(m + 1), r(m + 1);
            vector<long long> v(m + 1), times(m + 2), change(n + 2);
            for (int i = 1; i <= m; ++i) cin >> l[i] >> r[i] >> v[i];
            while (k--) {
                int a, b;
                cin >> a >> b;
                ++times[a];
                --times[b + 1];
            }
            for (int i = 1; i <= m; ++i) {
                times[i] += times[i - 1];  // 第一层只数操作执行次数
                long long total = v[i] * times[i];
                change[l[i]] += total;
                change[r[i] + 1] -= total;
            }
            for (int i = 1; i <= n; ++i) {
                change[i] += change[i - 1];
                cout << change[i] << '\n';
            }
        """,
            "vector",
        ),
    ),
    "counting": exercise(
        "anagram",
        "标签袋里的字母",
        15,
        statement="两个袋子各装有一些小写英文字母。可以从任一袋删去任意多个字母，剩余字母可以任意重排。要让两个袋子的字母及其出现次数完全相同，最少要删多少个？允许两边都清空。",
        input="两行，每行一串小写英文字母，分别表示两个袋子。",
        output="一个非负整数，表示两个袋子合计最少删除的字母数。",
        constraints="两个串长度均在 1 至 200000 之间。",
        samples=[case("样例 1", "abca\ncabbb", "3", "一个袋子多一个 a，另一个袋子多两个 b。")],
        tests=[
            case("本已相同", "abc\ncba", "0", "允许任意重排，位置不重要。"),
            case("完全不同", "aa\nbbb", "5", "可以删到两边都为空。"),
            case("相同字母不同数量", "zzz\nz", "2", "只记有没有这个字母是不够的。"),
        ],
        hints=[
            "单独看一个字母，想想怎样让两边数量相等。",
            "同一种字母只能留下两边数量的较小值，差额必须删除。",
            "左袋每个字符给频次数组加一，右袋减一，最后把 26 个值的绝对值相加。",
        ],
        solution=[
            "对每个字母，较多的一边至少需要删除两边计数差的绝对值。",
            "把所有差异都从多的一侧删去能达到该下界。时间 O(n+m)，额外空间 O(26)。",
        ],
        mistake="按相同位置的不同字符计数会误判只改变了顺序的袋子。",
        review="如果只能从第一个袋子中删除，什么情况下无解？",
        skills=["strings"],
        code=cpp(
            r"""
            string a, b;
            cin >> a >> b;
            int delta[26] = {};
            for (char c : a) ++delta[c - 'a'];
            for (char c : b) --delta[c - 'a'];
            int answer = 0;
            for (int x : delta) answer += abs(x);  // 两侧多出的都要删除
            cout << answer << '\n';
        """,
            "string cstdlib",
        ),
    ),
    "greedy": exercise(
        "fuel-stops",
        "沿途的补能次数",
        25,
        statement=(
            "一条直线道路从 0 到 D。汽车出发时满电，每次满电最多行驶 R 个距离单位。"
            "沿途有 n 个按坐标严格递增排列的站点，可以选择在任意站点补至满电，每次补电计一次。"
            "途中只向前行驶。求到达终点最少补电次数，无法到达输出 −1。"
        ),
        input="首行三个整数 D R n，之后 n 行每行一个整数站点坐标 x。",
        output="一个整数，表示途中最少补电次数或 −1。",
        constraints="1 ≤ D,R ≤ 10⁹，0 ≤ n ≤ 200000，0 < x < D。",
        samples=[case("样例 1", "20 8 4\n3\n7\n11\n14", "2", "可在 7 和 14 补电。")],
        tests=[
            case("全程无需补电", "5 5 0", "0", "恰好够到终点。"),
            case("无法跨过", "20 5 3\n5\n12\n15", "-1", "相邻可用位置间有无法跨过的空档。"),
            case("末段恰好", "10 5 1\n5", "1", "终点不计补电次数。"),
        ],
        hints=[
            "若在两个都能到达的站补到满电，哪个站让下一段能走得更远？",
            "把第一次补电推迟到当前能到的最远站，之后能沿用原方案更靠后的站点。",
            "把终点也作为位置。每轮找到当前位置加 R 内最远的位置，不能前进就无解，到达终点不计次数。",
        ],
        solution=[
            "若终点不能直达，任一方案都需在当前可达范围内补电。将第一站换成最远的可达站，原来已经越过的补电站可直接跳过。",
            "下一个未越过的站到新位置只会更近，因此替换不会增加补电次数。指针始终向前，时间 O(n)，保存站点 O(n)。",
        ],
        mistake="把到达终点也当作补电，会让答案多一。",
        review="若不同站点收费不一样，最少次数还能保证最低费用吗？",
        code=cpp(
            r"""
            int distance, range, n;
            cin >> distance >> range >> n;
            vector<int> x(n + 2, 0);
            for (int i = 1; i <= n; ++i) cin >> x[i];
            x[n + 1] = distance;
            int i = 0, stops = 0;
            while (i < n + 1) {
                int j = i;
                while (j + 1 <= n + 1 && x[j + 1] - x[i] <= range) ++j;
                if (j == i) {
                    stops = -1;
                    break;
                }
                i = j;
                if (i <= n) ++stops;  // 终点无需补电
            }
            cout << stops << '\n';
        """,
            "vector",
        ),
    ),
    "pointers": exercise(
        "earlier",
        "先到的候场者",
        22,
        statement="红、蓝两队各给出一份按时间非降排列的到场记录。各选一人组成一对，要求红队成员严格早于蓝队成员到场。求不同人员组合的总数，每个人可以出现在多种候选组合中。",
        input="首行 n m。第二行 n 个非降整数表示红队到达时刻，第三行 m 个非降整数表示蓝队到达时刻。",
        output="一个非负整数表示组合总数。",
        constraints="1 ≤ n,m ≤ 200000，0 ≤ 时刻 ≤ 10⁹。",
        samples=[case("样例 1", "3 3\n1 2 2\n2 3 5", "7", "三个蓝队成员分别有 1、3、3 个搭档。")],
        tests=[
            case("全部同刻", "2 3\n1 1\n1 1 1", "0", "同刻不算严格早于。"),
            case("红队更早", "3 2\n1 2 3\n4 5", "6", "每个红队成员都能与每个蓝队成员配对。"),
            case("红队全部晚到", "2 1\n3 7\n1", "0", "不需移动的指针也不能越界。"),
        ],
        hints=[
            "固定一个蓝队员，能与他配对的红队员在表中会位于哪一段？",
            "下一个蓝队员不会更早，因此红队可选的前缀不会缩短。",
            "指针 i 初始为 0，按蓝队时刻 t 递增扫描，while(i<n && a[i]<t) ++i，答案加 i。",
        ],
        solution=[
            "给每个蓝队员只统计严格早于他的红队人数，按蓝队成员分组不会重复。",
            "红队的前缀长度只增不减，两张表都只扫一遍。时间 O(n+m)，额外存储 O(n)，答案最多 nm。",
        ],
        mistake="成功配对后同时消耗两名成员，会把组合计数误写成最多不重复配对。",
        review="改成红队员不晚于蓝队员，循环条件应如何调整？",
        skills=["counting"],
        code=cpp(
            r"""
            int n, m;
            cin >> n >> m;
            vector<int> red(n);
            for (auto &t : red) cin >> t;
            int i = 0;
            long long total = 0;
            while (m--) {
                int blue;
                cin >> blue;
                while (i < n && red[i] < blue) ++i;
                total += i;  // 每个蓝队员独立计算前缀中的人数
            }
            cout << total << '\n';
        """,
            "vector",
        ),
    ),
    "window": exercise(
        "limited-kinds",
        "咖啡豆的连续样品",
        22,
        statement="一排 n 包咖啡豆按品种编号记录。试喝时只能取连续若干包，并且最多允许出现 k 种不同编号。求最多能取几包。允许取零包。",
        input="第一行 n k。第二行 n 个整数品种编号。",
        output="一个非负整数表示最多的包数。",
        constraints="1 ≤ n ≤ 200000，0 ≤ k ≤ n，1 ≤ 品种编号 ≤ n。",
        samples=[case("样例 1", "7 2\n1 2 1 3 3 3 2", "4", "可取 1、3、3、3，也可取 3、3、3、2。")],
        tests=[
            case("零种", "3 0\n1 1 2", "0", "没有任何非空选择。"),
            case("品种重复", "5 1\n1 2 2 2 1", "3", "每一种只在频数由零变正时增加种类数。"),
            case("删除最后一包", "6 2\n1 1 2 3 2 3", "4", "删掉第一个 1 后，窗口内仍保留第二个 1。"),
        ],
        hints=[
            "向右加入一包，只会保持或增加不同种类数。",
            "用每种豆子的出现次数判断何时这个品种彻底离开窗口。",
            "右端加入时频数从 0 变 1 就加种类。超 k 时移动左端，频数变 0 才减种类数。",
        ],
        solution=[
            "窗口只在种类超限时连续收缩。曾超限的左端不可能在继续扩展时恢复，因此不会漏掉更长答案。",
            "用频次数组支持常数时间加入和移出。总时间和空间 O(n)。",
        ],
        mistake="移出一包就减少种类数，忽略了窗口里可能还有同品种的其他包。",
        review="若要数所有最多 k 种的连续非空区间，固定右端后这一轮应给答案加多少？",
        skills=["counting"],
        code=cpp(
            r"""
            int n, k;
            cin >> n >> k;
            vector<int> a(n), count(n + 1);
            int left = 0, kinds = 0, best = 0;
            for (int right = 0; right < n; ++right) {
                cin >> a[right];
                if (++count[a[right]] == 1) ++kinds;
                while (kinds > k) {
                    if (--count[a[left]] == 0) --kinds;  // 最后一包离开
                    ++left;
                }
                best = max(best, right - left + 1);
            }
            cout << best << '\n';
        """,
            "algorithm vector",
        ),
    ),
    "compression": exercise(
        "paint-length",
        "路面的标线长度",
        28,
        statement=(
            "在一条直路上涂 n 段标线，每段从坐标 l 到 r，长度为 r−l。"
            "不同标线可以重叠，重叠部分只计算一次。求实际被涂色的总长度。"
        ),
        input="第一行 n。随后 n 行每行两个整数 l r。",
        output="一个非负整数表示总长度。",
        constraints="1 ≤ n ≤ 100000，−10¹² ≤ l < r ≤ 10¹²。",
        samples=[
            case("样例 1", "3\n1 4\n2 9\n15 16", "9", "第一段和第二段合在一起覆盖 8，第三段长 1。")
        ],
        tests=[
            case("共端点", "2\n-2 0\n0 5", "7", "端点不单独贡献一个长度单位。"),
            case("完全嵌套", "3\n1 8\n2 3\n4 8", "7", "重叠不能重复统计。"),
            case(
                "大坐标", "1\n-1000000000000 1000000000000", "2000000000000", "排名差不能代替实际距离。"
            ),
        ],
        hints=[
            "哪些坐标之间的涂色状态一定保持不变？",
            "收集所有端点，相邻端点之间的整段要么被覆盖，要么未被覆盖。",
            "排序去重所有端点，在 l 的排名加一、r 的排名减一，扫过覆盖为正的每个间隔时累加真实坐标差。",
        ],
        solution=[
            "只可能在输入区间端点处改变覆盖数量。按坐标排序去重，将端点之间的区间作为最小统计单位。",
            "用标记累计覆盖数，按原坐标差计算长度。时间 O(n log(n+1))，空间 O(n)。也可以排序后逐段合并。",
        ],
        mistake="直接累加每段的压缩排名差，无法分辨很短与很长的间隔。",
        review="若要统计至少被涂两次的总长度，最后一轮应该修改哪个条件？",
        skills=["difference"],
        code=cpp(
            r"""
            int n;
            cin >> n;
            vector<pair<long long, long long>> ranges(n);
            vector<long long> x;
            for (auto &[l, r] : ranges) {
                cin >> l >> r;
                x.push_back(l);
                x.push_back(r);
            }
            sort(x.begin(), x.end());
            x.erase(unique(x.begin(), x.end()), x.end());
            vector<int> diff(x.size(), 0);
            for (auto [l, r] : ranges) {
                ++diff[lower_bound(x.begin(), x.end(), l) - x.begin()];
                --diff[lower_bound(x.begin(), x.end(), r) - x.begin()];
            }
            int cover = 0;
            long long length = 0;
            for (size_t i = 0; i + 1 < x.size(); ++i) {
                cover += diff[i];
                if (cover > 0) length += x[i + 1] - x[i];  // 原坐标的实际间隔
            }
            cout << length << '\n';
        """,
            "algorithm vector utility",
        ),
    ),
    "bits": exercise(
        "unpaired-ticket",
        "缺少副联的票根",
        15,
        statement="票箱中只有一个编号恰好出现一次，其他编号都恰好出现两次。求只出现一次的编号。请尽量只保留固定数量的变量。",
        input="第一行 n。第二行 n 个非负整数编号。",
        output="一个非负整数表示唯一的票根编号。",
        constraints="1 ≤ n ≤ 199999，n 为奇数，0 ≤ 编号 < 2⁶⁰，输入满足题意。",
        samples=[case("样例 1", "5\n8 4 9 8 4", "9", "两个 8 和两个 4 各成一对。")],
        tests=[
            case("唯一为零", "3\n5 0 5", "0", "0 也是合法编号。"),
            case("高位编号", "1\n576460752303423488", "576460752303423488", "编号需要 64 位。"),
            case("交错出现", "7\n1 2 3 4 3 1 4", "2", "相同编号不一定相邻。"),
        ],
        hints=[
            "回想某个二进制位连续翻转两次的结果。",
            "相同编号在每一位上贡献相同，一对可以彼此抵消。",
            "令 ans=0，对每个读取的 x 做 ans ^= x。",
        ],
        solution=[
            "按位异或满足交换和结合。相同的两个数异或为 0，0 与任意数异或保持原值。",
            "将成对出现的值抵消后只剩唯一单项。时间 O(n)，空间 O(1)。",
        ],
        mistake="用普通加法或按位或不能得到成对抵消的效果。",
        review="若有两个不同编号都只出现一次，单个异或结果还能直接确定两个值吗？",
        code=cpp(r"""
            int n;
            cin >> n;
            unsigned long long answer = 0;
            while (n--) {
                unsigned long long x;
                cin >> x;
                answer ^= x;  // 成对的每一位贡献偶数次翻转
            }
            cout << answer << '\n';
        """),
    ),
}
