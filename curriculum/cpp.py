"""Small, focused implementation lessons. The sample code uses standard C++17."""

from .schema import CPP, case, cpp, exercise, quiz, trace, unit

functions = unit(
    "functions",
    "函数、引用与副本",
    CPP,
    12,
    requires=["indices"],
    scope="把判定、更新或求值拆成可以单独验证的小函数，决定哪些参数允许被修改。",
    keywords=[
        "函数",
        "引用",
        "传值",
        "副本",
        "int&",
        "const vector",
        "return",
        "lambda",
        "改了没有生效",
    ],
    prediction="初始 x=3。函数 add(int v) 的函数体只有 ++v。调用 add(x) 后 x 是几？改成 add(int& v) 呢？",
    answer="传值时 x 仍为 3，传引用时 x 变成 4。前者改动的是新变量，后者的 v 和 x 指向同一份数据。",
    steps=[
        "先写函数契约。输入允许哪些值，返回什么，会修改什么？例如 int twice(int x) 用 return x+x 返回结果。若没有返回值，用 void 声明并清楚说明副作用。",
        "把普通参数 `int v` 想成给同伴一张数字副本。写 `int& v` 则让对方改同一张纸。只读大型容器优先用 `const vector<int>& a`，避免每次调用复制整个数组。",
        "局部变量在一次调用中拥有自己的值。不要返回局部变量的引用，它在函数返回后就不再有效。把结果作为普通值返回，或者更新调用者交给你的有效对象。",
        "C++ 也能把短函数写在使用处。auto less = [](int a,int b){ return a<b; } 定义了一个可调用对象。空方括号表示没有捕获外部局部变量，[&] 可以按引用使用外层局部变量，要确认对象还活着。",
    ],
    proof="按值传递把实参的值用于初始化另一个对象，修改副本不改实参。引用参数绑定到原对象，因而每次修改都能在下一次调用时观察到。以一次操作前后的状态为单位就能逐步核对程序。",
    complexity="传一个整数通常只花 O(1)。按值传入带 n 个元素的普通 vector 会复制 n 个元素，若重复 q 次就有 O(nq) 的额外工作。传常量引用避免这层复制，函数体仍需另算。",
    pitfall="写 void reset(int x){ x=0; } 后调用 reset(score)，score 仍是旧值。若目标是返回新值，别忘了把返回值赋给原变量。若目标是原地修改，使用有效引用。",
    trace=trace(
        "调用|函数里的 v|外部 x",
        "起点|—|3",
        "传值后 ++v|4|3",
        "传值返回|生命周期结束|3",
        "传引用后 ++v|4|4",
    ),
    quiz=quiz(
        "只读一个包含 n 项的数组，多次调用又要避免整份复制，哪种形参最合适？",
        ["vector<int> a", "const vector<int>& a", "int a"],
        1,
        "常量引用既避免复制，又不允许通过形参修改数组。",
    ),
    guided=exercise(
        "water-tank",
        "水箱余量",
        12,
        statement="水箱有容量上限 C，开始为空。正数表示注入，负数表示取水。每次操作后，多余的水溢出，取水不足则变空。求最终水量。",
        input="首行整数 n C，第二行 n 个整数变化量。",
        output="一行，一个整数表示最终水量。",
        constraints="1 ≤ n ≤ 100000，1 ≤ C ≤ 10⁶，变化量的绝对值不超过 10⁶。",
        samples=[case("样例 1", "4 6\n5 4 -3 1", "4", "水量依次为 5、6、3、4。")],
        tests=[
            case("过度取水", "3 9\n-4 3 -8", "0", "取水后下限为 0。"),
            case("先溢出后取水", "2 5\n9 -3", "2", "被丢弃的水不能留给后续操作。"),
            case("恰好满", "1 4\n4", "4", "上界本身合法。"),
        ],
        hints=[
            "列出每次操作后水箱里真实保留的水量。",
            "把一次加减和上下界处理写成独立更新函数。",
            "函数以 int& 接收当前量，每步把量限制到 [0,C]。",
        ],
        solution=[
            "更新函数先加变化量，再处理超过容量和不足零的两种情况。",
            "传入原状态的引用，保证下一步看到已经处理过的结果。时间 O(n)，额外空间 O(1)。",
        ],
        mistake="若只修改了值参数，下一次操作看到的仍是最初的空箱。",
        review="若改为返回新水量，调用处怎样写才保留变化？",
        code=cpp(
            r"""
            int n, capacity;
            cin >> n >> capacity;
            int amount = 0;
            while (n--) {
                int delta;
                cin >> delta;
                change(amount, delta, capacity);
            }
            cout << amount << '\n';
        """,
            prelude=r"""
            void change(int& amount, int delta, int cap) {
                amount += delta;  // 直接更新调用者的水量
                if (amount < 0) amount = 0;
                if (amount > cap) amount = cap;
            }
        """,
        ),
    ),
    variants=[
        exercise(
            "exchange-bins",
            "两仓调拨",
            15,
            statement="A、B 两仓各有一批货物。每次指定从某一仓向另一仓转移 k 件，若来源库存不足则全部转移。求操作后的两仓库存。",
            input="第一行三个整数 a b q。接下来 q 行每行一个大写字母 A 或 B 和整数 k，字母表示来源仓。",
            output="一行两个整数，按 A、B 顺序输出最终库存。",
            constraints="0 ≤ a,b,k ≤ 10⁸，1 ≤ q ≤ 200000。",
            samples=[
                case("样例 1", "5 2 3\nA 3\nB 7\nA 1", "6 1", "先变为 2、5，再变成 7、0，最后为 6、1。")
            ],
            tests=[
                case("空仓", "0 2 2\nA 4\nB 1", "1 1", "空仓不能转出负库存。"),
                case(
                    "连续反向", "1 0 4\nA 1\nB 1\nA 1\nB 1", "1 0", "反向操作时来源与目的需要一同交换。"
                ),
            ],
            hints=[
                "先手算一笔超过库存的调拨。",
                "一次操作会同时改变两个变量。把两仓带入同一个函数，交换参数就能反向调拨。",
                "取 m=min(来源,k)，给来源减 m、目的加 m。两个引用参数都要生效。",
            ],
            solution=[
                "调拨量取申请数与原库存的较小值。先算出实际量，避免用更新后的库存再次算。",
                "两仓分别减加同一个数，每次都保持库存和不变。总时间 O(q)，额外空间 O(1)。",
            ],
            mistake="给来源减去实际数量，目的却加上申请数量，会凭空增加货物。",
            review="怎样用一次操作前后的库存之和检查你的函数？",
            code=cpp(
                r"""
            int a, b, q;
            cin >> a >> b >> q;
            while (q--) {
                char from;
                int k;
                cin >> from >> k;
                if (from == 'A') transfer(a, b, k);
                else transfer(b, a, k);
            }
            cout << a << ' ' << b << '\n';
        """,
                "algorithm",
                prelude=r"""
            void transfer(int& from, int& to, int k) {
                int actual = min(from, k);  // 先冻结本次调拨量
                from -= actual;
                to += actual;
            }
        """,
            ),
        )
    ],
)

