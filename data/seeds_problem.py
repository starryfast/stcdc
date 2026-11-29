# -*- coding: utf-8 -*-
"""题目分析能力 seed：约束 → 复杂度 → 算法 → 边界 → 造数据。"""

SEEDS = [
    {
        "id": "prob_001",
        "q": """【分析这道题】
给定长度 n 的数组 a，q 次询问，每次问区间 [l, r] 的最大值。n, q ≤ 1e5，|a[i]| ≤ 1e9。""",
        "a": """**结论**：静态区间最值，用稀疏表（ST 表），预处理 `O(n log n)`、单次询问 `O(1)`。不要用线段树——能做但常数大、代码长。

**约束反推**

- `n = 1e5`，`q = 1e5`。若每次询问暴力扫区间，最坏 `O(nq) = 1e10`，超时十倍以上。
- 没有修改操作 → 静态问题 → 优先考虑预处理结构，`O(n log n)` 预处理完全够（1e5 × 17 ≈ 1.7e6）。
- 询问数 1e5 且 `O(1)` 查询，总代价 1e5，可忽略。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;

const int MAXN = 100005;
const int LOGN = 18;                 // 2^17 = 131072 > 1e5

int st[LOGN][MAXN];
int lg[MAXN];

int main() {
    int n, q;
    scanf("%d %d", &n, &q);
    for (int i = 1; i <= n; ++i) scanf("%d", &st[0][i]);

    lg[1] = 0;
    for (int i = 2; i <= n; ++i) lg[i] = lg[i >> 1] + 1;

    for (int k = 1; (1 << k) <= n; ++k)
        for (int i = 1; i + (1 << k) - 1 <= n; ++i)
            st[k][i] = max(st[k-1][i], st[k-1][i + (1 << (k-1))]);

    while (q--) {
        int l, r;
        scanf("%d %d", &l, &r);
        int k = lg[r - l + 1];
        printf("%d\\n", max(st[k][l], st[k][r - (1 << k) + 1]));
    }
    return 0;
}
```

**为什么两段取 max 就够**

区间长度 `len = r-l+1`，取 `k = floor(log2(len))`，则 `2^k ≤ len < 2^(k+1)`。左段 `[l, l+2^k-1]` 和右段 `[r-2^k+1, r]` 长度都是 `2^k`，两段并集覆盖整个区间（中间允许重叠）。`max` 可重复贡献，所以重叠不影响答案。**这点只对 max/min/gcd 成立，对求和不行**——求和重叠会重复计算。

**边界清单**

| 情况 | 处理 |
| --- | --- |
| `l == r` | `k = 0`，两段都是 `a[l]`，结果正确 |
| `n = 1` | 循环 `(1<<k) <= n` 一次都不进，只用第 0 层 |
| 全负数 | `max` 初值不能是 0，直接取 `a[i]` |
| 下标 0 起 | `lg` 数组和 `st` 都要对齐，建议统一 1 起 |

**造数据要点**

1. **`n = 1, q = 1, l = r = 1`** —— 最小规模，卡数组越界。
2. **`l = 1, r = n` 全区间** —— 卡 `k` 上界算错。
3. **`n = 1e5` 且 `q = 1e5` 全问全区间** —— 卡 `O(nq)` 暴力。
4. **全相同值** —— 卡「误以为答案唯一就提前返回」的错误优化。
5. **单调递增** —— 卡把 `max` 写成「取右段」的错法。
6. **`n = 2^k + 1`（如 131073）** —— 卡 `LOG` 开小一维。""",
    },
    {
        "id": "prob_002",
        "q": """【分析这道题】
n 个点 m 条边的无向图，判断图是否连通，若连通输出任意一棵生成树的边。n, m ≤ 2e5。""",
        "a": """**结论**：并查集（DSU）。连通性判断 + 生成树一次遍历搞定，`O(m α(n))`，比 DFS/BFS 更省事，且不用建邻接表（省内存）。

**约束反推**

- `n, m = 2e5`，`O(n + m)` 或 `O(m α(n))` 都是几十毫秒级别，完全够。
- 空间上邻接表要 `2m` 个边节点，约 3.2e5 个，加上 vector 开销约 10MB；并查集只要 `O(n)`。
- 需要输出生成树边 → 并查集合并成功的那条边就是树边，天然满足。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;

struct DSU {
    vector<int> p, sz;
    explicit DSU(int n) : p(n + 1), sz(n + 1, 1) {
        iota(p.begin(), p.end(), 0);
    }
    int find(int x) {
        while (p[x] != x) { p[x] = p[p[x]]; x = p[x]; }   // 路径减半
        return x;
    }
    bool unite(int a, int b) {
        a = find(a); b = find(b);
        if (a == b) return false;
        if (sz[a] < sz[b]) swap(a, b);                    // 按大小合并
        p[b] = a; sz[a] += sz[b];
        return true;
    }
};

int main() {
    int n, m;
    scanf("%d %d", &n, &m);
    DSU dsu(n);
    vector<pair<int,int>> tree;
    for (int i = 0; i < m; ++i) {
        int u, v;
        scanf("%d %d", &u, &v);
        if (dsu.unite(u, v)) tree.push_back({u, v});
    }
    int comp = 0;
    for (int i = 1; i <= n; ++i) if (dsu.find(i) == i) ++comp;
    if (comp > 1) { puts("NO"); return 0; }
    puts("YES");
    for (auto& e : tree) printf("%d %d\\n", e.first, e.second);
    return 0;
}
```

**正确性要点**

1. **路径压缩 + 按大小合并**，两者一起用才是 `O(α(n))`。只写路径压缩是 `O(log n)` 均摊，够用但没必要省这一步。
2. **`find` 用迭代不用递归**。链化后递归深度可能到 `n`，2e5 直接爆栈。
3. **树边数必然是 `n-1`**（连通时）。输出前可以断言 `tree.size() == n - 1`，自检用。

**边界清单**

| 情况 | 处理 |
| --- | --- |
| `n = 1, m = 0` | 连通，输出空边集（注意不要多输出一行） |
| 图不连通 | 输出 `NO`，不输出边 |
| 自环 `u == v` | `unite` 返回 false，自动忽略 |
| 重边 | 第二条 `unite` 返回 false，自动忽略 |
| 边数少于 `n-1` | 必然不连通，可以提前判 |

**造数据要点**

1. **链状图** —— 卡只做了路径压缩、`find` 写成递归的爆栈实现。
2. **菊花图（1 连所有点）** —— 卡按大小合并写反（合并方向错会退化成链）。
3. **`m = n - 1` 恰好是一棵树** —— 卡「边数够就认为连通」的错误判断。
4. **两个大分量 + 一条连接边** —— 卡只跑一遍就下结论的实现。
5. **大量自环与重边（m = 2e5 全重复同一条边）** —— 卡把 `unite` 计数当边数的实现。
6. **`n = 1, m = 0`** —— 最小规模，卡 `tree` 为空的输出格式。""",
    },
    {
        "id": "prob_003",
        "q": """【分析这道题】
求把长度 n 的数组分成 k 段，使各段和的最大值最小。n ≤ 1e5，a[i] ≥ 0。""",
        "a": """**结论**：二分答案。答案具有单调性——「最大段和 ≤ X」这个判定随 X 增大而更容易成立，可以直接二分。

**为什么是二分答案而不是 DP**

朴素 DP 是 `f[i][j] = min over t (max(f[t][j-1], sum(t+1..i)))`，状态 `O(nk)`、转移 `O(n)`，`O(n²k)` 完全过不了。二分答案把「优化问题」转成「判定问题」，判定本身 `O(n)`，总 `O(n log(sum a))`。

**单调性说明**

设 `ok(X)` = 能否用不超过 k 段使每段和 ≤ X。

- `X` 增大 → 每段能装更多 → 需要的段数单调不增 → `ok` 从 false 变 true 后不再变回 false。
- 所以可以二分最小的可行 X。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

int n, k;
vector<ll> a;

bool ok(ll limit) {
    int cnt = 1;
    ll cur = 0;
    for (int i = 0; i < n; ++i) {
        if (a[i] > limit) return false;          // 单元素就超限，必不可能
        if (cur + a[i] > limit) { ++cnt; cur = a[i]; }
        else cur += a[i];
        if (cnt > k) return false;
    }
    return true;
}

int main() {
    scanf("%d %d", &n, &k);
    a.resize(n);
    ll lo = 0, hi = 0;
    for (int i = 0; i < n; ++i) { scanf("%lld", &a[i]); hi += a[i]; lo = max(lo, a[i]); }

    while (lo < hi) {
        ll mid = lo + (hi - lo) / 2;
        if (ok(mid)) hi = mid;
        else lo = mid + 1;
    }
    printf("%lld\\n", lo);
    return 0;
}
```

**三个容易错的地方**

1. **二分下界取 `max(a[i])` 而不是 0**。下界取 0 时 `ok(0)` 对含正数的数组必 false，会多跑十几轮；更重要的是 `mid` 可能小于某个元素，`ok` 里的 `a[i] > limit` 必须显式返回 false，否则 `cur` 逻辑会算出错误的段数。
2. **`mid = lo + (hi - lo) / 2` 不用 `(lo + hi) / 2`**。`hi` 到 1e14（1e5 × 1e9）时 `lo + hi` 溢出 `int`，用 `long long` 也要养成习惯。
3. **`ok` 里段数判定用 `> k` 而不是 `>= k`**。`cnt` 从 1 开始计，`cnt > k` 才是超限。

**边界清单**

| 情况 | 结果 |
| --- | --- |
| `k = 1` | 答案 = 总和 |
| `k ≥ n` | 答案 = `max(a[i])` |
| 全部为 0 | 答案 = 0，二分下界 `lo = 0`、`hi = 0`，直接返回 |
| 有负数 | 单调性被破坏，二分答案**不成立**（题目限定 `a[i] ≥ 0` 就是为此） |

**造数据要点**

1. **`k = 1` 和 `k = n`** —— 两个极端，卡下界/上界。
2. **全 0** —— 卡 `hi = 0` 时的死循环。
3. **`a[i] = 1e9, n = 1e5`** —— 总和 1e14，卡 `int` 溢出。
4. **一个巨大值 + 一堆小值** —— 答案被那个大值锁死，卡下界取 0 的实现。
5. **`n = 1, k = 1`** —— 最小规模。
6. **递增序列** —— 卡「贪心分段」和「二分判定」不一致的实现。""",
    },
    {
        "id": "prob_004",
        "q": """【分析这道题】
给定字符串 s（长度 ≤ 1e6），求它的最小循环节长度。""",
        "a": """**结论**：KMP 的 `next`（`fail`）数组。若 `n % (n - next[n]) == 0`，最小循环节是 `n - next[n]`；否则是 `n` 本身。

**为什么是 KMP 而不是哈希**

- 哈希做法：枚举长度 `L` 整除 `n`，比较 `s[0..L-1]` 与各段，`O(√n · n)`，最坏 1e9 级别。
- 双倍字符串查找：`(s + s).find(s, 1)` 是 `O(n)`，但常数大且依赖库实现。
- KMP：一遍求 `next` 数组 `O(n)`，再一步判断，是最干净的。

**原理**

`next[n]` 表示「`s[1..n]` 的最长真前缀等于真后缀」的长度。设 `p = n - next[n]`：

- 若 `n % p == 0`，整串由长度 `p` 的块重复 `n/p` 次构成，最小循环节是 `p`。
- 否则不存在完整循环，最小循环节是 `n`。

直观理解：`next[n]` 把串的「头」和「尾」对上了，错开的距离 `p` 就是候选周期。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    string s;
    cin >> s;
    int n = s.size();
    vector<int> nxt(n + 1, 0);
    for (int i = 1, j = 0; i < n; ++i) {
        while (j > 0 && s[i] != s[j]) j = nxt[j];
        if (s[i] == s[j]) ++j;
        nxt[i + 1] = j;
    }
    int p = n - nxt[n];
    printf("%d\\n", (n % p == 0) ? p : n);
    return 0;
}
```

**正确性边界**

| 串 | `next[n]` | `p` | `n % p` | 答案 |
| --- | --- | --- | --- | --- |
| `abcabcabc` | 6 | 3 | 0 | 3 |
| `abcab` | 2 | 3 | 2 | 5（本身） |
| `aaaa` | 3 | 1 | 0 | 1 |
| `a` | 0 | 1 | 0 | 1 |
| `ababab` | 4 | 2 | 0 | 2 |

注意 `a` 的情况：`next[1] = 0`，`p = 1`，`1 % 1 == 0`，答案 1，正确。

**常见错法**

1. **`next` 数组下标错位**。用 `nxt[i]` 表示 `s[0..i-1]` 的最长公共前后缀（长度 i 的前缀），和用 `nxt[i]` 表示 `s[0..i]` 的写法差一位，两种不能混。
2. **忘记判 `n % p == 0`**。`abcab` 会错误输出 3。
3. **空串**。题目一般保证 `n ≥ 1`，若允许空串必须单独处理，否则 `p = 0` 除零。

**造数据要点**

1. **`n = 1`** —— 卡除零与下标越界。
2. **全相同字符（`a` × 1e6）** —— 卡 `O(n²)` 的暴力匹配。
3. **`abcabc...abc`（正好整除）** —— 正例。
4. **`abcabc...ab`（差一位）** —— 卡只算 `p` 不判整除的错误实现。
5. **`n = 1e6` 且为质数长度的随机串** —— 答案必是 `n`，卡枚举因子的错误优化。
6. **形如 `abababab...a`** —— 边界附近，卡 `next` 数组差一位的错法。""",
    },
    {
        "id": "prob_005",
        "q": """【分析这道题】
n 个物品，容量 V 的背包，每件物品有体积 w[i] 和价值 v[i]，每件最多取一次。n ≤ 100, V ≤ 1e5。""",
        "a": """**结论**：01 背包，`O(nV) = 1e7`，二维数组会爆内存（100 × 1e5 × 8 字节 = 80MB），用一维滚动数组。

**约束反推**

- `n = 100`，`V = 1e5` → `nV = 1e7`，1 秒内轻松跑完。
- 如果是完全背包（每件无限次），也是 `O(nV)`，内层循环方向相反。
- 如果是多重背包（每件 `c[i]` 次），朴素拆成 `c[i]` 个物品会到 `O(V · Σc)`，需要用二进制拆分或单调队列优化。

**实现（01 背包，一维）**

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    int n, V;
    scanf("%d %d", &n, &V);
    vector<int> dp(V + 1, 0);
    for (int i = 0; i < n; ++i) {
        int w, v;
        scanf("%d %d", &w, &v);
        for (int j = V; j >= w; --j)          // 关键：倒序
            dp[j] = max(dp[j], dp[j - w] + v);
    }
    printf("%d\\n", dp[V]);
    return 0;
}
```

**为什么必须倒序**

`dp[j]` 依赖 `dp[j-w]`（更小的容量）。正序遍历时，`dp[j-w]` 已经是**本轮更新过**的值，等于允许同一件物品被重复取——那就变成完全背包了。

倒序遍历保证 `dp[j-w]` 还是上一轮（前 `i-1` 件物品）的状态，符合「每件最多一次」。

| 背包类型 | 内层方向 | 原因 |
| --- | --- | --- |
| 01 背包 | 倒序 `V → w` | 保证每件只用一次 |
| 完全背包 | 正序 `w → V` | 允许重复取 |
| 多重背包（二进制拆分） | 拆成 01 后倒序 | 拆分后每件仍是一次 |

**边界清单**

| 情况 | 处理 |
| --- | --- |
| `V = 0` | `dp` 大小 1，内层 `j >= w` 不成立，答案 0 |
| `w[i] > V` | 内层循环不执行，自动跳过 |
| `w[i] = 0` | **01 背包倒序遇 `w=0` 会死循环**（`j >= 0` 恒真），必须特判 |
| 求「恰好装满」 | `dp[0] = 0`，其余初始化为 `-INF`，最后 `dp[V] < 0` 表示无法装满 |
| 价值为负 | 01 背包允许，但求最大值时要考虑「不取」更优 |

**造数据要点**

1. **`w[i] = 0`** —— 卡倒序循环的 `j >= w` 死循环。这是最高频的 hack。
2. **`w[i] > V` 全部** —— 答案 0，卡没做容量判断的实现。
3. **`n = 100, V = 1e5` 全随机** —— 卡 `O(2^n)` 暴搜。
4. **所有 `w[i] = 1`** —— 答案 = 前 V 大价值之和，卡贪心写错的实现。
5. **恰好装满不可行（全 `w[i] = 2`，`V = 3`）** —— 卡「求恰好装满」初始化为 0 的错法。
6. **价值全相同、体积递增** —— 卡「按性价比排序贪心」的错解。""",
    },
    {
        "id": "prob_006",
        "q": """【分析这道题】
给定 n 个区间 [l, r]，选尽可能多的区间使它们互不重叠。n ≤ 1e5。""",
        "a": """**结论**：贪心，按右端点升序排序，依次选取「左端点 ≥ 上一个选中区间右端点」的区间。`O(n log n)`。

**为什么按右端点排而不是左端点**

按左端点排会掉进反例：`[1, 100], [2, 3], [4, 5]`。按左端点先选 `[1, 100]`，后面全被挡住，只能选 1 个；最优是选 `[2,3]` 和 `[4,5]`，2 个。

按右端点排，`[2,3]` 先被选中，之后 `[4,5]` 能接上，`[1,100]` 因为 `1 < 3` 被跳过，得到最优。

**交换论证（为什么贪心对）**

设最优解第一个区间是 `O₁`，贪心选的是 `G₁`（右端点最小的）。因为 `G₁.r ≤ O₁.r`，把 `O₁` 换成 `G₁` 后，剩下的空间只会更大不会更小，所以替换后仍是最优解。归纳到每一步，贪心解不劣于任何最优解。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<pair<int,int>> seg(n);
    for (int i = 0; i < n; ++i) scanf("%d %d", &seg[i].first, &seg[i].second);

    sort(seg.begin(), seg.end(), [](const auto& a, const auto& b) {
        if (a.second != b.second) return a.second < b.second;   // 右端点升序
        return a.first < b.first;                                // 右端点相同，左端点升序
    });

    int cnt = 0, lastEnd = INT_MIN;
    for (auto& s : seg) {
        if (s.first >= lastEnd) {          // 闭区间不重叠用 >=；开区间用 >
            ++cnt;
            lastEnd = s.second;
        }
    }
    printf("%d\\n", cnt);
    return 0;
}
```

**三个细节**

1. **闭区间 vs 开区间**。`[1,2]` 和 `[2,3]` 在闭区间语义下**重叠**（共享端点 2），判定要用 `s.first > lastEnd`；如果题目说「端点相接不算重叠」，才用 `>=`。这行写错是最常见的 WA。
2. **`lastEnd` 初值用 `INT_MIN`**。用 0 的话，`l` 可能为负，第一个区间就被跳过。
3. **右端点相同时按左端点升序**。虽然对答案数量没影响，但能让选中集合稳定，方便对拍。

**边界清单**

| 情况 | 结果 |
| --- | --- |
| `n = 0` | 0（题目一般保证 ≥ 1） |
| 所有区间相同 | 1 |
| 所有区间两两不重叠 | `n` |
| 区间退化为点 `[x, x]` | 按闭区间语义，`[2,2]` 与 `[2,3]` 重叠 |
| `l > r`（非法输入） | 校验器应拦截，标程不必处理 |

**造数据要点**

1. **`[1,100], [2,3], [4,5]` 反例族** —— 专杀按左端点排序。
2. **全部相同区间** —— 答案 1，卡计数逻辑。
3. **首尾相接（`[1,2],[2,3],[3,4]`）** —— 卡开闭区间判定。
4. **`n = 1e5` 全部不重叠** —— 答案 `n`，卡「只选一次就 break」的实现。
5. **`l` 为负数** —— 卡 `lastEnd` 初始化为 0。
6. **区间长度全为 1 且随机分布** —— 答案接近 `n/2`，卡各种启发式。""",
    },
    {
        "id": "prob_007",
        "q": """【分析这道题】
给定 n 个点的坐标，求最近点对距离。n ≤ 1e5，坐标绝对值 ≤ 1e9。""",
        "a": """**结论**：分治，按 x 排序后二分，合并时按 y 排序扫带内点。`O(n log n)`。暴力 `O(n²) = 1e10` 必超时。

**分治骨架**

1. 按 `x` 排序，从中间切成左右两半。
2. 递归求左右各自的最小距离 `d = min(dL, dR)`。
3. 合并：只考虑 `|x - midX| < d` 的「带内点」，按 `y` 排序后两两比较，每个点最多检查后面 7 个点（鸽巢原理保证）。
4. 更新 `d`。

**为什么带内每点只看 7 个**

把带宽 `2d` 的区域按 `d/2` 划成小格，每格最多 1 个点（否则该格内两点距离 < d，与 `d` 是最小值矛盾）。一个点周围 8 格，去掉自己剩 7 个。所以内层是常数，总复杂度 `O(n log n)`。

**实现（关键部分）**

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

struct Pt { ll x, y; };

ll dist2(const Pt& a, const Pt& b) {
    ll dx = a.x - b.x, dy = a.y - b.y;
    return dx * dx + dy * dy;          // 用 ll 防溢出
}

ll solve(vector<Pt>& p, int l, int r) {
    if (r - l <= 3) {
        ll best = LLONG_MAX;
        for (int i = l; i <= r; ++i)
            for (int j = i + 1; j <= r; ++j)
                best = min(best, dist2(p[i], p[j]));
        sort(p.begin() + l, p.begin() + r + 1, [](const Pt& a, const Pt& b) {
            return a.y < b.y;
        });
        return best;
    }

    int mid = (l + r) >> 1;
    ll midX = p[mid].x;
    ll d = min(solve(p, l, mid), solve(p, mid + 1, r));

    // 归并按 y 排序（稳定，避免每次 sort）
    inplace_merge(p.begin() + l, p.begin() + mid + 1, p.begin() + r + 1,
                  [](const Pt& a, const Pt& b) { return a.y < b.y; });

    vector<Pt> strip;
    for (int i = l; i <= r; ++i) {
        ll dx = p[i].x - midX;
        if (dx * dx < d) strip.push_back(p[i]);
    }
    for (size_t i = 0; i < strip.size(); ++i)
        for (size_t j = i + 1; j < strip.size() && j <= i + 7; ++j)
            d = min(d, dist2(strip[i], strip[j]));
    return d;
}
```

**四个坑**

1. **距离用平方比较，不开根**。开根有精度误差，且 `sqrt` 慢。最后要真距离再 `sqrt`。
2. **`dx * dx` 溢出**。坐标 1e9，差值 2e9，平方 4e18，刚好在 `long long` 上限（9.2e18）内，但**必须用 `ll`**。用 `int` 直接爆。
3. **`strip` 内的 `dx*dx < d` 判断要用 `<` 不是 `<=`**。等于时不影响正确性，但会多带点。
4. **递归出口要顺手按 y 排序**。否则 `inplace_merge` 的前提（两边有序）不成立，整个算法退化成 `O(n²)`。

**边界清单**

| 情况 | 处理 |
| --- | --- |
| `n < 2` | 无解，题目一般保证 `n ≥ 2` |
| 所有点重合 | 距离 0，`d = 0` 后 `dx*dx < 0` 永不成立，`strip` 为空 |
| 所有点共线 | 正常，退化成 1D 最近点对 |
| 坐标取极值 ±1e9 | 卡 `int` 溢出 |

**造数据要点**

1. **两点重合（距离 0）** —— 卡 `d = 0` 后的除零或死循环。
2. **`n = 1e5` 随机均匀** —— 卡 `O(n²)` 暴力。
3. **所有点共线且 `x` 递增** —— 卡「按 x 切分」退化成一边空。
4. **网格状密集排布** —— 最近点对极小，卡 `d` 更新不及时的实现。
5. **坐标 ±1e9 极值** —— 卡 `int` 溢出。
6. **两点（n = 2）** —— 最小规模，卡递归出口。""",
    },
    {
        "id": "prob_008",
        "q": """【分析这道题】
求长度 n 的数组的最长上升子序列（LIS）长度。n ≤ 1e5。""",
        "a": """**结论**：贪心 + 二分，维护「长度为 `i` 的上升子序列的最小结尾值」数组 `tail`，`O(n log n)`。`O(n²)` 的 DP 在 1e5 上必超时。

**核心思想**

`tail[i]` = 所有长度为 `i+1` 的上升子序列中，结尾值最小的那个。

对每个 `a[j]`，在 `tail` 里找**第一个 ≥ a[j]** 的位置，替换成 `a[j]`；若都比 `a[j]` 小，追加到末尾。

`tail` 的长度就是 LIS 长度。

**为什么这是对的**

结尾越小，后面越容易接上。所以同长度下保留最小结尾不会丢解。`tail` 天然严格递增（否则可构造更短序列），所以能二分。

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<int> tail;
    for (int i = 0; i < n; ++i) {
        int x;
        scanf("%d", &x);
        // 严格上升：lower_bound；非降：upper_bound
        auto it = lower_bound(tail.begin(), tail.end(), x);
        if (it == tail.end()) tail.push_back(x);
        else *it = x;
    }
    printf("%d\\n", (int)tail.size());
    return 0;
}
```

**`lower_bound` vs `upper_bound` 是分水岭**

| 题目要求 | 用哪个 | 例子 `[1,1,2]` |
| --- | --- | --- |
| 严格上升（`a[i] < a[j]`） | `lower_bound`（第一个 `≥ x`） | 答案 2（`1,2`） |
| 非降（`a[i] ≤ a[j]`） | `upper_bound`（第一个 `> x`） | 答案 3（`1,1,2`） |

写反了不会报错，只会答案差 1，是最难查的一类 bug。

**注意：这个算法只能求长度，不能直接还原序列**

要还原得记录每个元素被放到了 `tail` 的哪个位置，再倒序回溯：

```cpp
vector<int> pos(n);
for (int i = 0; i < n; ++i) {
    auto it = lower_bound(tail.begin(), tail.end(), a[i]);
    pos[i] = it - tail.begin();
    if (it == tail.end()) tail.push_back(a[i]);
    else *it = a[i];
}
// 从后往前，按 pos 递减取
```

**边界清单**

| 情况 | 结果 |
| --- | --- |
| `n = 1` | 1 |
| 全相同 | 严格上升 → 1；非降 → `n` |
| 严格递减 | 1 |
| 严格递增 | `n` |
| 有负数 | 正常，`tail` 用 `int` 即可 |

**造数据要点**

1. **严格递增 `1..n`** —— 答案 `n`，卡 `tail` 数组开小。
2. **严格递减 `n..1`** —— 答案 1，卡「每次都 push_back」的实现。
3. **全相同** —— 严格/非降答案差 `n-1`，专卡 `lower/upper_bound` 写反。
4. **`n = 1e5` 随机** —— 答案约 `2√n`，卡 `O(n²)` DP。
5. **两端极值（`1, 1e9, 2, 1e9-1, ...`）** —— 卡二分边界。
6. **`n = 1`** —— 最小规模，卡空数组访问。""",
    },
    {
        "id": "prob_009",
        "q": """【分析这道题】
一张有向图，n 个点 m 条边，判断是否有环，有环输出任意一个环。n, m ≤ 2e5。""",
        "a": """**结论**：拓扑排序（Kahn）。排完序若点数 < n 则有环；要输出具体环，用 DFS 三色标记更直接。

**两种做法对比**

| 做法 | 判环 | 输出环 | 复杂度 | 备注 |
| --- | --- | --- | --- | --- |
| Kahn 拓扑 | 容易（剩余点即环上点） | 要再找一次 | `O(n+m)` | 不用递归，不怕爆栈 |
| DFS 三色 | 容易 | 直接由栈得到 | `O(n+m)` | 递归深度可达 `n`，2e5 会爆栈 |
| Tarjan 强连通 | 容易 | 分量内找环 | `O(n+m)` | 适合「所有环」的场景 |

**要输出环 → 用迭代版 DFS**

```cpp
#include <bits/stdc++.h>
using namespace std;

int n, m;
vector<vector<int>> g;
vector<int> color;        // 0 未访问, 1 在栈中, 2 已完成
vector<int> parent;
vector<int> cycle;

bool dfs(int start) {
    // 迭代版，手工维护栈，避免递归爆栈
    vector<pair<int,int>> st;     // (节点, 下一个待访问的邻居下标)
    st.push_back({start, 0});
    color[start] = 1;

    while (!st.empty()) {
        int u = st.back().first;
        int& idx = st.back().second;

        if (idx < (int)g[u].size()) {
            int v = g[u][idx++];
            if (color[v] == 0) {
                color[v] = 1;
                parent[v] = u;
                st.push_back({v, 0});
            } else if (color[v] == 1) {
                // 找到回边 u -> v，环是 v ... u -> v
                cycle.clear();
                for (int x = u; x != v; x = parent[x]) cycle.push_back(x);
                cycle.push_back(v);
                reverse(cycle.begin(), cycle.end());
                return true;
            }
        } else {
            color[u] = 2;
            st.pop_back();
        }
    }
    return false;
}

int main() {
    scanf("%d %d", &n, &m);
    g.assign(n + 1, {});
    color.assign(n + 1, 0);
    parent.assign(n + 1, 0);
    for (int i = 0; i < m; ++i) {
        int u, v;
        scanf("%d %d", &u, &v);
        g[u].push_back(v);
    }
    for (int i = 1; i <= n; ++i) {
        if (color[i] == 0 && dfs(i)) {
            printf("%d\\n", (int)cycle.size());
            for (int x : cycle) printf("%d ", x);
            puts("");
            return 0;
        }
    }
    puts("NO");
    return 0;
}
```

**三个关键点**

1. **三色标记的语义**：`1` = 在当前 DFS 栈中。只有指向 `1` 的边才是回边（构成环）；指向 `2` 的边是横叉边，不构成环。这个区分是正确性的核心。
2. **迭代版必须记「下一个邻居下标」**。只压节点不记进度，会重复访问已处理的邻居，退化成指数级。
3. **多起点**。图可能不连通，要对外层每个未访问点启动 DFS。

**自环与重边**

- 自环 `u -> u`：`color[u] == 1`，直接构成长度 1 的环，算法天然处理。
- 重边：会重复走，但不影响正确性，只是慢一点。

**造数据要点**

1. **自环 `1 -> 1`** —— 最小环，卡「环长度必须 ≥ 2」的错误假设。
2. **`n = 2e5` 的长链 + 末尾回边** —— 卡递归 DFS 爆栈，也卡迭代版没记邻居进度。
3. **DAG（无环）极限规模** —— 卡「有边就认为有环」的实现。
4. **两个不相交的环** —— 卡只从一个起点 DFS 的实现。
5. **双色环（只有 2 个点的环）** —— 卡环输出格式（要求首尾相接）。
6. **稠密图 `m = 2e5` 全指向 1 号点** —— 卡 `color` 判定写反。""",
    },
    {
        "id": "prob_010",
        "q": """【分析这道题】
维护一个数组，支持：单点修改、区间求和、区间加。n, q ≤ 1e5。""",
        "a": """**结论**：线段树 + 懒标记，`O((n+q) log n)`。树状数组也能做，但要两个 BIT（差分维护），代码更绕；线段树一套模板通吃，且后续加「区间乘」「区间赋值」只需扩展标记合并逻辑。

**为什么不能用普通前缀和**

单点修改后前缀和要重建 `O(n)`，`q = 1e5` 时总代价 `O(nq) = 1e10`。必须用树形结构把「修改」和「查询」都压到 `O(log n)`。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

struct SegTree {
    int n;
    vector<ll> sum, lazy;
    SegTree(int n) : n(n), sum(4 * n, 0), lazy(4 * n, 0) {}

    void build(int p, int l, int r, const vector<ll>& a) {
        if (l == r) { sum[p] = a[l]; return; }
        int m = (l + r) >> 1;
        build(p << 1, l, m, a);
        build(p << 1 | 1, m + 1, r, a);
        sum[p] = sum[p << 1] + sum[p << 1 | 1];
    }

    void apply(int p, int l, int r, ll v) {
        sum[p] += v * (r - l + 1);
        lazy[p] += v;
    }

    void push(int p, int l, int r) {
        if (lazy[p] == 0) return;
        int m = (l + r) >> 1;
        apply(p << 1, l, m, lazy[p]);
        apply(p << 1 | 1, m + 1, r, lazy[p]);
        lazy[p] = 0;
    }

    void add(int p, int l, int r, int ql, int qr, ll v) {
        if (ql <= l && r <= qr) { apply(p, l, r, v); return; }
        push(p, l, r);
        int m = (l + r) >> 1;
        if (ql <= m) add(p << 1, l, m, ql, qr, v);
        if (qr > m)  add(p << 1 | 1, m + 1, r, ql, qr, v);
        sum[p] = sum[p << 1] + sum[p << 1 | 1];
    }

    ll query(int p, int l, int r, int ql, int qr) {
        if (ql <= l && r <= qr) return sum[p];
        push(p, l, r);
        int m = (l + r) >> 1;
        ll res = 0;
        if (ql <= m) res += query(p << 1, l, m, ql, qr);
        if (qr > m)  res += query(p << 1 | 1, m + 1, r, ql, qr);
        return res;
    }
};
```

**四个必须写对的地方**

1. **`apply` 里 `sum[p] += v * (r - l + 1)`**。区间加要把增量乘以区间长度，漏了 `(r-l+1)` 只更新了单点。
2. **`query` 也要 `push`**。查询时不下传标记，子节点数据是旧的，答案会错。
3. **`push` 判断 `lazy[p] == 0` 提前返回**。不判也能跑对，但每次多两次函数调用，`1e5` 次查询会明显变慢。
4. **数组开 `4 * n`**。开 `2 * n` 在非满二叉树时会越界，这是最经典的 RE 来源。

**边界清单**

| 情况 | 处理 |
| --- | --- |
| `l == r` 的叶子 | `build` 直接赋值，`push` 不做事 |
| 查询区间完全在左/右 | `ql <= m` / `qr > m` 分别判断 |
| `ql == qr` | 单点查询，正常 |
| `n = 1` | 数组开 4，正常 |
| 加法溢出 | 值域 1e9 × 1e5 = 1e14，必须 `long long` |

**造数据要点**

1. **`n = 1, q = 1`** —— 最小规模，卡数组开小。
2. **全部区间加 + 全部全区间查询** —— 卡 `apply` 漏乘区间长度。
3. **点修改与区间加交替** —— 卡 `push` 时机不对的实现。
4. **`n = 1e5` 全随机** —— 卡 `O(nq)` 暴力。
5. **加法值取 1e9、查询 1e5 次** —— 和到 1e14，卡 `int` 溢出。
6. **`l = r` 的退化区间加** —— 卡 `apply` 里 `r-l+1` 算成 0 的错法。""",
    },
    {
        "id": "prob_011",
        "q": """【分析这道题】
给定 n 个数，求所有子区间的和的中位数。n ≤ 1e5，|a[i]| ≤ 1e9。""",
        "a": """**结论**：二分答案 + 前缀和 + 树状数组求顺序对。`O(n log n log V)`。

**思路拆解**

1. **二分中位数 `mid`**。判定「中位数 ≥ mid」是否成立。
2. **转化**：把 `a[i] ≥ mid` 记为 `+1`，否则记为 `-1`。子区间和 ≥ 0 ⟺ 该区间里「大数不少于小数」。所以「中位数 ≥ mid 的子区间数」= 「`+1/-1` 数组中和 ≥ 0 的子区间数」。
3. **计数**：前缀和 `pre[i]`，子区间 `(j, i]` 和 = `pre[i] - pre[j] ≥ 0` ⟺ `pre[j] ≤ pre[i]`。对每个 `i` 统计之前有多少个 `pre[j] ≤ pre[i]`，用树状数组（离散化后）`O(n log n)`。
4. **判定**：若这样的子区间数 ≥ 总子区间数的一半，则中位数 ≥ mid，`lo = mid`，否则 `hi = mid - 1`。

**为什么能二分**

「中位数 ≥ mid」对 `mid` 单调：`mid` 越小越容易成立。所以能二分出最大可行的 `mid`，那就是中位数。

**核心代码**

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

int n;
vector<ll> a;

// 求 +1/-1 数组中和 >= 0 的子区间个数
ll countNonNegative(const vector<int>& b) {
    vector<ll> pre(n + 1, 0);
    for (int i = 1; i <= n; ++i) pre[i] = pre[i - 1] + b[i - 1];

    vector<ll> vals(pre.begin(), pre.end());
    sort(vals.begin(), vals.end());
    vals.erase(unique(vals.begin(), vals.end()), vals.end());

    vector<int> bit(vals.size() + 1, 0);
    auto add = [&](int i) { for (; i < (int)bit.size(); i += i & -i) ++bit[i]; };
    auto sum = [&](int i) { int s = 0; for (; i > 0; i -= i & -i) s += bit[i]; return s; };

    ll res = 0;
    for (int i = 0; i <= n; ++i) {
        int idx = lower_bound(vals.begin(), vals.end(), pre[i]) - vals.begin() + 1;
        res += sum(idx);          // 统计 pre[j] <= pre[i] 的个数
        add(idx);
    }
    return res - (n + 1);         // 去掉 i == j 的空区间
}

int main() {
    scanf("%d", &n);
    a.resize(n);
    for (auto& x : a) scanf("%lld", &x);

    ll lo = *min_element(a.begin(), a.end());
    ll hi = *max_element(a.begin(), a.end());
    while (lo < hi) {
        ll mid = lo + (hi - lo + 1) / 2;      // 上取整，防死循环
        vector<int> b(n);
        for (int i = 0; i < n; ++i) b[i] = (a[i] >= mid) ? 1 : -1;
        ll cnt = countNonNegative(b);
        ll total = 1LL * n * (n + 1) / 2;
        if (cnt * 2 >= total) lo = mid;
        else hi = mid - 1;
    }
    printf("%lld\\n", lo);
    return 0;
}
```

**三个致命细节**

1. **二分取上整 `(hi - lo + 1) / 2`**。求「最大可行的 mid」时用下取整会死循环（`lo = mid` 且 `mid == lo`）。
2. **树状数组要离线离散化**。`pre[i]` 可达 1e14，不能直接当下标。
3. **减去空区间 `(n + 1)` 个**。前缀和数组有 `n+1` 个元素，`i == j` 时区间为空，要排除。

**造数据要点**

1. **`n = 1`** —— 中位数就是 `a[0]`，卡二分边界。
2. **全相同值** —— 中位数等于该值，卡 `cnt * 2 >= total` 的等号方向。
3. **严格递增 / 递减** —— 卡 `+1/-1` 转化写反。
4. **`n = 1e5` 全 `1e9`** —— 总和 1e14，卡 `int` 溢出。
5. **正负交替** —— 中位数接近 0，卡离散化后的下标映射。
6. **单个极值 + 一堆 0** —— 卡二分上下界的初始值。""",
    },
    {
        "id": "prob_012",
        "q": """【分析这道题】
给定一棵 n 个点的树，q 次询问，每次问 u 到 v 路径上点权最大值。n, q ≤ 1e5。""",
        "a": """**结论**：树上倍增（LCA）+ 路径最值。预处理 `O(n log n)`，单次询问 `O(log n)`。

**为什么不用树剖**

树剖也能做（`O(log²n)`），但代码量是倍增的两倍。查询只有最值、没有修改时，倍增是最省的选择。有修改才上树剖或 LCT。

**倍增的两个数组**

- `up[k][u]`：`u` 往上跳 `2^k` 步到达的节点。
- `mx[k][u]`：`u` 往上跳 `2^k` 步经过的最大点权（含起点不含终点，或含终点不含起点，要统一约定）。

约定：`mx[k][u]` 覆盖 `u` 到 `up[k][u]` 的路径上**除 `up[k][u]` 外**的所有点。

```cpp
#include <bits/stdc++.h>
using namespace std;

const int MAXN = 100005, LOG = 17;
int n, q;
vector<int> g[MAXN];
int val[MAXN], dep[MAXN];
int up[LOG + 1][MAXN], mx[LOG + 1][MAXN];

void dfs(int u, int p) {
    up[0][u] = p;
    mx[0][u] = val[u];                    // 跳到父节点，覆盖 u 自己
    dep[u] = dep[p] + 1;
    for (int v : g[u]) if (v != p) dfs(v, u);
}

int queryMax(int u, int v) {
    int res = INT_MIN;
    if (dep[u] < dep[v]) swap(u, v);
    // 先把 u 提到同层
    int diff = dep[u] - dep[v];
    for (int k = 0; k <= LOG; ++k)
        if (diff >> k & 1) { res = max(res, mx[k][u]); u = up[k][u]; }
    if (u == v) return max(res, val[u]);
    // 一起往上跳
    for (int k = LOG; k >= 0; --k) {
        if (up[k][u] != up[k][v]) {
            res = max({res, mx[k][u], mx[k][v]});
            u = up[k][u];
            v = up[k][v];
        }
    }
    res = max({res, mx[0][u], mx[0][v]});
    return res;
}
```

**四个容易错的地方**

1. **`mx[0][u] = val[u]` 而不是 `val[p]`**。约定不同会导致最终答案漏掉 LCA 或某个端点。
2. **同层后 `u == v` 要单独返回**。直接进第二段循环，`up[k][u] == up[k][v]` 恒成立，什么都不会更新，答案漏掉 LCA。
3. **`LOG` 开够**。`n = 1e5` 需要 `2^17 > 1e5`，开 17 层（0..17）。开 16 层会漏跳。
4. **`dfs` 递归深度 = 树高**。链状树 `n = 1e5` 直接爆栈，必须换 BFS 预处理或加栈。

**BFS 预处理替代（防爆栈）**

```cpp
void bfs(int root) {
    queue<int> q; q.push(root);
    dep[root] = 1; up[0][root] = root; mx[0][root] = val[root];
    while (!q.empty()) {
        int u = q.front(); q.pop();
        for (int v : g[u]) if (v != up[0][u]) {
            dep[v] = dep[u] + 1;
            up[0][v] = u;
            mx[0][v] = val[v];
            q.push(v);
        }
    }
}
```

**造数据要点**

1. **链状树 `1-2-3-...-n`** —— 卡递归爆栈，也卡倍增层数不够。
2. **菊花图（1 连所有）** —— `u`、`v` 都是叶子，LCA 是 1，卡 `u == v` 的判定。
3. **`u == v`** —— 答案应是 `val[u]`，卡漏掉端点的实现。
4. **`u` 是 `v` 的祖先** —— 卡第二段循环不执行的路径。
5. **`n = 1`** —— 最小规模，卡 `up[0][1]` 未初始化。
6. **点权全为负** —— 卡 `res` 初始化为 0。""",
    },
    {
        "id": "prob_013",
        "q": """【分析这道题】
n 个人排队，每个人有身高，求每个人左边第一个比他高的人。n ≤ 1e5。""",
        "a": """**结论**：单调栈，`O(n)`。栈内维护「从栈底到栈顶单调递减」的下标序列。

**思路**

对每个人 `i`，把栈里所有身高 ≤ `h[i]` 的人弹掉（他们被 `i` 挡住了，不可能再成为后面人的答案），此时栈顶就是左边第一个比 `i` 高的人。

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<int> h(n), ans(n, -1);
    vector<int> st;                     // 存下标，单调递减
    for (int i = 0; i < n; ++i) scanf("%d", &h[i]);

    for (int i = 0; i < n; ++i) {
        while (!st.empty() && h[st.back()] <= h[i]) st.pop_back();
        ans[i] = st.empty() ? -1 : st.back();
        st.push_back(i);
    }
    for (int i = 0; i < n; ++i) printf("%d%c", ans[i], i + 1 == n ? '\\n' : ' ');
    return 0;
}
```

**为什么是 `<=` 而不是 `<`**

题目问「第一个比他**高**的人」，即严格大于。身高相同的人不算「更高」，所以要弹掉。

如果把题目改成「第一个不低于他的人」，判定改成 `<`（弹掉严格小的），身高相同的会保留在栈里。

这个等号方向是最容易错的点，两者的输出对身高相同的相邻元素完全不同。

**为什么是 `O(n)`**

每个下标最多入栈一次、出栈一次，总操作 `2n` 次。虽然内层有 `while`，但均摊下来是常数。

**三种变体**

| 题目 | 单调性 | 弹栈条件 |
| --- | --- | --- |
| 左边第一个更高 | 递减栈 | `h[top] <= h[i]` |
| 左边第一个更矮 | 递增栈 | `h[top] >= h[i]` |
| 左边第一个不低于 | 递减栈 | `h[top] < h[i]` |

**边界清单**

| 情况 | 结果 |
| --- | --- |
| 第一个人 | `-1`（栈空） |
| 严格递增 | 全部 `-1`（每次栈都被弹空） |
| 严格递减 | 答案是 `i-1`（栈只 push 不 pop） |
| 全相同 | 全部 `-1`（等号弹掉） |

**造数据要点**

1. **严格递增** —— 答案全 `-1`，卡「栈空时不判」的越界。
2. **严格递减** —— 答案 `i-1`，卡栈只增不减时的大小估算。
3. **全相同** —— 专杀 `<=` / `<` 写反。
4. **`n = 1`** —— 最小规模。
5. **交替高低（`1,100,2,99,3,98,...`）** —— 卡「栈内元素必然连续」的错误假设。
6. **`n = 1e5` 随机** —— 卡 `O(n²)` 暴力。""",
    },
    {
        "id": "prob_014",
        "q": """【分析这道题】
给一个 n × m 的网格，有些格子是障碍，求从左上到右下的路径数。n, m ≤ 1000，答案对 1e9+7 取模。""",
        "a": """**结论**：网格 DP，`O(nm)`。`dp[i][j] = dp[i-1][j] + dp[i][j-1]`（障碍格为 0）。

**为什么不用组合数**

无障碍时答案是 `C(n+m-2, n-1)`，但有障碍就不能直接套公式（需要容斥，复杂度指数级）。DP 是唯一稳妥做法。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;

const int MOD = 1000000007;

int main() {
    int n, m;
    scanf("%d %d", &n, &m);
    vector<string> g(n);
    for (auto& s : g) cin >> s;

    vector<vector<int>> dp(n, vector<int>(m, 0));
    dp[0][0] = (g[0][0] == '.') ? 1 : 0;

    for (int i = 0; i < n; ++i) {
        for (int j = 0; j < m; ++j) {
            if (i == 0 && j == 0) continue;
            if (g[i][j] == '#') { dp[i][j] = 0; continue; }
            int up   = (i > 0) ? dp[i-1][j] : 0;
            int left = (j > 0) ? dp[i][j-1] : 0;
            dp[i][j] = (up + left) % MOD;
        }
    }
    printf("%d\\n", dp[n-1][m-1]);
    return 0;
}
```

**三个坑**

1. **`dp[0][0]` 要判起点是否障碍**。起点是 `#` 时答案是 0，很多实现直接写 `dp[0][0] = 1`，错了。
2. **`up + left` 可能溢出 `int`**。两个都接近 `MOD` 时和接近 `2e9`，超过 `INT_MAX`（2.147e9）临界点。用 `long long` 或先判 `if (a >= MOD - b) a -= MOD`。
3. **取模要在加法后立刻做**。放到最后统一取模，中间值会溢出。

**空间优化（滚动数组）**

```cpp
vector<int> dp(m, 0);
dp[0] = 1;
for (int i = 0; i < n; ++i) {
    for (int j = 0; j < m; ++j) {
        if (g[i][j] == '#') { dp[j] = 0; continue; }
        if (j > 0) dp[j] = (dp[j] + dp[j-1]) % MOD;
        // dp[j] 此时是「上一行的 dp[j]」+「本行的 dp[j-1]」
    }
}
```

滚动数组把空间从 `O(nm)` 降到 `O(m)`，`1000 × 1000 × 4 字节 = 4MB` → `4KB`。

**边界清单**

| 情况 | 结果 |
| --- | --- |
| 起点或终点是障碍 | 0 |
| `n = 1` 或 `m = 1` | 只有一条路径（若无障碍） |
| 全障碍 | 0 |
| 无障碍 `n = m = 1000` | `C(1998, 999) % MOD` |

**造数据要点**

1. **起点 `#`** —— 卡 `dp[0][0] = 1` 的写死。
2. **终点 `#`** —— 答案 0，卡没判终点。
3. **`n = 1, m = 1000`** —— 一维退化，卡 `dp[i-1][j]` 越界。
4. **`n = m = 1000` 无障碍** —— 答案巨大，卡不取模。
5. **中间一整列障碍** —— 卡把「取模」放到最后的实现。
6. **只留一条蛇形通路** —— 答案 1，卡各种剪枝错误。""",
    },
    {
        "id": "prob_015",
        "q": """【分析这道题】
给定 n 个数，q 次操作：把区间 [l, r] 全部加上 v；查询区间 [l, r] 的和。n, q ≤ 1e5。要求代码尽量短。""",
        "a": """**结论**：差分 + 两个树状数组（也叫「树状数组维护区间加区间和」），代码比线段树短一半，常数更小。

**原理推导**

设原数组 `a`，差分数组 `d[i] = a[i] - a[i-1]`。区间加 `[l, r] += v` 等价于 `d[l] += v, d[r+1] -= v`。

前缀和：

```
sum(1..x) = Σ_{i=1..x} a[i]
          = Σ_{i=1..x} Σ_{j=1..i} d[j]
          = Σ_{j=1..x} d[j] * (x - j + 1)
          = (x+1) * Σ d[j] - Σ j*d[j]
```

所以维护两个 BIT：`B1` 存 `d[j]`，`B2` 存 `j*d[j]`。

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

struct BIT {
    int n;
    vector<ll> t;
    BIT(int n) : n(n), t(n + 1, 0) {}
    void add(int i, ll v) { for (; i <= n; i += i & -i) t[i] += v; }
    ll sum(int i) const { ll s = 0; for (; i > 0; i -= i & -i) s += t[i]; return s; }
};

int n, q;
BIT B1(n), B2(n);   // 注意：全局构造要用常量，实际写成指针或 init 函数

void rangeAdd(int l, int r, ll v) {
    B1.add(l, v);      B2.add(l, v * l);
    if (r + 1 <= n) { B1.add(r + 1, -v); B2.add(r + 1, -v * (r + 1)); }
}

ll prefixSum(int x) {
    return (x + 1) * B1.sum(x) - B2.sum(x);
}

ll rangeSum(int l, int r) {
    return prefixSum(r) - prefixSum(l - 1);
}
```

**为什么代码短**

| 做法 | 行数 | 常数 |
| --- | --- | --- |
| 线段树 + lazy | 80~100 行 | 每次操作 2 次递归下降 |
| 双 BIT | 30~40 行 | 每次操作 4 次 while 循环 |

线段树的 `pushdown` 和 `apply` 是纯模板负担，区间加场景用 BIT 更合适。

**边界与溢出**

1. **`B2.add(l, v * l)` 会溢出**。`v = 1e9, l = 1e5`，乘积 1e14，`ll` 够用；但若 `v` 到 1e18 就要改用 `__int128`。
2. **`r + 1 > n` 时不能调 `B1.add`**。越界会死循环（`i += i & -i` 无限增长到溢出后变负）。
3. **`n = 1`**：`rangeAdd(1, 1, v)` 只更新 `B1[1]`、`B2[1]`，`r+1=2 > n` 跳过，正确。
4. **负数 `v`**：BIT 支持负数，无需特殊处理。

**什么时候还是该用线段树**

- 需要区间乘、区间赋值、区间最值
- 需要维护「区间历史最值」这类复杂标记
- 需要可持久化

区间加 + 区间和是 BIT 的最优场景，别硬上线段树。

**造数据要点**

1. **`n = 1, q = 1`** —— 卡 `r+1` 越界。
2. **全区间加 + 全区间查询** —— 卡 `prefixSum(n)` 的边界。
3. **`l = r` 的单点加** —— 卡 `rangeAdd` 的退化。
4. **`v` 取 1e9、操作 1e5 次** —— 累计 1e14，卡 `int` 溢出。
5. **负 `v` 混合正 `v`** —— 卡「差分数组非负」的错误假设。
6. **反复查 `[1, 1]`** —— 卡 `l-1 = 0` 时 `prefixSum(0)` 的处理。""",
    },
    {
        "id": "prob_016",
        "q": """【分析这道题】
n 个数围成一圈，每次可以合并相邻两个数，得分是两数之和，求合并成一个数的最大总得分。n ≤ 300。""",
        "a": """**结论**：区间 DP + 环形破链。`O(n³) = 2.7e7`，1 秒内可过。环形问题把数组复制一份接到末尾，枚举长度 n 的起点。

**为什么是 `O(n³)`**

区间 DP 标准形式：`f[l][r]` 表示把 `[l, r]` 合并成一个数的最大得分，枚举断点 `k`：

```
f[l][r] = max over k in [l, r-1] ( f[l][k] + f[k+1][r] + sum(l..r) )
```

状态数 `O(n²)`，每个状态枚举 `O(n)` 个断点，总 `O(n³)`。`n = 300` 时约 2.7e7 次操作，可以过；`n = 1000` 就过不了了。

**环形处理**

复制数组：`a[i + n] = a[i]`，在长度 `2n` 上做区间 DP，答案是 `max over i in [1, n+1] of f[i][i+n-1]`。

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    int N = 2 * n;
    vector<int> a(N + 1), pre(N + 1, 0);
    for (int i = 1; i <= n; ++i) { scanf("%d", &a[i]); a[i + n] = a[i]; }
    for (int i = 1; i <= N; ++i) pre[i] = pre[i-1] + a[i];

    auto sum = [&](int l, int r) { return pre[r] - pre[l-1]; };

    // f[l][r]，用 vector 避免大数组栈溢出
    vector<vector<int>> f(N + 2, vector<int>(N + 2, 0));

    for (int len = 2; len <= n; ++len) {           // 只合并到长度 n
        for (int l = 1; l + len - 1 <= N; ++l) {
            int r = l + len - 1;
            f[l][r] = INT_MIN;
            for (int k = l; k < r; ++k) {
                f[l][r] = max(f[l][r], f[l][k] + f[k+1][r] + sum(l, r));
            }
        }
    }

    int ans = 0;
    for (int i = 1; i <= n; ++i) ans = max(ans, f[i][i + n - 1]);
    printf("%d\\n", ans);
    return 0;
}
```

**四个容易错的地方**

1. **`len` 只枚举到 `n`**。枚举到 `2n` 会算多余状态，答案还可能被「绕两圈」污染。
2. **起点范围 `1..n`**。`i + n - 1 <= 2n` 要求 `i <= n + 1`，但实际有效起点只有 `1..n`（`i = n+1` 等价于 `i = 1`）。
3. **`f[l][r]` 初值 `INT_MIN`**。初值 0 时，全负数数据的答案是错的（0 比真实负分大）。
4. **`N = 2n` 的数组要开 `2n + 2`**。`r` 最大到 `2n`，`k+1` 到 `2n+1`。

**空间与时间**

- 空间：`(2n+2)² × 4 字节`，`n = 300` 时约 1.4MB，可以。
- 时间：`n³` 常数较大（三重循环 + 函数调用），`n = 300` 实测约 0.3~0.8 秒。若超时，把 `sum` 内联展开、`f` 用一维数组降维。

**造数据要点**

1. **`n = 1`** —— 不需要合并，答案 0，卡 `len` 循环一次不进的初始化。
2. **`n = 2`** —— 只有一种合并方式，答案 `a[0]+a[1]`，卡环形复制后重复计算。
3. **全相同值** —— 答案 = `(n-1) * sum`，卡漏乘。
4. **全负数** —— 卡 `f` 初值为 0。
5. **`n = 300` 全随机** —— 卡 `O(n³)` 的实现常数（三重循环写太重会超时）。
6. **递增序列** —— 卡贪心（每次合最小两个）的错误解法。""",
    },
    {
        "id": "prob_017",
        "q": """【分析这道题】
n 个点 m 条边，边权非负，求 1 到 n 的最短路。n, m ≤ 2e5。""",
        "a": """**结论**：Dijkstra + 堆优化，`O((n+m) log n)`。边权非负是前提，有负权必须换 SPFA 或 Bellman-Ford。

**为什么不能用 SPFA**

SPFA 在随机图上快，但最坏 `O(nm) = 4e10`，出题人随便构造一个网格图就能卡死。边权非负时 Dijkstra 有严格保证，不要赌。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;
typedef pair<ll,int> P;      // (距离, 节点)

int main() {
    int n, m;
    scanf("%d %d", &n, &m);
    vector<vector<pair<int,int>>> g(n + 1);
    for (int i = 0; i < m; ++i) {
        int u, v, w;
        scanf("%d %d %d", &u, &v, &w);
        g[u].push_back({v, w});
        // 无向图再加一行 g[v].push_back({u, w});
    }

    const ll INF = LLONG_MAX / 4;          // 防溢出
    vector<ll> dist(n + 1, INF);
    vector<char> done(n + 1, 0);
    priority_queue<P, vector<P>, greater<P>> pq;

    dist[1] = 0;
    pq.push({0, 1});
    while (!pq.empty()) {
        auto [d, u] = pq.top(); pq.pop();
        if (done[u]) continue;             // 关键：跳过过期条目
        done[u] = 1;
        for (auto [v, w] : g[u]) {
            if (dist[u] + w < dist[v]) {
                dist[v] = dist[u] + w;
                pq.push({dist[v], v});
            }
        }
    }
    printf("%lld\\n", dist[n] >= INF ? -1 : dist[n]);
    return 0;
}
```

**四个关键点**

1. **`if (done[u]) continue`**。堆里会有同一个节点的多个条目（每次松弛都 push），不过滤的话复杂度退化。
2. **`INF = LLONG_MAX / 4`**。用 `LLONG_MAX` 做加法会溢出成负数，`dist[u] + w < dist[v]` 判断全错。
3. **`priority_queue` 默认大根堆**。要最小堆必须传 `greater<P>`，漏了就是「按距离从大到小出队」，答案全错。
4. **`done[u]` 用 `char` 不用 `bool`**。`vector<bool>` 是位压缩，访问有额外开销。

**为什么最早出堆的 dist 就是最终答案**

边权非负 → 已确定的点不可能被更短的路径更新。所以第一次出堆时 `dist[u]` 就是最短路，标记 `done` 后不再改。

有负权时这个性质不成立，Dijkstra 就废了。

**边界清单**

| 情况 | 处理 |
| --- | --- |
| `1` 到 `n` 不连通 | 输出 -1（`dist[n] >= INF`） |
| `n = 1` | 答案是 0，直接输出 |
| 自环 `u == v` | 不影响（`dist[u] + w > dist[u]`，w > 0） |
| 重边 | 保留最小的那条即可，多余的会自然被松弛过滤 |
| 边权为 0 | Dijkstra 仍然正确（非负即可） |

**造数据要点**

1. **不连通图** —— 卡不判 `INF` 直接输出巨大值。
2. **链状图 `1-2-...-n`，`n = 2e5`** —— 卡递归实现的爆栈。
3. **菊花图 + 长链** —— 专卡 SPFA（反复入队）。
4. **网格图带 0 权边** —— 卡把 `done` 判定放在松弛后的实现。
5. **重边 + 自环混合** —— 卡邻接表大小估算。
6. **`n = 1`** —— 最小规模，卡起点终点重合。""",
    },
    {
        "id": "prob_018",
        "q": """【分析这道题】
求 1 到 n 中有多少个数满足：十进制表示中不含数字 4，且能被 7 整除。n ≤ 1e18。""",
        "a": """**结论**：数位 DP。状态 `(位置, 是否含4, 余数, 是否顶上限)`，`O(19 × 2 × 7 × 2)`，几乎瞬间。

**为什么不能用暴力或容斥**

`n = 1e18`，暴力枚举不可能。容斥要算「不含 4 且被 7 整除」，两个条件耦合，容斥公式很难写对。数位 DP 是这类「计数 + 数位限制」的标准解法。

**状态设计**

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

string s;
ll memo[20][2][7][2];
bool vis[20][2][7][2];

ll dfs(int pos, bool has4, int rem, bool limit) {
    if (pos == (int)s.size()) return (!has4 && rem == 0) ? 1 : 0;
    if (!limit && vis[pos][has4][rem]) return memo[pos][has4][rem][0];
    // 注意：limit 状态下不能记忆化（答案依赖具体上界）

    int up = limit ? (s[pos] - '0') : 9;
    ll res = 0;
    for (int d = 0; d <= up; ++d) {
        res += dfs(pos + 1,
                   has4 || (d == 4),
                   (rem * 10 + d) % 7,
                   limit && (d == up));
    }
    if (!limit) { vis[pos][has4][rem] = true; memo[pos][has4][rem][0] = res; }
    return res;
}

ll solve(ll n) {
    s = to_string(n);
    memset(vis, 0, sizeof(vis));
    return dfs(0, false, 0, true);
}

int main() {
    ll n;
    scanf("%lld", &n);
    printf("%lld\\n", solve(n));
    return 0;
}
```

**三个必须写对的地方**

1. **前导 0 的处理**。本题不含 4、整除 7，前导 0 不影响（0 不是 4，且前导 0 不改变余数）。但如果是「不含数字 0」的题，就必须加 `started` 标记区分前导 0 和真正的 0。
2. **`limit && d == up`**。写成 `limit && d == up` 是「上一位顶了上限、这一位也顶」，只有这样才能继续受限。写成 `limit` 会让所有分支都受限，答案偏小。
3. **`limit` 状态不记忆化**。顶上限时答案依赖于 `n` 的具体前缀，缓存下来会串味。只有 `!limit` 才能存。

**为什么 `memo` 只用 4 维里的 3 维**

`limit` 只有 true/false 两种，但 true 的情况不能复用，所以实际只缓存 `limit == false`，数组第 4 维可以省掉。上面代码保留了 4 维是为了直观，索引写死 `[0]`。

**边界清单**

| 情况 | 结果 |
| --- | --- |
| `n < 7` | 0（没有正整数同时满足） |
| `n = 7` | 1（数字 7） |
| `n = 1e18` | 需要 `long long`，`to_string` 正常 |
| `n = 0` | 0（题目一般要求 `n ≥ 1`） |
| 含 4 的数 | 全部排除，包括 4 本身 |

**造数据要点**

1. **`n = 0` / `n = 1`** —— 最小规模，卡 `to_string(0)` 长度为 1 的处理。
2. **`n = 1e18`** —— 卡 `int` 溢出，也卡递归深度（19 层，安全）。
3. **`n = 444444444444444444`** —— 大量 4，答案接近 0，卡 `has4` 传递。
4. **`n = 999999999999999999`** —— 上界全 9，卡 `limit` 判定。
5. **`n` 恰好是 7 的倍数且含 4（如 14、47）** —— 卡两个条件的组合错误。
6. **`n = 7`、`n = 14`** —— 小值手推验证正确性。""",
    },
    {
        "id": "prob_019",
        "q": """【分析这道题】
有 n 个任务，每个任务有截止时间和耗时，求最多能完成几个。n ≤ 1e5。""",
        "a": """**结论**：按截止时间排序 + 大根堆反悔贪心。`O(n log n)`。

**为什么不是普通贪心**

按「耗时短的优先」：反例 `[(ddl=2, cost=2), (ddl=1, cost=1)]`，先做短的（cost=1），再做长的（cost=2），总耗时 3 > ddl=2，只能完成 1 个。但正确做法是先做 `ddl=1` 的再做 `ddl=2` 的？总耗时 3 也超。实际最优是只做 `ddl=1` 那个，答案 1。普通贪心容易算错。

按「截止早的优先」：反例 `[(ddl=1, cost=1), (ddl=2, cost=100)]`，先做第一个，后面的做不了，答案 1，正确。但换成 `[(ddl=2, cost=100), (ddl=3, cost=1), (ddl=3, cost=1)]`，按截止排序后先做 cost=100 的，后面两个都做不了，答案 1；最优是跳过第一个，做后两个，答案 2。

**反悔贪心**

按截止时间排序，逐个考虑任务：

1. 若当前总耗时 + 该任务耗时 ≤ 截止时间 → 直接加入。
2. 否则，若该任务耗时 < 堆中最大耗时 → 用当前任务替换掉堆中最大耗时的任务（反悔：放弃那个耗时长的，换成当前这个更短的）。

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<pair<int,int>> jobs(n);      // (截止, 耗时)
    for (auto& j : jobs) scanf("%d %d", &j.first, &j.second);
    sort(jobs.begin(), jobs.end());      // 按截止时间升序

    priority_queue<int> pq;              // 大根堆，存已选任务的耗时
    long long total = 0;
    for (auto [ddl, cost] : jobs) {
        if (total + cost <= ddl) {
            pq.push(cost);
            total += cost;
        } else if (!pq.empty() && pq.top() > cost) {
            total -= pq.top(); pq.pop();
            pq.push(cost);
            total += cost;
        }
    }
    printf("%d\\n", (int)pq.size());
    return 0;
}
```

**为什么反悔是对的**

贪心的局部最优是「当前截止时间下，选耗时最短的一批」。堆里存的是已选任务，当新任务让总耗时超限时，用更短的替换最长的，能在不减少任务数的前提下把总耗时降到最低，为后面留出更多空间。这是「交换论证」的标准应用。

**注意点**

1. **排序键用截止时间，不是耗时**。按耗时排会让反悔失效。
2. **`total` 用 `long long`**。`n = 1e5`、`cost = 1e9` 时总和 1e14。
3. **替换条件用 `pq.top() > cost` 严格大于**。等于时替换没意义（总耗时不变），但也不影响正确性。
4. **截止时间可能为 0 或负**。校验器应拦截，标程用 `total + cost <= ddl` 天然排除。

**边界清单**

| 情况 | 结果 |
| --- | --- |
| 所有任务 `ddl = 0` | 0（一个都做不了） |
| 所有任务 `cost = 0` | `n`（全做） |
| `n = 1` | 0 或 1，看 `cost <= ddl` |
| 截止时间全相同 | 按耗时从小到大选，直到超限 |

**造数据要点**

1. **`ddl = 0` 全 0** —— 答案 0，卡 `total <= ddl` 的等号。
2. **`cost = 0` 全 0** —— 答案 `n`，卡「耗时为 0 时不入堆」的实现。
3. **`[(2,100),(3,1),(3,1)]` 反例** —— 专杀「按截止排序后直接选」的贪心。
4. **`n = 1e5`，`ddl = 1e9`，`cost = 1`** —— 全都能做，卡 `int` 累计溢出。
5. **截止时间递增、耗时递增** —— 卡「全都做不了」的分支。
6. **`n = 1`** —— 最小规模。""",
    },
    {
        "id": "prob_020",
        "q": """【分析这道题】
给定 n 个点的坐标，求凸包周长。n ≤ 1e5，坐标绝对值 ≤ 1e9。""",
        "a": """**结论**：Andrew 单调链算法（水平序），`O(n log n)`。比 Graham 扫描好写、不用处理极角排序的退化。

**核心步骤**

1. 按 `(x, y)` 字典序排序，去重（重合点会产生零面积多边形）。
2. 从左到右扫一遍，维护下凸壳：`while (cross <= 0) pop`。
3. 从右到左扫一遍，维护上凸壳。
4. 两段拼起来就是完整凸包。

**叉积判定**

`cross(O, A, B) = (A-O) × (B-O)`。

- `> 0`：`B` 在 `OA` 左侧（逆时针）
- `= 0`：三点共线
- `< 0`：`B` 在 `OA` 右侧（顺时针）

求凸包要**保留左转**，所以 `while (cross <= 0) pop`（弹掉右转和共线）。

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

struct Pt {
    ll x, y;
    bool operator<(const Pt& o) const { return x != o.x ? x < o.x : y < o.y; }
    bool operator==(const Pt& o) const { return x == o.x && y == o.y; }
};

ll cross(const Pt& o, const Pt& a, const Pt& b) {
    return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
}

vector<Pt> convexHull(vector<Pt> p) {
    sort(p.begin(), p.end());
    p.erase(unique(p.begin(), p.end()), p.end());
    int n = p.size();
    if (n <= 2) return p;

    vector<Pt> h(2 * n);
    int k = 0;
    // 下凸壳
    for (int i = 0; i < n; ++i) {
        while (k >= 2 && cross(h[k-2], h[k-1], p[i]) <= 0) --k;
        h[k++] = p[i];
    }
    // 上凸壳
    for (int i = n - 2, t = k + 1; i >= 0; --i) {
        while (k >= t && cross(h[k-2], h[k-1], p[i]) <= 0) --k;
        h[k++] = p[i];
    }
    h.resize(k - 1);        // 最后一个点与第一个点重合，去掉
    return h;
}

double perimeter(const vector<Pt>& h) {
    double s = 0;
    int n = h.size();
    for (int i = 0; i < n; ++i) {
        int j = (i + 1) % n;
        ll dx = h[i].x - h[j].x, dy = h[i].y - h[j].y;
        s += sqrt((double)(dx * dx + dy * dy));
    }
    return s;
}
```

**四个关键点**

1. **必须去重**。重合点会让 `cross` 恒为 0，下凸壳被弹空，`k` 变成负数。
2. **`cross <= 0` 而不是 `< 0`**。用 `< 0` 会保留共线点，多边形的边数变多；某些题要求「凸包上共线点也算」，那时才改 `<=` 为 `<`。
3. **`<= 2` 个点直接返回**。一个点周长 0，两个点周长是两点距离的 2 倍（往返），要按题意处理。
4. **`dx * dx` 溢出**。坐标 1e9，差值 2e9，平方 4e18，在 `ll` 范围内（9.2e18），但必须用 `ll`。

**精度**

`sqrt(double)` 有 1e-15 相对误差，答案要求 1e-6 精度时，`n = 1e5` 条边累计误差约 1e-10，安全。要更稳用 `long double`。

**边界清单**

| 情况 | 处理 |
| --- | --- |
| 所有点共线 | 凸包退化成线段，周长按题意（往返 or 单程） |
| 所有点重合 | 去重后只剩 1 个点，周长 0 |
| `n = 1` / `n = 2` | 特判 |
| 点集是矩形 | 凸包 4 个顶点，周长正确 |

**造数据要点**

1. **所有点共线** —— 卡 `cross <= 0` 把整条线弹空。
2. **点全部重合（`n = 1e5` 同一点）** —— 卡去重。
3. **正三角形/正方形精确顶点** —— 答案是整齐值，卡精度。
4. **`n = 1e5` 随机圆内点** —— 凸包点数约 `n^(1/3)`，卡 `O(n²)` 枚举。
5. **坐标 ±1e9** —— 卡 `int` 溢出。
6. **`n = 1`、`n = 2`** —— 最小规模。""",
    },
    {
        "id": "prob_021",
        "q": """【分析这道题】
给定 n 个整数，求逆序对个数。n ≤ 5e5，值域 |a[i]| ≤ 1e9。""",
        "a": """**结论**：归并排序求逆序对，`O(n log n)`，`5e5` 约 1e7 次操作，稳过。树状数组也能做但要离散化。

**归并的核心**

合并两个有序段时，若右段的 `b[j] < a[i]`，则 `a[i..mid]` 全部与 `b[j]` 构成逆序对，一次加 `mid - i + 1`。

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

ll ans = 0;
vector<int> tmp;

void mergeSort(vector<int>& a, int l, int r) {
    if (l >= r) return;
    int m = l + (r - l) / 2;
    mergeSort(a, l, m);
    mergeSort(a, m + 1, r);

    int i = l, j = m + 1, k = l;
    while (i <= m && j <= r) {
        if (a[i] <= a[j]) tmp[k++] = a[i++];      // <= 保证相等不计数
        else {
            ans += m - i + 1;                      // 关键：一次加一整段
            tmp[k++] = a[j++];
        }
    }
    while (i <= m) tmp[k++] = a[i++];
    while (j <= r) tmp[k++] = a[j++];
    for (int t = l; t <= r; ++t) a[t] = tmp[t];
}

int main() {
    int n;
    scanf("%d", &n);
    vector<int> a(n);
    for (auto& x : a) scanf("%d", &x);
    tmp.resize(n);
    mergeSort(a, 0, n - 1);
    printf("%lld\\n", ans);
    return 0;
}
```

**三个必须写对的地方**

1. **`a[i] <= a[j]` 用 `<=`**。用 `<` 时相等元素也会被算成逆序对，答案偏大。逆序对定义是 `i < j 且 a[i] > a[j]`，严格大于。
2. **`ans` 用 `long long`**。`n = 5e5` 时逆序对最多约 `1.25e11`，`int` 必爆。
3. **`tmp` 是全局复用的**。每次递归 `resize` 会拖慢十倍，一次开够。

**为什么比树状数组好**

| 做法 | 行数 | 常数 | 是否需要离散化 |
| --- | --- | --- | --- |
| 归并排序 | 25 | 小 | 不需要 |
| 树状数组 | 35 | 更小 | 需要（值域 1e9） |
| 暴力 | 8 | 爆炸 | 不需要 |

`5e5` 规模下归并约 0.15 秒，树状数组约 0.10 秒，差距不大。归并胜在不用离散化，代码更短。

**边界清单**

| 情况 | 结果 |
| --- | --- |
| 已升序 | 0 |
| 已降序 | `n(n-1)/2` |
| 全相同 | 0（`<=` 不计） |
| `n = 1` | 0 |
| 含负数 | 正常，比较大小即可 |

**造数据要点**

1. **严格降序 `n = 5e5`** —— 答案 1.25e11，卡 `int` 溢出。
2. **全相同** —— 答案 0，专卡 `<=` / `<` 写反。
3. **`n = 1`** —— 最小规模。
4. **已升序** —— 答案 0，卡「叶子返回 0」的初始化。
5. **两段各自有序、整体交错** —— 卡「只统计跨段」的实现。
6. **`n = 5e5` 随机** —— 卡 `O(n²)` 暴力。""",
    },
    {
        "id": "prob_022",
        "q": """【分析这道题】
给一个数组，多次询问「区间内不同数的个数」。n, q ≤ 1e5。""",
        "a": """**结论**：离线 + 树状数组。按右端点排序询问，扫一遍数组，每个数只在最后一次出现的位置记 1。`O((n+q) log n)`。

**核心思想**

对固定右端点 `r`，区间 `[l, r]` 内不同数个数 = 位置 `≥ l` 且「是该数在 `[1, r]` 中最后出现位置」的个数。

因为每个数在 `[l, r]` 里若出现过，它的最后一次出现一定 `> l`；若没出现过，最后一次出现在 `l` 之前。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;

struct Query { int l, r, id; };

int main() {
    int n, q;
    scanf("%d %d", &n, &q);
    vector<int> a(n + 1);
    for (int i = 1; i <= n; ++i) scanf("%d", &a[i]);

    vector<Query> qs(q);
    for (int i = 0; i < q; ++i) {
        scanf("%d %d", &qs[i].l, &qs[i].r);
        qs[i].id = i;
    }
    sort(qs.begin(), qs.end(), [](const Query& x, const Query& y) {
        return x.r < y.r;                       // 按右端点升序
    });

    vector<int> bit(n + 1, 0), ans(q);
    auto add = [&](int i, int v) { for (; i <= n; i += i & -i) bit[i] += v; };
    auto sum = [&](int i) { int s = 0; for (; i > 0; i -= i & -i) s += bit[i]; return s; };

    unordered_map<int,int> last;                // 值 -> 最后出现位置
    int ptr = 1;
    for (auto& qu : qs) {
        while (ptr <= qu.r) {
            auto it = last.find(a[ptr]);
            if (it != last.end()) add(it->second, -1);   // 旧位置清掉
            add(ptr, 1);                                  // 新位置记 1
            last[a[ptr]] = ptr;
            ++ptr;
        }
        ans[qu.id] = sum(qu.r) - sum(qu.l - 1);
    }
    for (int x : ans) printf("%d\\n", x);
    return 0;
}
```

**三个关键点**

1. **必须离线**。询问按 `r` 排序，才能保证「扫到 `r` 时，`[1, r]` 的状态是对的」。
2. **旧位置要 `-1`**。只 `add(ptr, 1)` 不清旧位置，同一个数会被重复计数。
3. **`unordered_map` 可能被卡**。值域 1e9 且有反哈希构造时，改用离散化 + 数组。`a[i]` 若在 `int` 范围内且题不针对，`unordered_map` 够用。

**在线版本的方案**

强制在线（不许离线排序）时，用**主席树**：`root[i]` 维护 `[1, i]` 的「最后出现位置」版本，查询 `[l, r]` 就是在 `root[r]` 上查位置 `≥ l` 的 1 的个数。`O((n+q) log n)`，空间 `O(n log n)`。

**边界清单**

| 情况 | 处理 |
| --- | --- |
| `l == r` | 答案 1（单元素） |
| 全相同 | 答案 1 |
| 全不同 | 答案 `r-l+1` |
| `n = q = 1` | 正常 |
| 值为负数 | 离散化或 `unordered_map` 都支持 |

**造数据要点**

1. **全相同值** —— 答案恒 1，卡「不去重直接数」的实现。
2. **全不同值** —— 答案 = 区间长度，卡「数最后出现位置」写错。
3. **`q = 1e5` 全问 `[1, n]`** —— 卡「每次重扫」的 `O(nq)` 实现。
4. **询问右端点乱序** —— 卡离线排序漏做。
5. **`n = 1, q = 1`** —— 最小规模。
6. **`a[i]` 全为 1e9 和 -1e9 交替** —— 卡 `unordered_map` 的反哈希。""",
    },
    {
        "id": "prob_023",
        "q": """【分析这道题】
求 a^b mod p，其中 b 是一个长度 1e5 的十进制字符串。""",
        "a": """**结论**：欧拉降幂（扩展欧拉定理）。`a^b mod p = a^(b mod φ(p) + φ(p)) mod p`（当 `b ≥ φ(p)` 时）。

**为什么不能直接读 b**

`b` 有 1e5 位，超出任何整数类型。要么用大整数（慢），要么降幂。

**欧拉定理**

若 `gcd(a, p) = 1`，则 `a^φ(p) ≡ 1 (mod p)`，所以指数可以对 `φ(p)` 取模。

扩展版（不要求互质）：

```
a^b ≡ a^(b mod φ(p))         若 b < φ(p)
a^b ≡ a^(b mod φ(p) + φ(p))  若 b ≥ φ(p)
```

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

ll phi(ll n) {
    ll r = n;
    for (ll i = 2; i * i <= n; ++i) {
        if (n % i == 0) {
            r = r / i * (i - 1);
            while (n % i == 0) n /= i;
        }
    }
    if (n > 1) r = r / n * (n - 1);
    return r;
}

ll qpow(ll a, ll b, ll mod) {
    ll r = 1 % mod;
    a %= mod;
    while (b) {
        if (b & 1) r = (__int128)r * a % mod;
        a = (__int128)a * a % mod;
        b >>= 1;
    }
    return r;
}

int main() {
    ll a, p;
    string b;
    cin >> a >> b >> p;

    ll ph = phi(p);

    // 把 b 对 ph 取模，同时记录 b 是否 >= ph
    ll rem = 0;
    bool big = false;
    for (char c : b) {
        rem = (rem * 10 + (c - '0')) % ph;
        if (rem >= ph) big = true;          // 注意这里判断的是累加后的值
    }
    // 更稳的判法：单独算一次「b >= ph」
    // 用 long double 或逐位比较

    ll exp = big ? rem + ph : rem;
    printf("%lld\\n", qpow(a, exp, p));
    return 0;
}
```

**三个坑**

1. **`b >= φ(p)` 的判定**。`rem` 是取模后的值，`rem >= ph` 不成立也可能原始 `b >= ph`（比如 `b = ph + 1`，`rem = 1`）。正确做法是**单独用字符串比较**：把 `ph` 转成字符串，长度更短的 `b` 一定小；长度相同则字典序比。
2. **`a` 和 `p` 不互质**。扩展欧拉定理就是为了这个场景，公式里必须加 `+ φ(p)`。
3. **乘法溢出**。`p` 到 1e9 时 `a * a` 可达 1e18，刚好在 `ll` 边界；`p` 到 1e18 必须用 `__int128`。

**正确的 `b >= ph` 判定**

```cpp
bool gePhi(const string& b, ll ph) {
    string s = to_string(ph);
    if (b.size() != s.size()) return b.size() > s.size();
    return b >= s;
}
```

**边界清单**

| 情况 | 处理 |
| --- | --- |
| `p = 1` | 答案 0，`qpow` 的 `1 % mod` 处理 |
| `b = "0"` | 答案 1（`a^0`），除非 `a = 0` 且约定 `0^0` |
| `a = 0` | `b > 0` 时答案 0 |
| `b` 有前导 0 | 字符串比较会错，先 `strip` 前导 0 |

**造数据要点**

1. **`p = 1`** —— 答案 0，卡 `qpow` 初值写成 1。
2. **`b = "0"`** —— 答案 1，卡 `rem + ph` 的错误加法。
3. **`b` 恰好等于 `φ(p)`** —— 边界，卡 `>` / `>=` 判定。
4. **`b` 长度 1e5 全 9** —— 卡 `int` 读入（会溢出）。
5. **`a` 与 `p` 不互质（如 `a=2, p=4`）** —— 卡不写 `+ φ(p)` 的实现。
6. **`p = 1e9+7`（质数）** —— `φ(p) = p-1`，验证标准路径。""",
    },
    {
        "id": "prob_024",
        "q": """【分析这道题】
有 n 个物品，每个有重量和价值，背包容量 V，每件物品可以取任意多次。n ≤ 100，V ≤ 1e5。""",
        "a": """**结论**：完全背包，一维数组**正序**遍历。`O(nV) = 1e7`。

**与 01 背包的唯一区别**

```cpp
// 01 背包：倒序
for (int j = V; j >= w; --j) dp[j] = max(dp[j], dp[j-w] + v);

// 完全背包：正序
for (int j = w; j <= V; ++j) dp[j] = max(dp[j], dp[j-w] + v);
```

只差一个循环方向，语义完全不同。

**为什么正序就是「无限次」**

正序遍历时，`dp[j-w]` 已经在本轮被更新过（可能已经包含了当前物品）。所以 `dp[j]` 可以由「已经取过当前物品的 `dp[j-w]`」推导，等价于允许重复取。

倒序时 `dp[j-w]` 还是上一轮的状态（不含当前物品），所以每件最多一次。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    int n, V;
    scanf("%d %d", &n, &V);
    vector<long long> dp(V + 1, 0);
    for (int i = 0; i < n; ++i) {
        int w, v;
        scanf("%d %d", &w, &v);
        for (int j = w; j <= V; ++j)                 // 正序
            dp[j] = max(dp[j], dp[j - w] + v);
    }
    printf("%lld\\n", dp[V]);
    return 0;
}
```

**三种背包的统一视角**

| 类型 | 内层方向 | 含义 |
| --- | --- | --- |
| 01 | `V → w` | 每件 0/1 次 |
| 完全 | `w → V` | 每件无限次 |
| 多重（`c[i]` 次） | 二进制拆分后按 01 | 每件 `c[i]` 次 |

多重背包的二进制拆分：把 `c[i]` 拆成 `1, 2, 4, ..., 2^k, 剩余`，每份当成一个 01 物品。`c[i] = 13` 拆成 `1, 2, 4, 6`，四件 01 物品能组合出 0..13 任意数量。

**边界清单**

| 情况 | 处理 |
| --- | --- |
| `w[i] = 0, v[i] > 0` | **完全背包会死循环**（`j` 从 0 开始，`j - 0 = j` 自身更新自身，无限增大）。必须特判：`w = 0` 且 `v > 0` 时答案无限大 |
| `w[i] = 0, v[i] <= 0` | 跳过该物品 |
| `V = 0` | 答案 0 |
| `w[i] > V` | 内层不执行，自动跳过 |

**`w = 0` 是必考的 hack 点**

完全背包遇到 `w = 0` 且 `v > 0`，理论上可以取无限次，答案是无穷大。题目要么保证 `w ≥ 1`，要么要求输出特殊标记。标程不特判就会死循环或输出错误值。

**造数据要点**

1. **`w = 0, v > 0`** —— 卡死循环，最高优先级。
2. **`V = 0`** —— 答案 0，卡 `dp` 大小。
3. **`n = 100, V = 1e5` 全随机** —— 卡 `O(2^n)` 暴搜。
4. **所有 `w = 1`** —— 答案 = 前 V 大价值重复取，卡贪心。
5. **`v` 全为负** —— 答案 0（一个都不取），卡 `dp` 初值。
6. **`w` 全大于 `V`** —— 答案 0，卡内层循环上界。""",
    },
    {
        "id": "prob_025",
        "q": """【分析这道题】
给一个 n 个点 m 条边的图，求最小生成树。n, m ≤ 2e5，边权可能为负。""",
        "a": """**结论**：Kruskal + 并查集，`O(m log m)`。边权为负不影响正确性，Kruskal 对任意实数权都成立。

**为什么负权不影响**

Kruskal 的正确性来自**割性质**：任意割上权值最小的边必在某棵 MST 中。这个性质与权值正负无关，只要求能比较大小。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

struct Edge { int u, v; ll w; };

struct DSU {
    vector<int> p, sz;
    explicit DSU(int n) : p(n + 1), sz(n + 1, 1) { iota(p.begin(), p.end(), 0); }
    int find(int x) { while (p[x] != x) { p[x] = p[p[x]]; x = p[x]; } return x; }
    bool unite(int a, int b) {
        a = find(a); b = find(b);
        if (a == b) return false;
        if (sz[a] < sz[b]) swap(a, b);
        p[b] = a; sz[a] += sz[b];
        return true;
    }
};

int main() {
    int n, m;
    scanf("%d %d", &n, &m);
    vector<Edge> es(m);
    for (auto& e : es) scanf("%d %d %lld", &e.u, &e.v, &e.w);

    sort(es.begin(), es.end(), [](const Edge& a, const Edge& b) { return a.w < b.w; });

    DSU dsu(n);
    ll total = 0;
    int cnt = 0;
    for (auto& e : es) {
        if (dsu.unite(e.u, e.v)) {
            total += e.w;
            if (++cnt == n - 1) break;
        }
    }

    if (cnt != n - 1) printf("NO\\n");     // 不连通
    else printf("%lld\\n", total);
    return 0;
}
```

**四个关键点**

1. **`cnt != n - 1` 判不连通**。只判 `cnt` 不够，图可能不连通但有边。
2. **`total` 用 `long long`**。`n = 2e5`、`w = 1e9` 时总和 2e14。
3. **`break` 提前退出**。选够 `n-1` 条边就停，不必扫完所有边。
4. **重边不需要去重**。Kruskal 天然处理，排序后第一条被选中，后面的因成环被跳过。

**为什么不是 Prim**

| 算法 | 复杂度 | 适用 |
| --- | --- | --- |
| Kruskal | `O(m log m)` | 稀疏图，代码短 |
| Prim + 堆 | `O(m log n)` | 稠密图，略快 |
| Prim 朴素 | `O(n²)` | 完全图（`m = n²`） |

`m = 2e5` 的稀疏图上，Kruskal 排一次序就够，代码比 Prim + 堆短一半。

**边界清单**

| 情况 | 处理 |
| --- | --- |
| 图不连通 | 输出 `NO` |
| `n = 1, m = 0` | MST 权值 0（空树），`cnt = 0 = n-1` |
| 全负权 | 正常，MST 会尽量多选负边 |
| 自环 | `unite` 返回 false，自动跳过 |
| 重边 | 自动处理 |
| `m = 0` 且 `n > 1` | 不连通 |

**造数据要点**

1. **不连通（两个分量）** —— 卡 `cnt` 判定。
2. **`n = 1, m = 0`** —— 答案 0，卡 `n - 1 = 0` 的边界。
3. **全负权** —— 卡「MST 不含负边」的错误假设。
4. **`m = 2e5` 全同权** —— 答案不唯一，卡「答案必须等于某个具体值」的校验器。
5. **链 + 大量重边** —— 卡去重实现的开销。
6. **`w = 1e9, n = 2e5`** —— 总和 2e14，卡 `int` 溢出。""",
    },
    {
        "id": "prob_026",
        "q": """【分析这道题】
给两个串 s 和 t，求 t 在 s 中所有出现位置的起始下标。|s|, |t| ≤ 1e6。""",
        "a": """**结论**：KMP，`O(|s| + |t|)`。哈希也行但常数大且有冲突风险。

**为什么不用 `string::find`**

标准库的 `find` 实现是暴力匹配（最坏 `O(nm)`），`|s| = |t| = 1e6` 且串形如 `aaa...a` 时会跑 `1e12` 次比较。必须手写 KMP。

**实现**

```cpp
#include <bits/stdc++.h>
using namespace std;

vector<int> buildNext(const string& p) {
    int m = p.size();
    vector<int> nxt(m + 1, 0);
    for (int i = 1, j = 0; i < m; ++i) {
        while (j > 0 && p[i] != p[j]) j = nxt[j];
        if (p[i] == p[j]) ++j;
        nxt[i + 1] = j;
    }
    return nxt;
}

vector<int> kmp(const string& s, const string& p) {
    int n = s.size(), m = p.size();
    auto nxt = buildNext(p);
    vector<int> pos;
    for (int i = 0, j = 0; i < n; ++i) {
        while (j > 0 && s[i] != p[j]) j = nxt[j];
        if (s[i] == p[j]) ++j;
        if (j == m) {
            pos.push_back(i - m + 1);       // 0 基下标
            j = nxt[j];                      // 继续找，允许重叠
        }
    }
    return pos;
}
```

**`j = nxt[j]` 这行的作用**

匹配成功后不能直接 `j = 0`，否则会漏掉重叠出现。`nxt[j]` 是「已匹配部分的最长公共前后缀」，从那里继续能正确处理 `s = "aaaa"`、`p = "aa"` 这种重叠情况（答案 `[0,1,2]`）。

**下标基准**

- 上面的代码用 **0 基**，输出 `i - m + 1`。
- 如果题目要求 1 基，输出 `i - m + 2`。
- 这个差 1 是最常见的 WA 来源，写完先用手推 `s = "abc", p = "bc"` 验证：`i = 2` 时匹配，`2 - 2 + 1 = 1`（0 基正确）。

**边界清单**

| 情况 | 处理 |
| --- | --- |
| `|t| > |s|` | 返回空 |
| `|t| = 0` | 题目一般不允许，若允许返回所有位置或空，按约定 |
| `|t| = 1` | 退化成字符查找，KMP 正常 |
| 无匹配 | 返回空数组 |
| 全相同串 | 答案 `n - m + 1` 个位置 |

**与哈希对比**

| 做法 | 复杂度 | 风险 |
| --- | --- | --- |
| KMP | `O(n+m)` | 无 |
| 单哈希 | `O(n+m)` | 可能被卡（1e6 规模下 1e9 模数碰撞概率约 1e-3） |
| 双哈希 | `O(n+m)` | 几乎无，但常数翻倍 |
| `string::find` | `O(nm)` | 必超时 |

KMP 无冲突、常数小，是唯一稳妥选择。

**造数据要点**

1. **`s = "a" × 1e6, t = "a" × 5e5`** —— 答案 5e5+1 个位置，卡暴力与溢出。
2. **无匹配** —— 返回空，卡输出格式（空行 vs 0）。
3. **`|t| = 1`** —— 卡 `buildNext` 的边界。
4. **`|t| > |s|`** —— 卡不判长度直接跑。
5. **`s` 长 `t` 短且全相同** —— 卡 `j = 0` 的实现（会漏答案）。
6. **`s = "aaaa...ab", t = "aaab"`** —— 经典最坏情况，卡暴力匹配。""",
    },
]
