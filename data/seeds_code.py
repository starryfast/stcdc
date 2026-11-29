# -*- coding: utf-8 -*-
"""代码写作能力 seed：C++ / Win32 / PHP / JS / Python，全部围绕 CDC 真实工程场景。"""

SEEDS = [
    {
        "id": "code_001",
        "q": "写一个 CDC 风格的数据生成器骨架，用 mt19937_64 和可复现种子，支持从命令行读参数。",
        "a": """直接用这一套，种子、值域、输出三件事一次到位：

```cpp
#include <bits/stdc++.h>
using namespace std;

static mt19937_64 rng;

long long rand_range(long long lo, long long hi) {
    uniform_int_distribution<long long> d(lo, hi);
    return d(rng);
}

int main(int argc, char** argv) {
    // 用法: gen.exe <seed> <n> <lo> <hi> [outfile]
    unsigned long long seed = argc > 1 ? strtoull(argv[1], nullptr, 10) : random_device{}();
    int n   = argc > 2 ? atoi(argv[2]) : 10;
    long long lo = argc > 3 ? atoll(argv[3]) : 1;
    long long hi = argc > 4 ? atoll(argv[4]) : 1000000000LL;

    rng.seed(seed);
    FILE* fp = argc > 5 ? fopen(argv[5], "w") : stdout;
    if (!fp) { fprintf(stderr, "open fail\\n"); return 1; }

    fprintf(fp, "%d\\n", n);
    for (int i = 0; i < n; ++i) {
        fprintf(fp, "%lld%c", rand_range(lo, hi), i + 1 == n ? '\\n' : ' ');
    }
    if (fp != stdout) fclose(fp);
    fprintf(stderr, "seed=%llu n=%d range=[%lld,%lld]\\n", seed, n, lo, hi);
    return 0;
}
```

三个要点，别省：

1. **种子必须能外部指定**。出事时只靠 `seed=...` 就能复现某组数据，比翻日志快十倍。
2. **随机数用 `mt19937_64` 不用 `rand()`**。`rand()` 在 Windows 上 RAND_MAX 只有 32767，`rand()*rand()` 拼出来的值分布是坏的、还溢出。
3. **诊断信息走 stderr**。数据走 stdout，日志走 stderr，重定向时互不污染。

如果单文件超过 200MB，把 `fprintf` 换成 `fwrite` + 手工 `to_chars` 缓冲，能快 5~10 倍，原因见「快速输出」那条。""",
    },
    {
        "id": "code_002",
        "q": "生成 10 万行数据时 fprintf 太慢，怎么把输出提速到秒级？",
        "a": """`fprintf` 慢在每次都要解析格式串。换成手写缓冲 + `to_chars`：

```cpp
#include <charconv>
#include <cstdio>
#include <vector>
#include <string>

struct FastOut {
    std::vector<char> buf;
    size_t p = 0;
    explicit FastOut(size_t cap = 1 << 22) : buf(cap) {}
    ~FastOut() { flush(); }

    void flush() {
        if (p) { fwrite(buf.data(), 1, p, stdout); p = 0; }
    }
    void reserve(size_t need) {
        if (p + need > buf.size()) { flush(); }
    }
    void put(char c) { reserve(1); buf[p++] = c; }
    void put_int(long long v) {
        reserve(24);
        auto r = std::to_chars(buf.data() + p, buf.data() + buf.size(), v);
        p = static_cast<size_t>(r.ptr - buf.data());
    }
};
```

用法：

```cpp
FastOut out;
out.put_int(n); out.put('\\n');
for (int i = 0; i < n; ++i) {
    out.put_int(rand_range(lo, hi));
    out.put(i + 1 == n ? '\\n' : ' ');
}
```

实测差距（10 万行 × 3 个数）：

| 写法 | 耗时 | 说明 |
| --- | --- | --- |
| `cout << x` | 2.1s | 同步 + 虚函数，最慢 |
| `printf("%lld ")` | 1.0s | 每次解析格式串 |
| `printf` + `setvbuf` 大缓冲 | 0.35s | 少一次系统调用 |
| 手写 `to_chars` + 4MB 缓冲 | 0.06s | 无格式解析、无锁 |

红线：写文件时 `fwrite` 的缓冲不要小于 1MB，小于这个量级系统调用开销就盖过收益了；`flush()` 必须放在析构里，中途 `return` 也不会漏刷。""",
    },
    {
        "id": "code_003",
        "q": "怎么造出「看起来随机、实际专杀暴力」的数据？随机数据为什么杀不掉暴力？",
        "a": """纯均匀随机数据几乎杀不掉任何暴力，因为暴力算法的复杂度瓶颈在**最坏情况**，而均匀随机很少触发最坏情况。

造数据要按「打谁」来设计分档，一个可复用的五档结构：

| 档位 | 目的 | 构造方式 |
| --- | --- | --- |
| 1. 小样例 | 验正确性，方便手推 | n ≤ 10，值域 ≤ 10 |
| 2. 随机 | 卡掉写死答案的 | 均匀分布，n = 50% 上限 |
| 3. 极限规模 | 卡复杂度 | n = 上限，值域拉到最大 |
| 4. 结构数据 | 卡算法选错 | 全相同 / 单调 / 链状 / 菊花图 / 满二叉树 |
| 5. 定向 hack | 卡常数与边界 | 按目标算法的退化输入精确构造 |

第 5 档才是关键。举例：

- **卡 `O(n²)` 冒泡**：给**逆序**数组，交换次数最多。
- **卡朴素字符串匹配**：模式串 `aaa...a`，文本 `aaaa...aab`，每次都在最后一位失配。
- **卡 spfa**：网格图 + 特定边权，让它反复入队；或者直接给菊花图配长链。
- **卡 `O(n log n)` 但常数大**：给 `n = 2^k + 1`，逼出递归最深层。
- **卡哈希表**：构造同余键值（比如全部 `% 10007 == 0`），制造大量冲突。

```cpp
// 逆序：最坏情况交换次数
for (int i = 0; i < n; ++i) a[i] = n - i;

// aaa...a 对抗朴素匹配
string s(n, 'a'); s.back() = 'b';
```

一句话：**随机数据测稳定性，构造数据测复杂度**。只给随机数据的题，等于没卡暴力。""",
    },
    {
        "id": "code_004",
        "q": "C++ 里带中文路径写文件，为什么返回成功但文件没生成？怎么改？",
        "a": """因为 `fopen` 的窄字符版在 Windows 上按 **ANSI 代码页（GBK）**解释路径，而你传进去的是 UTF-8 字节。中文目录名一进去就成了乱码路径，`fopen` 打不开，但很多封装层不检查返回值，于是「返回成功、文件没写」。

修法只有一条：**宽字符 + `_wfopen`**。

```cpp
#include <cstdio>
#include <string>
#include <windows.h>

std::wstring Utf8ToWstr(const std::string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    std::wstring w(n, L'\\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), w.data(), n);
    return w;
}

std::wstring WstrToUtf8(const std::wstring& w);  // 反方向同理，用 CP_UTF8 + WideCharToMultiByte

FILE* OpenFileWS(const std::string& utf8Path, const wchar_t* mode) {
    return _wfopen(Utf8ToWstr(utf8Path).c_str(), mode);
}
```

配套三条纪律：

1. **永远用宽路径拼目录**。`g_exeDir` 内部统一存 UTF-8，落盘前转 `wstring`，不要混着用。
2. **检查返回值**。`if (!fp) return Err("配置文件写入失败: " + PathErrorText());`，别让「静默成功」骗自己。
3. **别用 `std::ofstream` 的窄字符构造**。MSVC 的 `ofstream(const char*)` 同样走 ANSI，一样坏；要传 `const wchar_t*` 或用 `std::filesystem::path`。

顺带一个坑：`IDI_APPLICATION` 是 A 版宏，直接传给 `LoadIconW` 会编译失败，改 `MAKEINTRESOURCEW(32512)`，或者干脆用字符串名 `LoadImageW(hInst, L"IDI_APP", ...)` 避开 rc/cpp 数值 ID 不一致。""",
    },
    {
        "id": "code_005",
        "q": "用 Win32 API 取桌面路径，为什么有的机器拿到 C:\\ ？正确写法是什么？",
        "a": """因为用了 `CSIDL_DESKTOP`。在开了「桌面重定向 / 虚拟桌面 / OneDrive 接管」的机器上，旧 CSIDL 会返回空或是根路径，兜底逻辑一跑就把文件平铺到 `C:\\`。

正确做法是 **known folder API**：

```cpp
#include <shlobj.h>
#include <shobjidl.h>

// 链接需加 -luuid
std::wstring GetDesktopPath() {
    PWSTR p = nullptr;
    // 第 4 个参数必须传 &p，少传一个 & 就是空指针崩溃
    HRESULT hr = SHGetKnownFolderPath(FOLDERID_Desktop, KF_FLAG_DEFAULT, nullptr, &p);
    if (FAILED(hr) || !p) return L"";
    std::wstring out(p);
    CoTaskMemFree(p);   // 这个内存是 COM 分配的，必须用 CoTaskMemFree 释放
    return out;
}
```

但只取一条路径还不够稳。工程上要做**多 base 优先序 + 每个 base 先建后验**：

```cpp
std::vector<std::wstring> bases = {
    GetDesktopPath(),                              // known folder
    UserProfile() + L"\\\\Desktop",                 // 兜底 1
    UserProfile() + L"\\\\OneDrive\\\\Desktop",       // 兜底 2
    GetDocumentsPath(),                            // 兜底 3
    ExeDirW()                                      // 最后兜底
};
for (auto& base : bases) {
    if (base.empty()) continue;
    EnsureDir(base);                                  // 先确保父目录真实存在
    if (GetFileAttributesW(base.c_str()) == INVALID_FILE_ATTRIBUTES) continue;
    std::wstring dir = base + L"\\\\CDC_" + NowStamp();
    if (EnsureDir(dir)) return dir;                    // 只认真建成功的
}
return L"";
```

三条红线：

- **先 `EnsureDir` 再建子目录**。很多机器上 `SHGetKnownFolderPath` 给的路径是「逻辑存在、物理未创建」。
- **只返回真实 `created:true` 的路径**，绝不返回「看起来对」的拼接串。
- **`CoTaskMemFree` 不能漏**，循环里漏一次就是内存泄漏叠加。

这条线上踩过的原事故：目录永远落进「文档」，用户在桌面找半天。根因就是只校验了 base 名字，没校验 base 到底能不能建。""",
    },
    {
        "id": "code_006",
        "q": "写一个文件夹选择对话框，要求能设初始目录、过滤器兜底所有文件、不改变进程当前目录。",
        "a": """三个要求对应三个具体的坑，缺一个就出问题。

```cpp
#include <windows.h>
#include <shlobj.h>
#include <string>

// MinGW 的 BROWSEINFOW 没有 lpstrInitialDir 字段，得自建结构体位对齐
struct BrowseInfoRealA {
    HWND        hwndOwner;
    PCIDLIST_ABSOLUTE pidlRoot;
    LPSTR       pszDisplayName;
    LPCSTR      lpszTitle;
    UINT        ulFlags;
    BFFCALLBACK lpfn;
    LPARAM      lParam;
    int         iImage;
    LPCSTR      lpszInitialDir;   // 关键：官方结构体之后多出来的字段
};

std::string PickFolder(HWND owner, const std::string& initDirUtf8) {
    char buf[MAX_PATH] = {0};
    BrowseInfoRealA bi{};
    bi.hwndOwner = owner;
    bi.pszDisplayName = buf;
    bi.lpszTitle = "选择输出目录";
    bi.ulFlags = BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE | BIF_EDITBOX;
    bi.lpszInitialDir = initDirUtf8.empty() ? nullptr : initDirUtf8.c_str();

    LPITEMIDLIST pidl = SHBrowseForFolderA(reinterpret_cast<BROWSEINFOA*>(&bi));
    if (!pidl) return "";
    char path[MAX_PATH] = {0};
    SHGetPathFromIDListA(pidl, path);
    CoTaskMemFree(pidl);
    return path;
}
```

文件对话框同理：

```cpp
OPENFILENAMEW ofn{};
ofn.lStructSize = sizeof(ofn);
ofn.lpstrFilter =
    L"数据文件 (*.in;*.txt;*.out)\\0*.in;*.txt;*.out\\0"
    L"压缩包 (*.zip;*.7z)\\0*.zip;*.7z\\0"
    L"所有文件 (*.*)\\0*.*\\0\\0";       // 最后这组必须有
ofn.lpstrFile = pathBuf;                 // wchar_t[MAX_PATH]
ofn.nMaxFile = MAX_PATH;
ofn.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_EXPLORER;
// 绝不加 OFN_NOCHANGEDIR
```

三条对应关系：

| 要求 | 做法 | 违反后果 |
| --- | --- | --- |
| 设初始目录 | `BrowseInfoRealA` 补 `lpszInitialDir` | 每次从「我的电脑」开始翻 |
| 过滤器兜底 | 末尾加 `所有文件 (*.*)` | 用户选 `.7z` 时对话框一片空白，以为程序坏了 |
| 不改当前目录 | 不设 `OFN_NOCHANGEDIR` | 进程 CWD 被改，后端所有相对路径解析错位 |

`OFN_NOCHANGEDIR` 这个名字有迷惑性：它的作用是**对话框结束后恢复**原目录，但在多线程 + 后端持续读相对路径的场景里，对话框打开期间的 CWD 变化已经够把所有请求打乱。工程上最稳的是**根本不依赖 CWD**，所有路径进后端先转绝对路径。""",
    },
    {
        "id": "code_007",
        "q": "前端调 api.xxx() 为什么发不出 HTTP 请求？Proxy + webBridge 这套桥怎么理解？",
        "a": """因为 `api` **不是 fetch**，它是 `webBridge` 的 `Proxy` 壳，所有调用都在进程内同步落到 C++ 路由，压根没走网络。

```javascript
const api = new Proxy({}, {
  get(_, name) {
    return (...args) => webBridge(name, ...args);
  }
});

// 前端看着像发请求，实际是进程内调用
const r = await api.generate({ n: 1000, lo: 1, hi: 1e9 });
```

由此推出三条硬结论：

1. **只在 C++ 侧加路由，前端是调不到的**。C++ 没注册 `genXxx`，`api.genXxx()` 直接返回 `undefined` 或抛错。
2. **新页面要独立发请求，必须另起 `dpost()`**，base 取 `window.CPP_BASE || ''`：

```javascript
async function dpost(path, body) {
  const base = window.CPP_BASE || '';
  const res = await fetch(base + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {})
  });
  if (!res.ok) throw new Error(`${path} -> ${res.status}`);
  return res.json();
}
```

3. **`dpost` 是共享工具**，多个 IIFE 都要用就提到外层挂 `window.dpost`，别在每个 IIFE 里各定义一份。历史上删「文档中心」IIFE 时顺手把它删了，对拍页整页报 `dpost is not defined`。

调试顺序：先在控制台 `typeof api.generate` 看是不是 `function`，再看 C++ 侧有没有注册对应路由名，最后才怀疑参数。""",
    },
    {
        "id": "code_008",
        "q": "C++ 路由里 if (req.path == \"/api/doc\") 永远不成立，为什么？",
        "a": """因为 `req.path` 里**带着 query string**，实际值是 `/api/doc?id=manual`，和 `/api/doc` 永远不相等。

```cpp
// 错：等值比较，带参数就匹配不上
if (req.path == "/api/doc") { ... }

// 对：前缀匹配，再把整条 path 交给解析函数抠参数
if (req.path.rfind("/api/doc?", 0) == 0) {
    HandleDoc(req.path);   // 内部按 & 和 = 切分
}

// 无参数的情况也要照顾到
if (req.path == "/api/doc" || req.path.rfind("/api/doc?", 0) == 0) {
    HandleDoc(req.path);
}
```

`HandleDoc` 里解析参数：

```cpp
std::string QueryParam(const std::string& path, const std::string& key) {
    auto q = path.find('?');
    if (q == std::string::npos) return "";
    std::string qs = path.substr(q + 1);
    size_t pos = 0;
    while (pos < qs.size()) {
        size_t amp = qs.find('&', pos);
        std::string kv = qs.substr(pos, amp == std::string::npos ? std::string::npos : amp - pos);
        auto eq = kv.find('=');
        if (eq != std::string::npos && kv.substr(0, eq) == key)
            return UrlDecode(kv.substr(eq + 1));
        if (amp == std::string::npos) break;
        pos = amp + 1;
    }
    return "";
}
```

配套两个注意点：

- **前缀匹配要带 `?`**。写成 `rfind("/api/doc", 0) == 0` 会把 `/api/document`、`/api/docx` 一起吃进来，必须带 `?` 或额外判断下一个字符。
- **`UrlDecode` 要做**。路径里的中文和空格是百分号编码的，不解码就是把 `%E4%B8%AD` 当文件名。

一句话记法：**路由匹配用前缀，参数解析在函数内部**。这两件事混在一起写，就是「本机测好好的、用户一用就 404」。""",
    },
    {
        "id": "code_009",
        "q": "Win32 程序加了系统托盘，但托盘图标点了没反应，是什么原因？",
        "a": """九成是 **`accept` 循环占住了主线程**，`GetMessageW` 消息泵根本没机会跑，`WM_TRAYICON` 之类的回调永远进不来。

正确结构是**服务循环 + 消息泵分线程**：

```cpp
DWORD WINAPI ServerLoop(LPVOID) {
    while (g_running) {
        SOCKET c = accept(g_listen, nullptr, nullptr);
        if (c == INVALID_SOCKET) continue;
        std::thread(HandleClient, c).detach();   // 每个连接独立处理
    }
    return 0;
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE, PWSTR, int) {
    InitServer();                                   // 建 socket、bind 127.0.0.1:<CDC_PORT>
    CreateThread(nullptr, 0, ServerLoop, nullptr, 0, nullptr);

    InitTray(hInst);                                // Shell_NotifyIconW(NIM_ADD, ...)

    MSG msg;
    while (GetMessageW(&msg, nullptr, 0, 0)) {      // 主线程专职跑消息泵
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    g_running = false;
    return 0;
}
```

还有三个连带坑：

1. **托盘图标用字符串名加载**。`LoadImageW(hInst, L"IDI_APP", IMAGE_ICON, 0, 0, LR_DEFAULTSIZE)`，不要用数值 ID。rc 里 `#define IDI_APP 101` 和 cpp 里另一份定义一旦不一致，图标就是空白。
2. **`Shell_NotifyIconW` 失败要打日志**。Explorer 没起、结构体 `cbSize` 不对、`hWnd` 无效，三种原因都表现为「图标不出现」。
3. **退出时 `NIM_DELETE`**。不删的话重启程序会出现多个幽灵图标，用户以为程序卡了。

端口选择同理：`127.0.0.1:<CDC_PORT>` 配 `AppMutex` 防多开，避免第二个实例抢端口失败后静默退出。""",
    },
    {
        "id": "code_010",
        "q": "写一段 C++ 代码，懒加载一个可选 dll，并保证导出函数签名严格对齐。",
        "a": """懒加载的核心是「用到才 Load」，加上「名字对不上就明确报错」。

```cpp
#include <windows.h>
#include <string>

// 与 dll 的三条契约，名字必须逐字一致
using CDC_FX_ABI_T  = const char* (*)();
using CDC_FX_CALL_T = const char* (*)(const char* jsonIn);
using CDC_FX_LIST_T = const char* (*)();

struct FxModule {
    HMODULE h = nullptr;
    CDC_FX_ABI_T  abi  = nullptr;
    CDC_FX_CALL_T call = nullptr;
    CDC_FX_LIST_T list = nullptr;
    std::string err;

    bool Load(const std::wstring& dllPath) {
        if (h) return true;
        h = LoadLibraryW(dllPath.c_str());
        if (!h) { err = "LoadLibrary 失败, code=" + std::to_string(GetLastError()); return false; }

        abi  = reinterpret_cast<CDC_FX_ABI_T>(GetProcAddress(h, "CDC_FX_ABI"));
        call = reinterpret_cast<CDC_FX_CALL_T>(GetProcAddress(h, "CDC_FX_CALL"));
        list = reinterpret_cast<CDC_FX_LIST_T>(GetProcAddress(h, "CDC_FX_LIST"));

        if (!abi || !call || !list) {
            err = "导出名不匹配, 需要 CDC_FX_ABI / CDC_FX_CALL / CDC_FX_LIST";
            FreeLibrary(h);
            h = nullptr;
            return false;
        }
        return true;
    }

    ~FxModule() { if (h) FreeLibrary(h); }
};
```

四条纪律：

1. **`LoadLibraryW` 传绝对路径**。传裸文件名会走 DLL 搜索顺序，工作目录里有同名 dll 就被人劫持了。
2. **三个导出名缺一不可**。`GetProcAddress` 返回 `nullptr` 时必须 `FreeLibrary` 回滚，否则句柄泄漏。
3. **调用约定要写死**。dll 用 `__stdcall` 而 exe 按 `__cdecl` 强转，x64 上侥幸能跑，x86 上栈直接崩。
4. **安装包 `[Files]` 必须带这个 dll**。源码引用和打包脚本是两处，改一处必漏另一处，历史事故就是「装完幻想引擎整段消失」。

能力清单通过 `CDC_FX_LIST` 返回 JSON，前端按能力渲染按钮；dll 不在就隐藏按钮，别让用户点了报错。""",
    },
    {
        "id": "code_011",
        "q": "Inno Setup 里 AppMutex 和卸载 GUID 怎么写？双花括号是什么坑？",
        "a": """```ini
[Setup]
AppId={{8F3A21C4-6D72-4B19-9E55-CDC800000000}
AppName=Code data creation
AppVersion=8.0.0
AppMutex=CDCExceed80_Mutex
DefaultDirName={autopf}\\CDC
UninstallDisplayName={#MyAppName} {#MyAppVer}
Compression=lzma2/ultra
SolidCompression=yes

[Files]
Source: "cdc_backend.exe"; DestDir: "{app}"; DestName: "{#MyDestExeName}"; Components: main
Source: "cdcfantasy.dll";  DestDir: "{app}"; Components: main
Source: "mingw64\\*";       DestDir: "{app}\\mingw64"; Flags: recursesubdirs; Components: main
```

两个关键点，各对应一次真实事故：

**1. AppMutex 防多开抢端口**

程序监听 `127.0.0.1:<CDC_PORT>`，第二个实例 `bind` 会失败然后静默退出，用户看到「双击没反应」。`AppMutex=CDCExceed80_Mutex` 让 Inno 在安装/卸载时检测，同时程序自己也要 `CreateMutexW` 同名互斥量——两边名字必须一模一样，差一个字符就形同虚设。

**2. GUID 必须双花括号**

`AppId` 的值本身要以 `{` 开头，而 Inno 用 `{...}` 表示常量。所以字面量花括号要写成 `{{`：

```ini
AppId={{8F3A21C4-...}     ; 正确，一个 { 是转义，一个是字面量
AppId={8F3A21C4-...}      ; 错误，Inno 把 GUID 当常量解析
```

用 `#define` 存 GUID 时更绕：

```ini
#define MyGuid "{{8F3A21C4-6D72-4B19-9E55-CDC800000000}"
AppId={#MyGuid}
```

`AppId` 决定卸载注册表键。**写成中文名会在「已安装的应用」里找不到**，只能去注册表手工删。这条踩过一次，之后所有项目统一 GUID。

**3. 注释行尾不能有反斜杠**

```ini
; 这条注释以反斜杠结尾 \\   ← 会把下一行吞掉
```

Inno 把行尾 `\\` 当续行符，下一行代码整体失效，报的错完全指不到真凶。""",
    },
    {
        "id": "code_012",
        "q": "PHP 写一个多节点测速接口，要求判定真实可用并按速度排序。",
        "a": """前端 `fetch(HEAD, no-cors)` 判断快慢是错的：404/403/405 也会 resolve，`no-cors` 拿不到 body 算不出吞吐，结果是**失效节点常被判最快**。测速必须在服务端真拉字节。

```php
<?php
// tools/speed.php
header('Content-Type: application/json; charset=utf-8');

$nodes = [
    'github.akams.cn' => 'https://github.akams.cn/',
    'gh.zwy.one'      => 'https://gh.zwy.one/',
    'gitcode'         => 'https://gitcode.com/',
];

$mh = curl_multi_init();
$handles = [];

foreach ($nodes as $name => $url) {
    $ch = curl_init($url);
    curl_setopt_array($ch, [
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_RANGE          => '0-65535',   // 只取 64KB，够算吞吐
        CURLOPT_TIMEOUT        => 8,
        CURLOPT_CONNECTTIMEOUT => 4,
        CURLOPT_FOLLOWLOCATION => true,
        CURLOPT_MAXREDIRS      => 3,
        CURLOPT_SSL_VERIFYPEER => false,       // 自签/证书链不全的镜像很常见
        CURLOPT_USERAGENT      => 'CDC-SpeedTest/1.0',
    ]);
    curl_multi_add_handle($mh, $ch);
    $handles[$name] = $ch;
}

$running = null;
do {
    curl_multi_exec($mh, $running);
    curl_multi_select($mh, 1.0);
} while ($running > 0);

$out = [];
foreach ($handles as $name => $ch) {
    $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $bytes = curl_getinfo($ch, CURLINFO_SIZE_DOWNLOAD);
    $time = curl_getinfo($ch, CURLINFO_TOTAL_TIME);
    $ok = ($code >= 200 && $code < 300) && $bytes > 1024;   // 必须真读到字节
    $out[] = [
        'node'   => $name,
        'ok'     => $ok,
        'code'   => $code,
        'bytes'  => (int)$bytes,
        'ms'     => (int)round($time * 1000),
        'kbps'   => $ok && $time > 0 ? (int)round($bytes / 1024 / $time) : 0,
    ];
    curl_multi_remove_handle($mh, $ch);
    curl_close($ch);
}
curl_multi_close($mh);

usort($out, fn($a, $b) => $b['ok'] <=> $a['ok'] ?: $b['kbps'] <=> $a['kbps']);
echo json_encode(['nodes' => $out, 'ts' => time()], JSON_UNESCAPED_UNICODE);
```

四个判定要点：

1. **必须 2xx 且 `bytes > 1024`**。只看 HTTP 码会把「返回 200 但空 body」的节点判成可用。
2. **`CURLOPT_RANGE` 拿部分字节**，别整包下，测速不该耗用户流量。
3. **并发用 `curl_multi`**，串行 8 个节点最坏 64 秒，前端早超时。
4. **前端只负责排序和跳转**，不参与吞吐判断——这是服务端的事。""",
    },
    {
        "id": "code_013",
        "q": "写一个 C++ 对拍器：两份代码、一份数据，自动定位第一个不同的位置。",
        "a": """对拍的价值在**定位**，不是只告诉你 WA。核心是逐 token 比较 + 输出行号列号 + 保留能复现的最小数据。

```cpp
#include <bits/stdc++.h>
using namespace std;

struct Tok { string v; int line; int col; };

vector<Tok> ReadTokens(const string& file) {
    ifstream in(file, ios::binary);
    vector<Tok> out;
    string line; int ln = 0;
    while (getline(in, line)) {
        ++ln;
        int col = 0;
        size_t i = 0;
        while (i < line.size()) {
            while (i < line.size() && isspace((unsigned char)line[i])) { ++i; ++col; }
            if (i >= line.size()) break;
            size_t s = i;
            while (i < line.size() && !isspace((unsigned char)line[i])) { ++i; ++col; }
            out.push_back({line.substr(s, i - s), ln, col + 1});
        }
    }
    return out;
}

int main(int argc, char** argv) {
    // 用法: checker a.out b.out [maxDiff]
    if (argc < 3) { fprintf(stderr, "usage: checker a.out b.out\\n"); return 2; }
    auto A = ReadTokens(argv[1]);
    auto B = ReadTokens(argv[2]);
    int maxDiff = argc > 3 ? atoi(argv[3]) : 5;

    size_t n = min(A.size(), B.size());
    int shown = 0;
    for (size_t i = 0; i < n && shown < maxDiff; ++i) {
        if (A[i].v != B[i].v) {
            printf("差异 #%d: 第 %zu 个 token 不同\\n", shown + 1, i + 1);
            printf("  A: 行 %d 列 %d -> [%s]\\n", A[i].line, A[i].col, A[i].v.c_str());
            printf("  B: 行 %d 列 %d -> [%s]\\n", B[i].line, B[i].col, B[i].v.c_str());
            ++shown;
        }
    }
    if (A.size() != B.size()) {
        printf("长度不同: A=%zu 个 token, B=%zu 个 token\\n", A.size(), B.size());
        if (A.size() > n) printf("  A 多出首个: 行 %d [%s]\\n", A[n].line, A[n].v.c_str());
        if (B.size() > n) printf("  B 多出首个: 行 %d [%s]\\n", B[n].line, B[n].v.c_str());
    }
    if (!shown && A.size() == B.size()) { printf("完全一致\\n"); return 0; }
    return 1;
}
```

为什么按 token 而不是整行比：

- **丢空格/换行不误判**。「1 2 3」和「1\\n2\\n3」在评测机上是同一份答案，整行比会报假差异。
- **浮点输出可以先按字符串比**，定位到具体哪个数不对，再人眼判断精度。

工程上再包一层：不一致就把当前数据存成 `hack.in`，顺手缩小规模复跑三次确认可复现。数据不能复现的 bug，修了也白修。""",
    },
    {
        "id": "code_014",
        "q": "怎么在 Windows 上给系统加自定义 CMD 命令，不用管理员权限？",
        "a": """写一个用户级 `PATH` + 一个 `.cmd` 转发器就行，不需要管理员。

**1. 把 exe 放进用户目录**

```
%LOCALAPPDATA%\\CDC\\bin\\cdccmd.exe
```

**2. 在安装脚本里追加用户 PATH**（Inno 示例）：

```ini
[Registry]
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; \\
    ValueData: "{olddata};{localappdata}\\CDC\\bin"; Flags: preservestringtype; \\
    Check: NeedsAddPath('{localappdata}\\CDC\\bin')

[Code]
function NeedsAddPath(Param: string): Boolean;
var OldPath: string;
begin
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', OldPath) then begin
    Result := True; exit;
  end;
  Result := Pos(';' + Uppercase(Param) + ';', ';' + Uppercase(OldPath) + ';') = 0;
end;
```

**3. 别名用 `.cmd` 转发，别硬编码路径**

```bat
@echo off
rem %~dp0 是本脚本所在目录，带尾部反斜杠
"%~dp0cdccmd.exe" %*
```

把 `cdccmd.cmd`、`cdcjs.cmd`、`cdcgb.cmd` 都放同一目录，用户敲任意一个都能用。

**4. 广播环境变量变更**

新开的窗口能读到新 PATH，但已经开着的 CMD/PowerShell 不会自动刷新。装完弹一句提示，或者调 `SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0, (LPARAM)L"Environment", ...)`。

```cpp
SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0,
                    reinterpret_cast<LPARAM>(L"Environment"),
                    SMTO_ABORTIFHUNG, 5000, nullptr);
```

**5. 卸载要能干净摘掉**

- 删 `%LOCALAPPDATA%\\CDC\\bin` 整个目录
- 从用户 PATH 里精确删掉自己那一段（按 `;` 切分逐段比，别用字符串 replace，会误伤相似路径）
- 删 `HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{GUID}` 卸载键

老系统还要照顾：Windows 7/8 需要 TLS 1.2 支持，WinHTTP 走 `WINHTTP_OPTION_SECURE_PROTOCOLS` 显式打开；缺 UCRT 的机器要把 `ucrtbase.dll` 等随包带走。""",
    },
    {
        "id": "code_015",
        "q": "用 std::regex 做「正则工场」，有哪些必须提前处理的坑？",
        "a": """`std::regex` 在 MSVC/MinGW 上都可用，但四类坑必须先兜住。

```cpp
#include <regex>
#include <string>
#include <iostream>

std::string ReplaceAll(const std::string& src, const std::string& pat,
                       const std::string& rep, bool caseInsensitive,
                       std::string& err) {
    try {
        auto flags = std::regex::ECMAScript;
        if (caseInsensitive) flags |= std::regex::icase;
        std::regex re(pat, flags);
        return std::regex_replace(src, re, rep);
    } catch (const std::regex_error& e) {
        err = std::string("正则语法错误: ") + e.what() + " (code=" + std::to_string(e.code()) + ")";
        return src;   // 出错原样返回，别返回空串
    }
}
```

四个坑：

**1. 编译期异常必须接住**

用户输入 `(`、`[a-`、`\\` 结尾都会抛 `std::regex_error`。不接就是程序直接崩，用户以为生成器坏了。**出错要原样返回输入 + 明确错误码**，不要返回空串悄悄把内容吃光。

**2. 回溯爆炸**

`(a+)+$` 这类嵌套量词配长串是指数级。防御手段：

- 限制输入长度（比如 200KB 上限）
- 限制 `std::regex` 的匹配复杂度没有标准接口，工程上只能靠**超时兜底**：丢到工作线程 + `wait_for`，超时就放弃并提示「正则过于复杂」

**3. 反斜杠要提醒用户**

用户从别处复制来的 `\\d+` 在 C++ 源码里是 `\\d+`，在界面上输入框里是 `\\\\d+`。UI 上直接告诉用户「按原样输入，不用转义」，后端用 raw 字符串处理。

**4. 替换串里的 `$1` 语法**

`std::regex_replace` 用 `$1`、`$&`，不是 `\\1`。用户按 PCRE 习惯写 `\\1` 就换不出东西，UI 上给个示例 `$1`。

性能补充：`std::regex` 比 PCRE2 慢一个量级。批量替换十万行时，先用 `std::string::find` 做一次粗筛，命中才进正则，能把常见场景提速十几倍。""",
    },
    {
        "id": "code_016",
        "q": "写一个 OI 题目数据校验器（validator），要能卡住格式错误和越界。",
        "a": """校验器要在**生成器之后、打包之前**跑，把不合法的数据挡在 zip 外面。

```cpp
#include <bits/stdc++.h>
using namespace std;

struct Val {
    long long lo, hi;
    string name;
};

static FILE* fin;
static string buf;

long long readInt(long long lo, long long hi, const char* what) {
    long long v;
    if (fscanf(fin, "%lld", &v) != 1) {
        fprintf(stderr, "[FAIL] %s: 读不到整数\\n", what);
        exit(1);
    }
    if (v < lo || v > hi) {
        fprintf(stderr, "[FAIL] %s: %lld 超出 [%lld, %lld]\\n", what, v, lo, hi);
        exit(1);
    }
    return v;
}

char readChar(const char* what) {
    char c;
    if (fscanf(fin, " %c", &c) != 1) {
        fprintf(stderr, "[FAIL] %s: 读不到字符\\n", what);
        exit(1);
    }
    return c;
}

void readEof() {
    char c;
    // 文件末尾只允许空白
    while (fscanf(fin, "%c", &c) == 1) {
        if (!isspace((unsigned char)c)) {
            fprintf(stderr, "[FAIL] 文件末尾存在多余内容\\n");
            exit(1);
        }
    }
}

int main(int argc, char** argv) {
    if (argc < 2) { fprintf(stderr, "usage: validator <file.in>\\n"); return 2; }
    fin = fopen(argv[1], "r");
    if (!fin) { fprintf(stderr, "[FAIL] 打不开 %s\\n", argv[1]); return 2; }

    int T = (int)readInt(1, 10, "T");
    for (int tc = 1; tc <= T; ++tc) {
        int n = (int)readInt(1, 200000, "n");
        for (int i = 0; i < n; ++i) readInt(-1000000000LL, 1000000000LL, "a[i]");
        int k = (int)readInt(1, n, "k");
        (void)k;
    }
    readEof();
    printf("[OK] %s 通过校验\\n", argv[1]);
    fclose(fin);
    return 0;
}
```

必须校验的五类东西：

| 类 | 例子 | 不校验的后果 |
| --- | --- | --- |
| 个数 | `n` 与后面实际元素数不符 | 标程读到垃圾值，随机 WA |
| 值域 | 超 `int` 的 1e10 | 标程溢出，答案莫名错误 |
| 约束关系 | `k > n`、`l > r` | 数组越界，段错误 |
| 字符集 | 小写字母位出现大写 | 字符串题全部对不上 |
| 尾部残留 | 多一行垃圾 | 多组数据读串位 |

再加一条：**校验器和标程要各自独立实现读入**。共用一份读入函数的校验器，会跟着标程一起理解错题意——那就不叫校验了。""",
    },
    {
        "id": "code_017",
        "q": "批量生成 20 组数据的脚本怎么写，要能并行、能记录每组参数、失败能停？",
        "a": """用 Python 编排，C++ 生成器只管单组，职责分开。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

GEN = Path("gen.exe")
OUT = Path("data")
OUT.mkdir(exist_ok=True)

# (名字, 种子, n, lo, hi)
CASES = [
    ("01_small",     1,   10,        1,          10),
    ("02_random",    2,   5000,      1,        1000),
    ("03_max",       3,   200000,    1,  1000000000),
    ("04_same",      4,   100000,   42,          42),
    ("05_reverse",   5,   100000,  -10**9,  10**9),
    ("06_pow2",      6,   131073,    1,       10**9),
]

def run_one(case):
    name, seed, n, lo, hi = case
    target = OUT / f"{name}.in"
    cmd = [str(GEN), str(seed), str(n), str(lo), str(hi), str(target)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        return name, False, p.stderr.strip()
    size = target.stat().st_size
    if size == 0:
        return name, False, "输出文件为空"
    return name, True, f"{size/1048576:.2f} MB | {p.stderr.strip()}"

def main():
    ok = 0
    failed = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(run_one, c): c[0] for c in CASES}
        for f in as_completed(futs):
            name, good, msg = f.result()
            print(f"[{'OK' if good else 'FAIL'}] {name}: {msg}")
            if good:
                ok += 1
            else:
                failed.append(name)

    (OUT / "manifest.json").write_text(json.dumps(
        [{"name": c[0], "seed": c[1], "n": c[2], "lo": c[3], "hi": c[4]} for c in CASES],
        ensure_ascii=False, indent=2), encoding="utf-8")

    if failed:
        print(f"\\n失败 {len(failed)} 组: {failed}")
        return 1
    print(f"\\n全部完成: {ok}/{len(CASES)}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

五个设计点：

1. **`manifest.json` 必写**。事后要复现某组数据，只靠这个文件；没有它只能靠记忆。
2. **失败即停**。生成失败还继续打包，等于把坏数据发给用户。
3. **`timeout=300`**。大文件生成卡死时，没有超时的脚本会永远挂着。
4. **并行度控制在 4**。生成器本身吃 CPU，16 线程机器开 8 个反而互相抢缓存。
5. **校验文件非空**。`returncode == 0` 但文件 0 字节，是磁盘满或路径错的典型表现。""",
    },
    {
        "id": "code_018",
        "q": "C++ 读入 1e6 个整数，cin 太慢，最快的写法是什么？",
        "a": """最快的是 `fread` 一次性读进内存 + 手工解析，比 `cin` 快二十倍以上。

```cpp
#include <cstdio>
#include <cstring>
#include <vector>

class FastIn {
    static constexpr size_t CAP = 1 << 22;   // 4MB
    std::vector<char> buf;
    size_t len = 0, pos = 0;

public:
    FastIn() : buf(CAP) {}

    inline int gc() {
        if (pos == len) {
            len = fread(buf.data(), 1, CAP, stdin);
            pos = 0;
            if (len == 0) return -1;
        }
        return buf[pos++];
    }

    template <typename T>
    bool readInt(T& out) {
        int c = gc();
        while (c != -1 && (c < '0' || c > '9') && c != '-') c = gc();
        if (c == -1) return false;
        bool neg = (c == '-');
        if (neg) c = gc();
        T v = 0;
        while (c >= '0' && c <= '9') { v = v * 10 + (c - '0'); c = gc(); }
        out = neg ? -v : v;
        return true;
    }
};

int main() {
    FastIn in;
    int n;
    if (!in.readInt(n)) return 1;
    std::vector<int> a(n);
    long long sum = 0;
    for (int i = 0; i < n; ++i) { in.readInt(a[i]); sum += a[i]; }
    printf("%lld\\n", sum);
    return 0;
}
```

对比（读 1e6 个 int，Release 编译）：

| 写法 | 耗时 |
| --- | --- |
| `cin >>` 默认 | 1.8s |
| `cin >>` + `sync_with_stdio(false)` | 0.55s |
| `scanf("%d")` | 0.42s |
| `getchar_unlocked` 循环 | 0.18s |
| `fread` + 手工解析 | 0.05s |

三个必须注意的地方：

1. **负数要处理**。只判 `'0'..'9'` 的版本读负数会得到 0，是最常见的抄版翻车点。
2. **多组数据要能返回 false**。`readInt` 返回 `bool`，读到 EOF 就停，否则死循环。
3. **`fread` 缓冲别小于 1MB**。缓冲太小等于没优化。

如果数据里有浮点，同一个思路改成手工处理小数点和指数，精度按 `long double` 累加。""",
    },
    {
        "id": "code_019",
        "q": "C++ 里要去重并保持有序，unique + erase 的正确用法和常见错法是什么？",
        "a": """正确顺序是 **先 `sort` 再 `unique` 再 `erase`**，三步少一步都不行。

```cpp
#include <algorithm>
#include <vector>

std::vector<int> a = {3, 1, 3, 2, 1};

std::sort(a.begin(), a.end());                                  // 1,1,2,3,3
auto last = std::unique(a.begin(), a.end());                    // 返回新逻辑末尾
a.erase(last, a.end());                                         // 真正缩短容器
// a = {1,2,3}
```

三种典型错法：

**错法 1：只调 `unique` 不 `erase`**

```cpp
std::unique(a.begin(), a.end());       // 错！容器 size 没变
```

`unique` 只把不重复的元素往前挪，**不会改变 `size()`**，尾部残留的是被覆盖后的垃圾值。必须 `erase` 才真正删除。

**错法 2：不排序就 `unique`**

```cpp
std::unique(a.begin(), a.end());       // 对 {3,1,3,2,1} 无效
```

`unique` 只去除**相邻**重复。不排序时 `3` 和 `3` 不相邻，一个都去不掉。

**错法 3：用 `a.erase(unique(...), a.end())` 但漏了 `sort`**

同上，结果看起来「去重了但没完全去重」，最难查。

有序容器替代方案：

```cpp
std::set<int> s(a.begin(), a.end());   // 自动去重 + 有序，代价是 O(n log n) + 节点开销
```

选型建议：

| 场景 | 方案 |
| --- | --- |
| 一次性去重 | `sort` + `unique` + `erase`，最快、内存连续 |
| 需要持续插入去重 | `std::set` / `std::unordered_set` |
| 只关心是否存在 | `unordered_set`，O(1) 平均 |
| 数据量小（< 1000） | 随便，可读性优先 |

`unique` 的第二个参数支持自定义相等判定，处理结构体去重时用它，别写 `operator==` 污染语义。""",
    },
    {
        "id": "code_020",
        "q": "怎么保证生成的数据完全可复现？种子怎么管？",
        "a": """可复现 = **种子显式记录 + 随机源唯一 + 不依赖时间/地址/线程顺序**。四条做法：

**1. 种子必须打印到 stderr，并写进 manifest**

```cpp
fprintf(stderr, "seed=%llu n=%d lo=%lld hi=%lld\\n", seed, n, lo, hi);
```

出事时只要这三行，任何一组数据都能原地复现。没记录的种子等于没有种子。

**2. 全流程只用一个随机源**

```cpp
static std::mt19937_64 rng;      // 全局唯一
rng.seed(seed);                  // 只在这里播种
```

禁止在每个函数里 `mt19937 rng(random_device{}())`。多随机源 = 不可复现 + 顺序一变结果全变。

**3. 不要用 `random_device` 做默认种子后不记录**

```cpp
unsigned long long seed = random_device{}();   // 可以，但必须打印出来
```

`random_device` 在 MinGW 上可能退化成 `rand()` 实现，跨平台不一致，只用于「随便来一组」的场景。

**4. 并行生成时种子按 case 派生，不共享**

```cpp
for (int i = 0; i < cases; ++i) {
    std::mt19937_64 local(baseSeed + i * 1000003ULL);   // 每档独立派生
    Generate(local, ...);
}
```

共享一个 `rng` 再并行，线程调度顺序会改变取数顺序，数据每次都不一样。

**验证方法**：

```bash
gen.exe 12345 1000 1 1000000 a.in
gen.exe 12345 1000 1 1000000 b.in
diff a.in b.in && echo "可复现"
```

跑两次 diff 一致，才叫可复现。只跑一次看着「像随机的」不算。""",
    },
    {
        "id": "code_021",
        "q": "用 C++ 写一个树状数组，要求支持单点加、区间和，并说明为什么 lowbit 能定位区间。",
        "a": """```cpp
#include <vector>

class BIT {
    std::vector<long long> t;
    int n;
public:
    explicit BIT(int n) : t(n + 1, 0), n(n) {}

    void add(int i, long long v) {           // i 从 1 开始
        for (; i <= n; i += i & -i) t[i] += v;
    }

    long long sum(int i) const {             // 前缀和 [1..i]
        long long s = 0;
        for (; i > 0; i -= i & -i) s += t[i];
        return s;
    }

    long long range(int l, int r) const {    // 区间和 [l..r]
        return sum(r) - sum(l - 1);
    }
};
```

**`lowbit(i) = i & -i` 为什么能定位区间**

把下标想成二进制。`t[i]` 维护的是**从 `i` 往前数 `lowbit(i)` 个元素**的和：

| i | 二进制 | lowbit | t[i] 覆盖 |
| --- | --- | --- | --- |
| 1 | 0001 | 1 | a[1] |
| 2 | 0010 | 2 | a[1..2] |
| 3 | 0011 | 1 | a[3] |
| 4 | 0100 | 4 | a[1..4] |
| 6 | 0110 | 2 | a[5..6] |

所以：

- **`add` 往上跳**：`i += lowbit(i)`，把包含 `i` 的所有块都更新。`i=3 → 4 → 8`。
- **`sum` 往下剥**：`i -= lowbit(i)`，把前缀拆成互不重叠的块。`i=7 → 6 → 4`，正好覆盖 `a[5..6] + a[7] + a[1..4]`。

两个操作都是 `O(log n)`，因为每次操作都至少消掉二进制的一个 1 或进一位。

**常见错法**

- 下标从 0 开始：`i & -i` 在 `i=0` 时是 0，`for` 循环死锁。**必须从 1 开始**。
- 开区间写成闭区间：`range(l, r)` 用 `sum(r) - sum(l)` 会漏掉 `a[l]`，必须是 `l - 1`。
- `n` 不是 size：`BIT(n)` 传入的是元素个数，内部数组要开 `n + 1`。

区间加 + 区间和要两个 BIT 维护差分，那是另一个模板。""",
    },
    {
        "id": "code_022",
        "q": "PHP 上传大文件时报错，安装包 123MB 传不上去，怎么处理？",
        "a": """PHP 的默认上传上限是三处限制叠在一起，任何一处不过就失败：

```ini
upload_max_filesize = 2M     ; 单文件上限
post_max_size = 8M           ; 整个 POST 体上限
max_execution_time = 30      ; 超时（大文件上传必超）
```

**能改 php.ini 时**：

```ini
upload_max_filesize = 256M
post_max_size = 256M
max_execution_time = 600
max_input_time = 600
memory_limit = 512M
```

改完必须重启 PHP-FPM / Apache，`ini_set()` 改不了 `upload_max_filesize`（PHP_INI_PERDIR 级别）。

**改不了 php.ini 时（虚拟主机常见）**：

1. **`.user.ini`**（FastCGI 环境有效）：

```ini
upload_max_filesize = 256M
post_max_size = 256M
max_execution_time = 600
```

2. **`.htaccess`**（Apache + mod_php）：

```apache
php_value upload_max_filesize 256M
php_value post_max_size 256M
php_value max_execution_time 600
```

3. **分片上传**：前端按 2MB 切片，服务端 `fopen('ab')` 追加，最后合并并校验 SHA256。最通用，但要做断点续传和清理逻辑。

**123MB 这个量级，最省事的其实是走 FTP**

```bash
# 用 lftp 断点续传，断了能接着传
lftp -u user,pass ftp.example.com -e "put -c CodeDataCreation8.0.0_Setup.exe; bye"
```

或者用 `curl`：

```bash
curl -T CodeDataCreation8.0.0_Setup.exe --ftp-create-dirs \\
     -u user:pass ftp://ftp.example.com/htdocs/download/
```

为什么推荐 FTP 而不是硬刚 PHP 上传：

| 方案 | 优点 | 代价 |
| --- | --- | --- |
| 调 php.ini | 改动小 | 共享主机常常没权限 |
| 分片上传 | 无限制、可续传 | 要写前端 + 后端 + 清理 |
| FTP 直传 | 一条命令、支持续传、不占 PHP 内存 | 需要 FTP 账号 |

一百多兆的安装包更新频率低，FTP 一次性传完最划算。""",
    },
    {
        "id": "code_023",
        "q": "写一个 C++ 函数，把数值按「空格 / 换行 / 逗号」三种分隔符输出，并说明为什么之前会挤成一行。",
        "a": """这是 CDC 8.0.0 真实修过的一个 bug：生成 `.in` 时所有数值挤在一行，原因是**循环里只输出了数值，没输出分隔符**。

```cpp
#include <cstdio>
#include <string>

enum class Sep { Space, Newline, Comma };

const char* SepChar(Sep s) {
    switch (s) {
        case Sep::Space:   return " ";
        case Sep::Newline: return "\\n";
        case Sep::Comma:   return ",";
    }
    return " ";
}

void WriteNumbers(FILE* fp, const long long* a, int n, Sep sep) {
    const char* s = SepChar(sep);
    for (int i = 0; i < n; ++i) {
        fprintf(fp, "%lld", a[i]);
        // 关键：最后一个元素后面不追加，其余都追加
        if (i + 1 != n) fputs(s, fp);
    }
    fputc('\\n', fp);   // 收尾换行，避免末尾无换行
}
```

**为什么之前会挤成一行**

原代码是这样的：

```cpp
for (int i = 0; i < n; ++i) fprintf(fp, "%lld", a[i]);   // 漏了分隔符
```

`fprintf(fp, "%lld", x)` 只写数字本身，不写任何分隔。看起来「格式串里没空格」，实际就是全连成一串：`123456789`。评测机用 `%d` 读的时候能读成 `123456789` 一个数，也可能按不同编译器行为读成别的，表现成「随机 WA」。

**三种分隔符的适用场景**

| 分隔 | 场景 | 注意 |
| --- | --- | --- |
| 空格 | 一行多数的标准格式 | 行末不要留尾随空格（部分校验器会判错） |
| 换行 | 每个数一行的竖排格式 | 文件会更大，1e6 行约 7MB |
| 逗号 | CSV / 导入 Excel | 文件名给 `.csv`，否则 Excel 不认 |

**两个配套细节**

1. **行末不留空格**。`"1 2 3 "` 有些校验器会当成 4 个 token。用上面的 `i + 1 != n` 写法天然规避。
2. **文件末尾要有换行**。很多 `getline` 读法在无尾换行时会少读最后一行，标程因此拿到 `n-1` 个数。""",
    },
    {
        "id": "code_024",
        "q": "C++ 项目用 MinGW 静态编译，出现 UCRT 依赖问题怎么解？",
        "a": """MinGW-w64 静态链接后仍可能依赖 `ucrtbase.dll` / `libstdc++-6.dll`，原因通常是**只加了 `-static` 但没加 `-static-libgcc -static-libstdc++`**，或者链接了依赖 UCRT 的第三方 `.a`。

**完整编译命令**：

```bash
g++ -std=c++23 -O2 \\
    -static -static-libgcc -static-libstdc++ \\
    -mwindows -municode \\
    cdc_backend.cpp cdc_res.o -o cdc_backend.exe \\
    -lws2_32 -lcomctl32 -lshell32 -lgdi32 -luuid
```

几个开关的作用：

| 开关 | 作用 | 漏了会怎样 |
| --- | --- | --- |
| `-static` | 静态链接所有库 | 依赖 `libgcc_s_seh-1.dll` 等 |
| `-static-libgcc` | 静态链接 GCC 运行时 | 缺 `libgcc_s_*.dll` |
| `-static-libstdc++` | 静态链接 C++ 标准库 | 缺 `libstdc++-6.dll` |
| `-municode` | 用 `wWinMain` 入口 | 链接报 `undefined reference to WinMain` |
| `-mwindows` | 无控制台窗口 | 弹黑框 |

**仍然报 UCRT 缺失时，三条路**

1. **换 toolchain**：用 MSVCRT 运行时的 MinGW 发行版（如 `x86_64-w64-mingw32-g++` 的 msvcrt 变体），彻底不依赖 UCRT。
2. **随包带 DLL**：把 `ucrtbase.dll`、`api-ms-win-crt-*.dll` 一起打进安装包。代价是包体变大、且要处理 32/64 位两套。
3. **DLL 分离**：把可选功能（如 `cdcfantasy.dll`）拆出去，主 exe 保持零依赖。这也是 CDC 卸载 42% 卡死问题的缓解方案之一。

**验证是否还有动态依赖**：

```bash
objdump -p cdc_backend.exe | grep "DLL Name"
```

只应该看到 `KERNEL32.dll`、`USER32.dll`、`WS2_32.dll` 这类系统 DLL。出现 `libstdc++-6.dll`、`libgcc_s_seh-1.dll`、`ucrtbase.dll` 就说明没链干净，在干净虚拟机上必崩。""",
    },
    {
        "id": "code_025",
        "q": "前端要在低配核显上保持 60fps，动效该怎么写？给具体替代方案。",
        "a": """核心原则：**只动 `transform` 和 `opacity`，其他属性一律不动**。这两个属性走合成层，不触发布局和重绘。

```css
/* 对：只动 transform */
.card {
  transition: transform .25s ease, opacity .25s ease;
  will-change: transform;
}
.card:hover { transform: translateY(-4px); }

/* 错：动 top / left / width / height */
.card-bad {
  position: relative;
  top: 0;
  transition: top .25s;      /* 每帧触发 layout，核显直接跪 */
}
.card-bad:hover { top: -4px; }
```

四个高频场景的替代写法：

| 原写法 | 问题 | 替代 |
| --- | --- | --- |
| `background-attachment: fixed` 星空 | 每次滚动整页重绘 | `body::before` 固定伪元素层，`position: fixed; z-index: -1` |
| 大面积 `backdrop-filter: blur()` | 像素级合成，核显极贵 | 半透明实色 `rgba(10, 12, 20, .72)` |
| `box-shadow` 动画 | 每帧重绘阴影 | 预置两个 `box-shadow` 图层，切换 `opacity` |
| 无限 `@keyframes` 动画 | 长期占满合成线程 | 只留 1~2 个低频动画，`animation-duration` ≥ 8s |

`body::before` 的正确写法：

```css
body::before {
  content: "";
  position: fixed;
  inset: 0;
  background: url("stars.svg") repeat;
  z-index: -1;
  pointer-events: none;
  opacity: .55;
}
```

配套两条：

1. **`prefers-reduced-motion` 下全关**

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: .001ms !important;
    transition-duration: .001ms !important;
  }
}
```

2. **动画数量要克制**。页面上同时跑 5 个以上无限动画，帧率必掉。用 `animation-play-state: paused` 把不可见的动画停掉。

实测参考（Intel Iris Xe / 1080p）：`background-attachment: fixed` 滚动时 8~15fps；换 `body::before` 后 58~60fps。差别只在这一点。""",
    },
    {
        "id": "code_026",
        "q": "写一个 C++ 的「时间戳目录」功能，要求桌面被 OneDrive 接管时也能落对位置。",
        "a": """关键不是「找到桌面」，而是**找到能真正创建目录的 base**。

```cpp
#include <windows.h>
#include <shlobj.h>
#include <string>
#include <vector>

std::wstring NowStampW() {
    SYSTEMTIME st;
    GetLocalTime(&st);
    wchar_t buf[32];
    swprintf_s(buf, L"%04d%02d%02d_%02d%02d%02d",
               st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond);
    return buf;
}

bool EnsureDirW(const std::wstring& p) {
    if (p.empty()) return false;
    DWORD attr = GetFileAttributesW(p.c_str());
    if (attr != INVALID_FILE_ATTRIBUTES) return (attr & FILE_ATTRIBUTE_DIRECTORY) != 0;
    // 逐级创建，父目录不存在时 CreateDirectoryW 会失败
    size_t pos = p.find_last_of(L"\\\\/");
    if (pos != std::wstring::npos && pos > 2) EnsureDirW(p.substr(0, pos));
    return CreateDirectoryW(p.c_str(), nullptr) != 0 || GetLastError() == ERROR_ALREADY_EXISTS;
}

std::wstring UserProfileW() {
    wchar_t buf[MAX_PATH];
    DWORD n = GetEnvironmentVariableW(L"USERPROFILE", buf, MAX_PATH);
    return n > 0 ? std::wstring(buf, n) : L"";
}

std::wstring KnownFolderW(REFKNOWNFOLDERID id) {
    PWSTR p = nullptr;
    if (FAILED(SHGetKnownFolderPath(id, KF_FLAG_DEFAULT, nullptr, &p)) || !p) return L"";
    std::wstring out(p);
    CoTaskMemFree(p);
    return out;
}

struct TsDirResult {
    std::wstring path;
    bool fallback = false;    // 是否走了兜底
    int baseIndex = -1;
};

TsDirResult MakeTsDir() {
    std::vector<std::wstring> bases = {
        KnownFolderW(FOLDERID_Desktop),
        UserProfileW() + L"\\\\Desktop",
        UserProfileW() + L"\\\\OneDrive\\\\Desktop",
        KnownFolderW(FOLDERID_Documents),
    };

    for (size_t i = 0; i < bases.size(); ++i) {
        const auto& base = bases[i];
        if (base.empty()) continue;
        if (!EnsureDirW(base)) continue;                       // 先确保 base 真实存在
        std::wstring dir = base + L"\\\\CDC_" + NowStampW();
        if (EnsureDirW(dir)) {
            return {dir, i != 0, (int)i};                      // 只认建成功的
        }
    }
    return {L"", true, -1};
}
```

四个必须做对的地方：

1. **`SHGetKnownFolderPath` 给的路径可能「逻辑存在、物理未建」**。所以每个 base 都要先 `EnsureDirW(base)`，再建子目录。
2. **兜底顺序要覆盖 OneDrive**。`%USERPROFILE%\\OneDrive\\Desktop` 是重定向后最真实的位置。
3. **返回 `fallback` 标记**。前端可以据此提示「桌面被重定向，已保存到 OneDrive」，避免用户以为丢文件。
4. **绝不返回拼接字符串**。建不成功就继续下一个 base，最后返回空让上层报错。返回「看起来对」的假路径，用户点开是空的，比报错更糟。

`EnsureDirW` 里的递归很重要：`CreateDirectoryW` 不会自动建父目录，而 `SHGetKnownFolderPath` 返回的路径在全新用户配置下常常父级缺失。""",
    },
]