stl = unit(
    "stl",
    "容器、迭代器与常用算法",
    CPP,
    15,
    requires=["functions", "complexity"],
    scope="先确定必须支持的操作，再选顺序表、集合或键值表。用区间算法遍历、查找和修改。",
    keywords=[
        "STL",
        "vector",
        "map",
        "set",
        "pair",
        "迭代器",
        "begin()",
        "end()",
        "erase",
        "find",
        "sort",
        "lower_bound",
        "unique",
        "失效",
    ],
    prediction="记录依次为 8、3、8、5。若既想知道出现过几种编号，又要回答编号 8 出现几次，只存一个 set 够吗？",
    answer="集合里只剩 3、5、8 三个编号，看不出 8 出现了两次。改用 map 保存编号到次数的对应关系即可同时回答。",
    steps=[
        "STL 是常用标准模板组件的统称。vector 适合按位置读取和末尾追加，push_back 追加，size 取大小，空时不能取 back。pair 将两项合在一起，用 first 和 second 分别访问。",
        "set 保留有序且互异的键，insert 插入，erase 删除，count 查成员。map 给每个键再配一个值。对 map<int,int>，首次使用 freq[x] 会建立零值记录，适合 ++freq[x]。",
        "迭代器像指向元素的游标。begin() 在第一项，end() 在最后一项之后，空容器两者相等。find 未命中会得到 end()，检查后才能读取 it->second。只读不存在的键时用 find 避免插入。",
        "sort(begin,end) 把左闭右开区间排序。排好后 lower_bound 找首个不小于目标的位置，upper_bound 找首个更大的位置。unique 只把相邻的重复项压到一起，常用 erase(unique(...),end()) 真正缩短容器。",
        "vector 扩容可能让原来的指针、引用和迭代器失效。删除后要使用 erase 返回的新位置，或先保存下标、完成修改后再重新定位。",
    ],
    proof="读过前 i 条时，若每个键的计数恰为它已出现的次数，再读一个 x 只会让 x 的次数多一。因而每个键都对应真实记录，且键数正是不同编号的个数。",
    complexity="vector 随机访问 O(1)，末尾追加均摊 O(1)。含 u 个键的有序 set、map 单次查找或插入为 O(log(u+1))，保存 O(u) 项。普通数组反复线性查找最坏需 O(nq)。",
    pitfall="只记录编号 8 后，读取 freq[3] 会新增一个 3 的记录，size 从 1 变 2。若只是核对存在性，用 find。不要在 vector 扩容后继续使用之前的迭代器。",
    trace=trace(
        "读入|有序键|当前键的次数|键数", "8|8|1|1", "3|3、8|1|2", "8|3、8|2|2", "5|3、5、8|1|3"
    ),
    quiz=quiz(
        "要查看编号 9 的次数，又要求未出现时不能改变表，哪种访问合适？",
        [
            "直接读取 freq[9]",
            "先取 auto it=freq.find(9)，确认 it!=freq.end() 再读取",
            "读取 *freq.end()",
        ],
        1,
        "find 只查询，end 是不可解引用的尾后位置。下标运算可能引入一个新键。",
    ),
    guided=exercise(
        "visitor-counts",
        "进馆记录核对",
        15,
        statement="按时间给出进馆者编号，同一人可能进馆多次。查询若干编号的出现次数，最后输出实际进馆的不同人数。",
        input="首行 n q。第二行 n 个整数编号。接下来 q 行每行一个要查的编号。",
        output="先输出 q 行，每行一个次数。最后一行输出实际进馆的不同人数。",
        constraints="1 ≤ n,q ≤ 100000，0 ≤ 所有编号 ≤ 10⁹。",
        samples=[
            case("样例 1", "4 2\n8 3 8 5\n8\n7", "2\n0\n3", "编号 7 没有进馆，查询不能使人数变成 4。")
        ],
        tests=[
            case("反复查询陌生编号", "1 3\n9\n1\n2\n1", "0\n0\n0\n1", "不存在的键不能改变真实人数。"),
            case("稀疏大编号", "3 2\n1000000000 0 0\n0\n1000000000", "2\n1\n2", "不必开十亿项数组。"),
        ],
        hints=[
            "同一个编号只需要存一份信息。",
            "使用键值表保存次数。查询和登记记录的动作要分开。",
            "读入时 ++freq[x]，查询使用 find，并在 end() 时输出 0，最后取 size()。",
        ],
        solution=[
            "每条记录更新一次编号对应的计数。不同编号成为不同键。",
            "只读查询时不插入缺失键，保留表的大小。时间 O((n+q) log(n+1))，空间 O(n)。",
        ],
        mistake="查询中使用下标插入陌生编号，导致最后人数增大。",
        review="若只问是否出现过，哪个容器可以丢掉计数值？",
        code=cpp(
            r"""
            int n, q;
            cin >> n >> q;
            map<int, int> freq;
            for (int i = 0; i < n; ++i) {
                int x;
                cin >> x;
                ++freq[x];
            }
            while (q--) {
                int x;
                cin >> x;
                auto it = freq.find(x);  // 未命中也不增加键
                cout << (it == freq.end() ? 0 : it->second) << '\n';
            }
            cout << freq.size() << '\n';
        """,
            "map",
        ),
    ),
    variants=[
        exercise(
            "active-cards",
            "出入卡登记",
            18,
            statement="开始时馆内无人。每条事件为编号 x 的人入馆或离馆。重复入馆仍只算一人，未在馆内的人离馆不产生变化。每次事件后输出当前馆内最小编号，空馆输出 −1。",
            input="首行一个整数 n，随后 n 行每行一个字符 + 或 - 与非负整数 x，分别表示入馆和离馆。",
            output="每条事件后一行，输出最小编号或 −1。",
            constraints="1 ≤ n ≤ 200000，0 ≤ x ≤ 10⁹。",
            samples=[
                case("样例 1", "5\n+ 7\n+ 2\n+ 2\n- 2\n- 7", "7\n2\n2\n7\n-1", "重复入馆不增加人数。")
            ],
            tests=[
                case("空馆离开", "3\n- 5\n+ 0\n- 0", "-1\n0\n-1", "0 是合法编号。"),
                case(
                    "不存在的编号",
                    "4\n+ 9\n- 1\n+ 3\n- 9",
                    "9\n9\n3\n3",
                    "删除未出现的键不应影响其他人。",
                ),
            ],
            hints=[
                "先确定重复事件会不会产生第二份在场记录。",
                "需要去重、删除、快速找当前最小值。",
                "维护 set，按事件执行 insert 或 erase，非空时读取 *begin()。",
            ],
            solution=[
                "用有序集合表示在场人群，重复插入和删除缺失元素都不改变集合。",
                "首个元素就是最小键，读取前验证是否为空。总时间 O(n log(n+1))，空间 O(n)。",
            ],
            mistake="集合为空时仍访问第一个迭代器会出错。",
            review="若重复入馆要累计次数且每次离馆只减一次，应怎样改变保存的信息？",
            code=cpp(
                r"""
            int n;
            cin >> n;
            set<int> active;
            while (n--) {
                char op;
                int x;
                cin >> op >> x;
                if (op == '+') active.insert(x);
                else active.erase(x);
                cout << (active.empty() ? -1 : *active.begin()) << '\n';  // 先判断空集
            }
        """,
                "set",
            ),
        )
    ],
)

