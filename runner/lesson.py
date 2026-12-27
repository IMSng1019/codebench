"""Original, reproducible ICPC drills; all code is delivered as plain text."""

from itertools import product

WRONG = r"""#include <bits/stdc++.h>
using namespace std;
int main() {
    int n, q;
    if (!(cin >> n >> q)) return 1;
    vector<int> t(n + 1), s(n + 1);
    for (int i = 1; i <= n; ++i) {
        cin >> t[i];
        if (i > 1) s[i] = s[i - 1] + (t[i] < t[i - 1]);
    }
    while (q--) {
        int l, r;
        cin >> l >> r;
        // 教学副本内有一个边界错误。先找能区分两种思路的输入。
        cout << s[r] - s[l - 1] << '\n';
    }
}
"""

BRUTE = r"""#include <bits/stdc++.h>
using namespace std;
int main() {
    int n, q;
    cin >> n >> q;
    vector<int> t(n + 1);
    for (int i = 1; i <= n; ++i) cin >> t[i];
    while (q--) {
        int l, r, ans = 0;
        cin >> l >> r;
        // 独立的定义式，只数两端都在区间内的相邻对。
        for (int i = l + 1; i <= r; ++i) ans += t[i] < t[i - 1];
        cout << ans << '\n';
    }
}
"""

GENERATOR = r"""#include <bits/stdc++.h>
using namespace std;
int main() {
    unsigned seed;
    cin >> seed;
    mt19937 rnd(seed);
    int n = 2 + rnd() % 7;
    vector<int> t(n);
    for (int& x : t) x = int(rnd() % 3) - 1; // 小值域，高重复
    if (seed % 4 == 1) t[0] = 1, t[1] = 0;  // 刻意构造开头的降温
    if (seed % 4 == 2) t.front() = -100, t.back() = 100;
    if (seed % 4 == 3) reverse(t.begin(), t.end());
    cout << n << ' ' << n * (n + 1) / 2 << '\n';
    for (int x : t) cout << x << ' ';
    cout << '\n';
    for (int l = 1; l <= n; ++l)
        for (int r = l; r <= n; ++r) cout << l << ' ' << r << '\n';
}
"""

VALIDATOR = r"""#include <bits/stdc++.h>
using namespace std;
int main() {
    int n, q;
    if (!(cin >> n >> q) || n < 1 || n > 200000 || q < 1 || q > 200000) return 1;
    for (int i = 0, t; i < n; ++i)
        if (!(cin >> t) || t < -100 || t > 100) return 1;
    while (q--) {
        int l, r;
        if (!(cin >> l >> r) || l < 1 || l > r || r > n) return 1;
    }
    string extra;
    return (cin >> extra) ? 1 : 0;
}
"""

SINGLE = r"""#include <bits/stdc++.h>
using namespace std;

int fast(const vector<int>& s, int l, int r) {
    return s[r] - s[l - 1];  // 这里故意留下一个边界错误
}

int slow(const vector<int>& t, int l, int r) {
    int ans = 0;
    for (int i = l + 1; i <= r; ++i) ans += t[i] < t[i - 1];
    return ans;
}

int main() {
    int queries = 0, different = 0, count = 1;
    for (int n = 1; n <= 6; ++n) {
        count *= 3;
        for (int state = 0; state < count; ++state) {
            vector<int> t(n + 1), s(n + 1);
            int v = state;
            for (int i = 1; i <= n; ++i) {
                t[i] = v % 3 - 1;
                v /= 3;
                if (i > 1) s[i] = s[i - 1] + (t[i] < t[i - 1]);
            }
            for (int l = 1; l <= n; ++l) {
                for (int r = l; r <= n; ++r) {
                    ++queries;
                    if (fast(s, l, r) != slow(t, l, r)) {
                        if (different == 0) {
                            cerr << n << " 1\n";
                            for (int i = 1; i <= n; ++i) cerr << t[i] << ' ';
                            cerr << '\n' << l << ' ' << r << '\n';
                        }
                        ++different;
                    }
                }
            }
        }
    }
    cout << queries << ' ' << different << '\n';
}
"""

INTERACTIVE = r"""#include <iostream>
using namespace std;
int main() {
    int l = 1, r = 100;
    while (l < r) {
        int mid = (l + r) / 2;
        cout << "? " << mid << endl; // 发送后刷新，否则对方会等不到
        int greater;
        if (!(cin >> greater)) return 1;
        if (greater) l = mid + 1;
        else r = mid;
    }
    cout << "! " << l << endl;
}
"""

INTERACTOR = r"""#include <iostream>
using namespace std;
int main() {
    int answer;
    if (!(cin >> answer) || answer < 1 || answer > 100) return 2;
    char op;
    int x;
    while (cin >> op >> x) {
        if (x < 1 || x > 100) return 3;
        if (op == '!') return x == answer ? 0 : 1;
        if (op != '?') return 3;
        cout << (answer > x) << endl;
    }
    return 3;
}
"""

FUNCTION = r"""// 固定接口，ask(x) 返回隐藏值是否严格大于 x。
int ask(int x);
int solve() {
    int l = 1, r = 100;
    while (l < r) {
        int mid = (l + r) / 2;
        if (ask(mid)) l = mid + 1;
        else r = mid;
    }
    return l;
}
"""

