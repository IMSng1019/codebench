"""Fresh questions on arithmetic, text processing and repeated choices."""

from .schema import case, cpp, exercise

EXTRA_MATH = {
    "division": exercise(
        "low-temperature",
        "向下取整的温差",
        12,
        statement=(
            "每条记录给出总温差 x 和经过的 d 天。求数学意义上不超过平均每日温差 x/d 的最大整数。"
            "总温差可以为负。"
        ),
        input="首行 q。其后 q 行每行两个整数 x d。",
        output="每条记录一行，输出向下取整结果。",
        constraints="1 ≤ q ≤ 200000，−10¹⁸ ≤ x ≤ 10¹⁸，1 ≤ d ≤ 10⁹。",
        samples=[
            case(
                "样例 1",
                "4\n7 3\n-7 3\n-9 3\n0 5",
                "2\n-3\n-3\n0",
                "−7/3 位于 −3 和 −2 之间，向下取 −3。",
            )
        ],
        tests=[
            case("负的小数", "2\n-1 9\n1 9", "-1\n0", "向零截断和向下取整在负小数处不同。"),
            case(
                "恰好整除",
                "2\n-1000000000000000000 1\n15 5",
                "-1000000000000000000\n3",
                "整除后不能再多减一。",
            ),
        ],
        hints=[
            "在数轴上标出 −1/3 的位置，以及不超过它的最大整数。",
            "C++ 整数商向零靠近，只有负数且未整除时它才比目标多 1。",
            "先计算 x/d，再在 x%d<0 时把商减一。",
        ],
        solution=[
            "因为分母为正，余数为负时恰好对应负的非整数商。向零截断的结果要再向左移动一格。",
            "其余情况直接保留整数商。共 O(q) 时间，O(1) 额外空间。",
        ],
        mistake="只检查 x<0 而不看余数，会把负的整数商也错误减一。",
        review="若改成数学意义上的向上取整，什么情况下需要把商加一？",
        code=cpp(r"""
            int q;
            cin >> q;
            while (q--) {
                long long x, d;
                cin >> x >> d;
                long long quotient = x / d;
                if (x % d < 0) --quotient;  // 负的非整数商才要修正
                cout << quotient << '\n';
            }
        """),
    ),
    "prime": exercise(
        "prime-window",
        "连续号码里的特殊号",
        18,
        statement="在闭区间 [L,R] 的全部整数号码中，求素数的数量，以及其中最小的素数。若没有素数，第二项输出 −1。",
        input="一行整数 L R。",
        output="一行两个整数，先输出数量，后输出最小素数或 −1。",
        constraints="0 ≤ L ≤ R ≤ 10⁷，R−L ≤ 1000。",
        samples=[case("样例 1", "8 19", "4 11", "四个素数是 11、13、17、19。")],
        tests=[
            case("没有素数", "24 28", "0 -1", "25 的因数 5 正好是其平方根。"),
            case("含零和一", "0 2", "1 2", "区间两端都要检查。"),
            case("单个素数", "97 97", "1 97", "左右端点可以相等。"),
        ],
        hints=[
            "区间最多只有多少个候选？",
            "按升序检查每个数是否存在 2 至平方根之间的因数。首次通过时记录号码。",
            "count 初始为 0，first 初始为 −1。遍历 x=L..R，若素数就累计并仅在第一次赋值 first。",
        ],
        solution=[
            "区间长度较小，逐个试因数即可。一个数可写成两个大于 1 的整数之积时，较小者一定不超过平方根。",
            "升序中首个通过的编号最小。令 k=R−L+1，时间 O(k√(R+1))，额外空间 O(1)。",
        ],
        mistake="把 1 当作素数，或把最小值无条件覆盖成最后一个素数。",
        review="若原区间变得很长，逐个寻找因数会有哪些重复工作？",
        code=cpp(r"""
            int l, r;
            cin >> l >> r;
            int count = 0, first = -1;
            for (int x = l; x <= r; ++x) {
                bool prime = x >= 2;
                for (int d = 2; prime && d <= x / d; ++d)
                    if (x % d == 0) prime = false;
                if (prime) {
                    if (count == 0) first = x;  // 升序中的第一个
                    ++count;
                }
            }
            cout << count << ' ' << first << '\n';
        """),
    ),
    "gcd": exercise(
        "uniform-markers",
        "等距路灯的间距",
        20,
        statement=(
            "一排旧路灯的整数坐标已按严格递增给出。要在相邻路灯之间新增若干路灯，使所有相邻灯的距离相等。"
            "旧灯不能移动，最左、最右端点不变，新增灯也必须位于整数坐标。求最少需要新增多少盏。"
        ),
        input="首行 n。第二行 n 个严格递增整数坐标。",
        output="一个非负整数表示最少新增数量。",
        constraints="2 ≤ n ≤ 200000，−10¹² ≤ 坐标 ≤ 10¹²。",
        samples=[
            case(
                "样例 1", "4\n1 7 11 19", "6", "相邻距离为 6、4、8，可统一为 2。最终十盏，需要加六盏。"
            )
        ],
        tests=[
            case("已经等距", "3\n2 7 12", "0", "原点位置不影响结果。"),
            case("互质间距", "3\n-1 1 4", "3", "间距 2、3 的最大共同单位为 1。"),
            case("只有两盏", "2\n-1000000000000 1000000000000", "0", "原本就只有一个间隔。"),
        ],
        hints=[
            "任一原有间隔都要被同样长的整数小段铺满。",
            "想少放灯就要让统一间距尽量大。",
            "求所有相邻差的 gcd 为 g。最终灯数等于 (最后坐标−最初坐标)/g+1，再减去 n。",
        ],
        solution=[
            "统一间距必须是每个旧间隔的公约数。选择最大的公约数可以同时保持所有旧位置，并使新增数量最少。",
            "一遍扫描求相邻差的最大公约数，再算总段数。时间 O(n log(跨度+1))，空间 O(1)。",
        ],
        mistake="直接对原坐标求最大公约数，会错误要求路灯位置与坐标原点对齐。",
        review="若把所有坐标都加上相同常数，结果是否应该改变？",
        code=cpp(
            r"""
            int n;
            long long first;
            cin >> n >> first;
            long long previous = first, gap = 0;
            for (int i = 1; i < n; ++i) {
                long long x;
                cin >> x;
                gap = gcd(gap, x - previous);  // 只比较相邻差
                previous = x;
            }
            cout << (previous - first) / gap + 1 - n << '\n';
        """,
            "numeric",
        ),
    ),
    "modulo": exercise(
        "whole-weeks",
        "整轮累计的时长",
        22,
        statement="给定连续 n 个时段的非负时长。选择一个非空连续片段，若总时长恰好是周期 m 的整数倍，就称为完整片段。求所有不同起止位置的完整片段数量。总时长为零也合法。",
        input="第一行 n m。第二行 n 个非负整数时长。",
        output="一个整数表示片段总数。",
        constraints="1 ≤ n,m ≤ 200000，时长不超过 10⁹。",
        samples=[case("样例 1", "4 3\n1 2 3 1", "4", "完整区间为 [1,2]、[1,3]、[3,3]、[2,4]。")],
        tests=[
            case("唯一零", "1 9\n0", "1", "零是任意正整数的倍数。"),
            case("周期一", "4 1\n7 3 8 1", "10", "所有非空片段都满足。"),
            case("没有整轮", "3 9\n1 1 1", "0", "不存在时不能把空区间计入。"),
        ],
        hints=[
            "把一段的和表示成两个累计时长之差。",
            "两个数的差是 m 的倍数，当且仅当它们除以 m 的余数相同。",
            "先令 cnt[0]=1 表示空前缀。扫描时更新 r=(r+x)%m，累加 cnt[r] 后再给 cnt[r] 加一。",
        ],
        solution=[
            "对每个右端点，合法左端点对应于之前与当前前缀同余的所有前缀。空前缀表示从第一项开始。",
            "按较晚的前缀分组，频次数组累计，先查询后插入可排除空区间。时间 O(n+m)，空间 O(m)。",
        ],
        mistake="漏掉最初的零余数会漏算前缀本身，先插入再查询则会多算零长度区间。",
        review="若时长允许为负，余数作为下标前应怎样处理？",
        skills=["prefix", "counting"],
        code=cpp(
            r"""
            int n, m;
            cin >> n >> m;
            vector<int> freq(m, 0);
            freq[0] = 1;  // 空前缀
            int r = 0;
            long long ans = 0;
            while (n--) {
                int x;
                cin >> x;
                r = (r + x) % m;
                ans += freq[r];
                ++freq[r];
            }
            cout << ans << '\n';
        """,
            "vector",
        ),
    ),
    "combinations": exercise(
        "camera-triples",
        "三种镜头各选一台",
        18,
        statement=(
            "一排相机只分 A、B、C 三种镜头。选择三个不同位置 i<j<k，要求第 i 台是 A、第 j 台是 B、第 k 台是 C。"
            "中间可以跳过其他相机。求选择方法数。"
        ),
        input="一行仅含 A、B、C 的非空字符串，表示镜头顺序。",
        output="一个非负整数表示方案数。",
        constraints="1 ≤ 字符串长度 ≤ 200000。",
        samples=[case("样例 1", "AABCBC", "6", "两个 B 分别提供 2×2 和 2×1 种选择。")],
        tests=[
            case("方向相反", "CCBBAA", "0", "有三种镜头也不保证顺序正确。"),
            case("成段重复", "AAABBBCC", "18", "每个 B 左边有 3 个 A，右边有 2 个 C。"),
            case("没有中间项", "AAC", "0", "每一种选择都必须有一个 B。"),
        ],
        hints=[
            "只固定三件中的中间那件。",
            "对每个 B，左边可选的 A 与右边可选的 C 彼此独立。",
            "预先统计全部 C。再从左往右扫描，遇 C 从右侧数量扣除，遇 A 增加左侧数量，遇 B 累加左 A 数乘右 C 数。",
        ],
        solution=[
            "每个合法三元组都有唯一的中间 B。固定这个位置，左右选择互不影响，乘法原理给出该 B 的贡献。",
            "初始化右侧总数，扫描一遍维护左右计数。总时间 O(n)，除字符串外空间 O(1)，答案使用长整数。",
        ],
        mistake="直接把 A、B、C 的总数相乘，没有限制先后顺序。",
        review="若把 A 和 C 的顺序交换，最少需要修改哪些计数规则？",
        skills=["strings"],
        code=cpp(
            r"""
            string s;
            cin >> s;
            long long left = 0, right = 0, total = 0;
            for (char c : s) right += c == 'C';
            for (char c : s) {
                if (c == 'A') ++left;
                if (c == 'C') --right;
                if (c == 'B') total += left * right;  // 唯一的中间位置
            }
            cout << total << '\n';
        """,
            "string",
        ),
    ),
    "strings": exercise(
        "word-length",
        "最长的一段单词",
        15,
        statement="给定一行文本，仅有小写英文字母和普通空格。连续的一段字母构成一个单词。输出最长单词，长度相同时保留最先出现的一个。若没有单词则输出 EMPTY。",
        input="一整行文本，可以有前导、尾随或连续空格。",
        output="一个单词或 EMPTY。",
        constraints="文本长度 1 到 200000。",
        samples=[
            case("样例 1", "  red  apple grape  ", "apple", "apple 和 grape 等长，先出现的保留。")
        ],
        tests=[
            case("单字符", "a", "a", "末尾没有空格也需结算。"),
            case("只有空格", "   ", "EMPTY", "原文存在但没有单词。"),
            case("末尾最长", "at  the station", "station", "文本结束可当作单词边界。"),
        ],
        hints=[
            "按整行读取，观察每个字母连续段什么时候开始与结束。",
            "单词结束于空格或文本末尾，相同长度不能覆盖较早结果。",
            "可在末尾补一个空格。记录上个分隔位置后继 start，遇空格时比较 i−start 与 best，再令 start=i+1。",
        ],
        solution=[
            "补一个终止空格统一最后一个单词的处理。每次遇空格时，上一段的起点和长度都已知。",
            "只在严格更长时记录起点与长度，最后取一次子串。时间 O(n)，除输入输出外空间 O(1)。",
        ],
        mistake="用 cin 只读取第一个词，或者忘记没有尾随空格的末词。",
        review="若长度相同时要输出最后一个单词，应该调整哪个比较条件？",
        code=cpp(
            r"""
            string s;
            getline(cin, s);
            s.push_back(' ');  // 给末尾单词设置统一的结束标记
            size_t start = 0, best = 0, pos = 0;
            for (size_t i = 0; i < s.size(); ++i) {
                if (s[i] != ' ') continue;
                if (i - start > best) {
                    best = i - start;
                    pos = start;
                }
                start = i + 1;
            }
            cout << (best ? s.substr(pos, best) : "EMPTY") << '\n';
        """,
            "string",
        ),
    ),
    "unbounded": exercise(
        "postage",
        "邮资组合的种数",
        25,
        statement=(
            "有 n 种互不相同的邮票面额，每种数量充足。求凑出恰好 S 元的方案数，对 1000000007 取余。"
            "同一种面额张数全部相同就算一种方案，摆放先后不影响方案。S 为 0 时可以不买，记为一种。"
        ),
        input="第一行 n S。第二行 n 个互不相同的正整数面额。",
        output="一个非负整数表示方案数的余数。",
        constraints="1 ≤ n ≤ 100，0 ≤ S ≤ 100000，1 ≤ 面额 ≤ 100000。",
        samples=[
            case(
                "样例 1",
                "3 5\n1 2 5",
                "4",
                "可以用一张 5，也可以分别使用 0、1 或 2 张 2，再用若干张 1 补足。",
            )
        ],
        tests=[
            case("空方案", "2 0\n3 7", "1", "零目标对应唯一的空方案。"),
            case("顺序不计", "2 3\n1 2", "2", "1+2 与 2+1 是同一种。"),
            case("不可达", "3 5\n2 4 8", "0", "无法凑出时有零种。"),
        ],
        hints=[
            "先加入第一种邮票，再加入下一种。不要按拿取的先后来计数。",
            "对于当前面额 c，凑 s 的方案分为不用它和至少用一张。后者去掉一张 c 可以对应凑 s−c 的方案。",
            "令 ways[0]=1。面额在外层，金额从 c 正序到 S，累加 ways[s−c] 并取余。",
        ],
        solution=[
            "固定面额顺序逐类处理。当前轮较小金额已允许使用当前邮票，所以正序转移能重复取用。",
            "每一种数量分配只在其面额集合中计算一次。时间 O(nS)，空间 O(S)。每次相加后取余，两个余数之和仍在 32 位有符号范围内。",
        ],
        mistake="若把金额放在外层，再枚举最后一张邮票，会把不同排列当成不同方案。",
        review="若规定每种邮票最多买一张，循环方向与初值哪些需要改变？",
        skills=["modulo", "combinations"],
        code=cpp(
            r"""
            int n, target;
            cin >> n >> target;
            const int mod = 1000000007;
            vector<int> ways(target + 1);
            ways[0] = 1;  // 不拿邮票是凑零的唯一方案
            while (n--) {
                int c;
                cin >> c;
                for (int s = c; s <= target; ++s)
                    ways[s] = (ways[s] + ways[s - c]) % mod;
            }
            cout << ways[target] << '\n';
        """,
            "vector",
        ),
    ),
}