initialization = unit(
    "initialization",
    "初始化与多组清空",
    CPP,
    10,
    requires=["indices"],
    scope="多组输入独立处理，程序单组正确、合并多组后出现错误，或相同输入有时输出不同。",
    keywords=[
        "多组数据第二组错",
        "单组对多组错",
        "初始化",
        "未初始化",
        "memset",
        "fill",
        "clear",
        "ABA",
        "状态残留",
    ],
    prediction="第一组是 [7,7,5]，第二组是 [5]。每组问出现过的不同数字个数。若出现表一直不清空，第二组会得到什么？",
    answer="第二组仍能看到上一组的 7 和 5，可能被统计成 2。正确答案是 1。只清空最终计数而保留出现表也会出错。",
    steps=[
        "把变量分为整份输入共有的常量和仅属于一组的状态。组内计数、最大值、访问标记和容器都在新一组开始时重新建立。普通未赋值局部整数不能直接读取。",
        "用 `vector<int> seen(k,0)` 创建 k 个零。如果复用数组，`fill(a.begin(),a.end(),0)` 按元素赋值。memset 按字节填，不能指望 `memset(...,1,...)` 把所有 int 设成整数 1。",
        "容器 clear() 会把大小变为 0。要继续按下标访问，重新给定长度和初值。多次询问同一组时别在询问间把本组仍需要的内容清掉。",
        "先分别运行 A 和 B，再把输入拼成 A、B、A。两次 A 的答案都应与单独运行相同。若 A 的长度很大，B 很短，更容易暴露遗留的末尾状态。",
    ],
    proof="每组开始时若状态与单独运行这组时完全相同，且读取恰好本组的数据，后面的每次更新也完全相同。这个不依赖前一组的条件保证了结果可复现。",
    complexity="每组 n 项、状态表大小 k 时，重建并扫描需 O(n+k) 时间、O(k) 空间。许多小组共用巨大值域时，按本组大小分配或只重置实际触碰过的项。",
    pitfall="用 0 初始化最大值，输入 [−5,−3] 会错误输出 0。非空集合的最大值可以用第一项初始化。初始状态必须符合变量的数学含义。",
    trace=trace("运行顺序|本组数据|独立出现表|答案", "A|7 7 5|5、7|2", "B|5|5|1", "A|7 7 5|5、7|2"),
    quiz=quiz(
        "vector<int> v(8,1) 调用 v.clear() 之后，想让它有八个可访问的零，应该做什么？",
        ["直接访问 v[0]", "只调用 v.reserve(8)", "调用 v.assign(8,0)"],
        2,
        "clear 清掉元素，reserve 只管容量。assign 会重新建立八个值为 0 的元素。",
    ),
    guided=exercise(
        "batch-colors",
        "分批到货的颜色",
        12,
        statement="仓库每批收到若干件物品，每件有颜色编号 0 到 9。分别统计每一批有几种颜色。",
        input="第一行测试组数 T。每组一行，先给出 n，再给出 n 个颜色编号。",
        output="每组一行，输出该批的不同颜色数。",
        constraints="1 ≤ T ≤ 20000，n ≥ 1，所有组的 n 之和不超过 200000。",
        samples=[
            case("样例 1", "3\n3 7 7 5\n1 5\n3 7 7 5", "2\n1\n2", "同一批放在前后两处应得到相同结果。")
        ],
        tests=[
            case(
                "先全后少",
                "2\n10 0 1 2 3 4 5 6 7 8 9\n1 0",
                "10\n1",
                "第二组不能继承第一组的其他九种颜色。",
            ),
            case("反复同色", "3\n1 9\n2 9 9\n1 9", "1\n1\n1", "相邻组可以有相同的颜色。"),
        ],
        hints=[
            "每一批开始时，假设之前没有看过任何物品。",
            "用十个标记记录当前批次出现的颜色。",
            "在 while(T--) 里创建十个零，每件令 seen[x]=1，最后求和。",
        ],
        solution=[
            "外层只负责处理组数，内层先读本组长度和物品，标记重复出现的颜色。",
            "每组重新创建标记并求和。时间 O(Σn+10T)，额外空间 O(10)。",
        ],
        mistake="把出现表移到所有测试组之外却不重置，会把历史颜色带入下一组。",
        review="为什么只把颜色总数清零仍可能不够？",
        code=cpp(
            r"""
            int t;
            cin >> t;
            while (t--) {
                int n;
                cin >> n;
                vector<int> seen(10, 0);  // 每组独立创建
                while (n--) {
                    int x;
                    cin >> x;
                    seen[x] = 1;
                }
                int count = 0;
                for (int flag : seen) count += flag;
                cout << count << '\n';
            }
        """,
            "vector",
        ),
    ),
    variants=[
        exercise(
            "night-peaks",
            "夜间最高温",
            12,
            statement="多个观测点分别记录一夜的温度。每个点至少有一次记录。求各点自己的最高温以及达到该温度的次数。",
            input="第一行 T。每组一行，先给 n，再给 n 个整数气温。",
            output="每组一行，输出最高温和出现次数，中间一个空格。",
            constraints="1 ≤ T ≤ 10000，n ≥ 1，所有组的 n 之和不超过 200000，气温在 −100 到 100 之间。",
            samples=[case("样例 1", "2\n3 4 5 5\n3 -8 -2 -7", "5 2\n-2 1", "第二组最高温为负数。")],
            tests=[
                case(
                    "最大值更新",
                    "2\n4 1 1 3 3\n1 -100",
                    "3 2\n-100 1",
                    "出现更高气温时旧次数清零后计入当前这次。",
                ),
                case(
                    "大小组交替",
                    "3\n3 0 0 0\n1 -3\n3 0 0 0",
                    "0 3\n-3 1\n0 3",
                    "ABA 顺序检查不同测试组是否相互影响。",
                ),
            ],
            hints=[
                "把每组第一条读数当作已经看到的全部数据。",
                "更高时替换最大值并重设次数，相同才累加。",
                "读首项设 best=x、count=1，余下 n−1 项分别处理 > 与 == 两个分支。",
            ],
            solution=[
                "初始最大值来自真实记录，避免全负输入时被虚假的零盖住。",
                "本组内维护最大值和对应次数，新组重新建立。时间 O(Σn)，空间 O(1)。",
            ],
            mistake="更高时若不重置次数，旧值的出现次数会混入新纪录。",
            review="构造一个区分错误初始化和错误清空次数的两组输入。",
            code=cpp(r"""
            int t;
            cin >> t;
            while (t--) {
                int n, best;
                cin >> n >> best;  // 至少有一个真实读数
                int count = 1;
                for (int i = 1; i < n; ++i) {
                    int x;
                    cin >> x;
                    if (x > best) {
                        best = x;
                        count = 1;
                    } else if (x == best) {
                        ++count;
                    }
                }
                cout << best << ' ' << count << '\n';
            }
        """),
        )
    ],
)