FUNCTION_ADAPTER = r"""
#include <cstdio>
#include <cstdlib>
int solve();
int ask(int x) {
    std::printf("? %d\n", x);
    std::fflush(stdout);
    int reply;
    if (std::scanf("%d", &reply) != 1) std::exit(1);
    return reply;
}
int main() {
    int answer = solve();
    std::printf("! %d\n", answer);
    std::fflush(stdout);
}
"""

CHECKER = r"""#include <bits/stdc++.h>
using namespace std;

// 输入 n 个整数，方案为一个下标，要求值达到最小值，允许并列。
// 直接计算最优值。只验证下标合法不足以判通过。
int main() {
    int a, b, c;
    if (!(cin >> a >> b >> c) || cin.get() != '\n') return 2;
    string input(a, ' '), actual(b, ' '), reference(c, ' ');
    if (!cin.read(input.data(), a) || !cin.read(actual.data(), b)
        || !cin.read(reference.data(), c)) return 2;
    istringstream source(input), candidate(actual);
    int n, i;
    string extra;
    if (!(source >> n) || n <= 0 || n > 200000) return 2;
    vector<long long> v(n);
    for (auto& x : v) if (!(source >> x)) return 2;
    if (source >> extra) return 2;
    bool ok = (candidate >> i) && !(candidate >> extra) && 1 <= i && i <= n;
    if (ok) ok = v[i-1] == *min_element(v.begin(), v.end());
    cout << (ok ? "PASS" : "WA") << '\n';
}
"""

MINIMUM = r"""#include <bits/stdc++.h>
using namespace std;
int main() {
    int n;
    cin >> n;
    vector<int> a(n);
    for (int& x : a) cin >> x;
    int best = 0;
    for (int i = 1; i < n; ++i) if (a[i] <= a[best]) best = i;
    cout << best + 1 << '\n';
}
"""


def target(role, entry):
    return {"id": role, "role": role, "language": "cpp17", "entry": entry, "sources": [entry]}


def lab(title, instructions, mode, programs, cases, **options):
    return {
        "title": title,
        "instructions": instructions,
        "files": {name: code for role, (name, code) in programs.items()},
        "targets": [target(role, file) for role, (file, _) in programs.items()],
        "cases": cases,
        "options": {"mode": mode, **options},
    }


def lessons():
    return {
        "single": lab(
            "降温 · 双函数穷举",
            "主程序会遍历 1 到 6 天、每天 −1 到 1 的所有温度和所有查询。先观察错误流里的第一个反例，手推相邻关系，再修改 fast。预期是检查 19956 次、差异 0 次。",
            "cases",
            {"main": ("main.cpp", SINGLE)},
            [{"name": "穷举区间", "input": "", "expected": "19956 0\n"}],
        ),
        "multi": lab(
            "降温 · 多程序随机对拍",
            "固定种子 1 触发差异。先用区间结构缩减，再手算单日应有几次降温，核对慢解后保存回归。仅修改快解，重放新旧版后换起始种子。",
            "stress",
            {
                "main": ("main.cpp", WRONG),
                "brute": ("brute.cpp", BRUTE),
                "generator": ("gen.cpp", GENERATOR),
                "validator": ("validate.cpp", VALIDATOR),
            },
            [{"name": "单日", "input": "2 1\n0 -1\n2 2\n", "expected": "0\n"}],
            seed=1,
            rounds=6,
            format="ranges",
        ),
        "interactive": lab(
            "猜隐藏整数 · 双向通信",
            "交互器先收到 1 到 100 之间的答案。选手用 ? x 询问答案是否大于 x，收到 0 或 1 后继续，最终用 ! x 作答。尝试降低询问上限。",
            "interactive",
            {"main": ("main.cpp", INTERACTIVE), "interactor": ("judge.cpp", INTERACTOR)},
            [{"name": "隐藏值", "input": "62\n"}],
            protocol="lines",
            queries=7,
        ),
        "function": lab(
            "猜隐藏整数 · 函数调用",
            "实现 int solve()，用 int ask(int) 提问。站内补入固定适配器，将调用转成消息，另一个隔离环境中的交互器负责回答。",
            "interactive",
            {"main": ("main.cpp", FUNCTION), "interactor": ("judge.cpp", INTERACTOR)},
            [{"name": "隐藏值", "input": "62\n"}],
            protocol="function",
            queries=7,
        ),
        "checker": lab(
            "并列最小值 · 多解检查",
            "输出任意一个最小值的下标，编号从 1 开始。比较器先核对格式、范围，再独立求最优值。试试将答案改为末项。归因前请核对自写检查器。",
            "cases",
            {"main": ("main.cpp", MINIMUM), "checker": ("check.cpp", CHECKER)},
            [{"name": "两个最优位置", "input": "4\n8 1 1 7\n", "expected": "2\n"}],
            compare={"mode": "checker"},
        ),
    }


def enumerate_cooling():
    """Independent Python audit oracle; never used to evaluate user programs."""
    checked = wrong = fixed = 0
    for n in range(1, 7):
        for t in product(range(-1, 2), repeat=n):
            s = [0, 0]
            for i in range(1, n):
                s.append(s[-1] + (t[i] < t[i - 1]))
            for left in range(1, n + 1):
                for right in range(left, n + 1):
                    checked += 1
                    slow = sum(t[i] < t[i - 1] for i in range(left, right))
                    wrong += s[right] - s[left - 1] != slow
                    fixed += s[right] - s[left] != slow
    return checked, wrong, fixed