precision = unit(
    "precision",
    "整数除法与浮点精度",
    CPP,
    12,
    requires=["integers"],
    scope="比值、均值、保留小数，以及两个分数的精确比较。先区分题目要格式、误差还是完全相等。",
    keywords=[
        "精度",
        "整数除法",
        "double",
        "1/2",
        "fixed",
        "setprecision",
        "误差",
        "比例得到0",
        "浮点相等",
    ],
    prediction="double a = 1 / 2 和 double b = 1.0 / 2 各得到什么？如果要输出两位小数，改变显示格式能补回丢掉的部分吗？",
    answer="a 是 0，b 是 0.5。第一句先做整数除法。显示为 0.00 不能让原来的 0 变回 0.50。",
    steps=[
        "C++ 整数除法向零截断，−3/2 得 −1。想算小数必须在除法之前转类型，比如 `static_cast<double>(sum)/n`。还要确认分母不为零。",
        "许多十进制小数在二进制浮点里不能精确表示。输出固定小数位用 fixed 与 setprecision。若题面采用容差，先看是绝对误差、相对误差还是二者满足其一，尤其核对接近零的情况。",
        "若比较 a/b 与 c/d，且 b、d 都为正，直接比较 a×d 与 c×b 就能保持精确。先用上界检查交叉乘积能否放下。分母为负时要先规范符号。",
        "若计价单位是分，可以始终保存整数分，最后再格式化。若要求恰逢一半向上取整，对非负数用整数商和余数判断，避免依赖二进制表示。",
    ],
    proof="两边同乘严格为正的 bd 不改变不等号方向，比较结果由 ad 和 cb 决定。除法前转换保留了小数部分的近似值，转型发生在整数除法之后时，余数已丢失。",
    complexity="两个固定宽度分数比较用常数时间和空间。求 n 项均值为 O(n) 时间、O(1) 额外空间。保留足够宽的整数和能避免每项先除带来的累计舍入。",
    pitfall="把 1/3 和 2/7 都算成整数 0 会误判相等。又如大数乘法先溢出，再转 double 同样无法补救。",
    trace=trace(
        "式子|除法前类型|原值|固定两位",
        "1/2|整数|0|0.00",
        "1.0/2|浮点|0.5|0.50",
        "3/4.0|浮点|0.75|0.75",
    ),
    quiz=quiz(
        "sum 为 7，n 为 2，二者都是 int。哪种表达式保存了小数部分？",
        ["double(sum/n)", "sum/n*1.0", "double(sum)/n"],
        2,
        "第三种先把分子转换成浮点数。前两种都先得到整数 3。",
    ),
    guided=exercise(
        "quarter-scores",
        "四次观测的均值",
        10,
        statement="给出四次整数观测，求算术平均值，固定输出两位小数。",
        input="一行四个整数。",
        output="一行，均值保留两位小数，即使是整数也要补零。",
        constraints="每个数在 −10⁹ 到 10⁹ 之间。",
        samples=[case("样例 1", "0 1 0 1", "0.50", "两次为 1，平均是二分之一。")],
        tests=[
            case("负数", "-1 -2 -3 -3", "-2.25", "负平均数也有小数。"),
            case(
                "大整数",
                "1000000000 1000000000 1000000000 1000000000",
                "1000000000.00",
                "均值未越界，总和可能越界。",
            ),
            case("恰好零", "3 1 -3 -1", "0.00", "整数结果需要显示两位小数。"),
        ],
        hints=[
            "四个整数的和最多有多大？",
            "用足够宽的整数先相加，再除以浮点数 4.0。",
            "输出流设置 fixed 和 setprecision(2)，再输出 sum/4.0。",
        ],
        solution=[
            "先用长整数累加，单次转换为浮点数后除以 4。",
            "四分之一可在二进制中精确表示，本题范围内不存在半分舍入争议。时间和额外空间都是 O(1)。",
        ],
        mistake="setprecision(2) 单独使用时默认控制有效数字位数，需要同时设置 fixed。",
        review="为何先求和再除优于把四个整数分别做整数除法？",
        code=cpp(
            r"""
            long long sum = 0;
            for (int i = 0; i < 4; ++i) {
                int x;
                cin >> x;
                sum += x;
            }
            cout << fixed << setprecision(2) << sum / 4.0 << '\n';  // 除法前已是浮点运算
        """,
            "iomanip",
        ),
    ),
    variants=[
        exercise(
            "ratio-order",
            "投篮命中率",
            12,
            statement="两支队伍的命中数与投篮总数已知。比较精确命中率。第一队更高输出 A，第二队更高输出 B，相等输出 E。",
            input="一行四个整数 a b c d，依次为第一队命中数、总数，第二队命中数、总数。",
            output="仅一个大写字母 A、B 或 E。",
            constraints="1 ≤ b,d ≤ 10⁹，0 ≤ a ≤ b，0 ≤ c ≤ d。",
            samples=[case("样例 1", "1 3 2 7", "A", "第一队的命中率略高。")],
            tests=[
                case("等值分数", "2 6 3 9", "E", "写法不同也可能表示同一比率。"),
                case(
                    "非常接近", "999999998 999999999 999999999 1000000000", "B", "两边交叉相乘只差 1。"
                ),
                case("零命中", "0 5 0 6", "E", "分子可以为 0。"),
            ],
            hints=[
                "是否真的需要算出小数？",
                "把两个分数同乘正整数 b×d，大小关系不会改变。",
                "用 long long 比较 `a*d` 和 `c*b`，大于、小于、相等分别输出 A、B、E。",
            ],
            solution=[
                "分母都严格为正，可以交叉相乘，精确比较整数。",
                "乘积至多 10¹⁸，在 64 位有符号范围内。时间和额外空间都是 O(1)。",
            ],
            mistake="用固定的 0.000001 当作相等阈值，会把题目要求区分的两个非常接近的分数当成一样。",
            review="如果分母允许为负数，如何先规范两个分数？",
            code=cpp(r"""
            long long a, b, c, d;
            cin >> a >> b >> c >> d;
            long long left = a * d, right = c * b;  // 分母均为正
            if (left > right) cout << "A\n";
            else if (left < right) cout << "B\n";
            else cout << "E\n";
        """),
        )
    ],
)

implementation = [precision, functions, stl, initialization]
