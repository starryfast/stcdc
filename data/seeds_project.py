# -*- coding: utf-8 -*-
"""CDC 项目知识 seed：让模型能准确回答「这个项目怎么做的」。"""

SEEDS = [
    {
        "id": "proj_001",
        "q": "Code data creation 是什么？和 CDC DataGen 是同一个东西吗？",
        "a": """是同一个。**Code data creation** 是 2026-11 统一后的正式名称，**CDC DataGen** 是 7.x/8.0 时期的旧称，代码里的 `cdc_backend`、`CDC_` 前缀、`.cdc` 配置都沿用旧名。

**当前五个项目**

| 项目 | 定位 | 语言 | 协议 |
| --- | --- | --- | --- |
| Code data creation | C++ 图形化测试数据生成器，v8.0.0「幻想」 | C++ / HTML / PHP | GPL-3.0 |
| CDCCMD | Windows 命令行工具，v1.2.0 | C++ | MIT |
| PHP 图床 | 自建图片托管，`tu.mjhcsp.xyz` | PHP / JS | 自建 |
| CDCCLmc 启动器 | Minecraft 启动器，v1.0.0 | C++ 跨平台 | 开源 |
| CDCAI 浏览器 | Edge 内核本地浏览器，v1.0.2 | C# / .NET 10 / WebView2 | 自研 |

**官网**

- 团队官网：`www.mjhcsp.xyz`
- CDC 官网：`cdcgw.mjhcsp.xyz`
- 仓库：`gitcode.com/starryfast`

**名字变更的原因**：此前项目挂在别的平台组织下，署名、链接、招募入口都散在别人地盘。2026-09-29 团队正式归口 GitCode，建了自己的组织「Code data creation 编写」，从此署名只有一个来源。2026-11 全站统一命名，从安装包、更新器、仓库到两官网与文档全部对齐。

**一句话**：CDC 解决「造测试数据」，CDCCMD 解决「装工具」，图床解决「存东西」，CDCCLmc 解决「进游戏」，CDCAI 浏览器解决「上网」。""",
    },
    {
        "id": "proj_002",
        "q": "CDC 8.0.0 的整体架构是怎样的？为什么选择「单 exe + 内嵌前端」？",
        "a": """**架构：本机即服务**

```
cdc_backend.exe (单文件，静态链接)
├── 内嵌 index.html（RCDATA 资源）
├── HTTP 服务 127.0.0.1:<CDC_PORT>
├── 工作线程 ServerLoop（accept 循环）
├── 主线程 GetMessageW 消息泵（系统托盘）
└── cdcfantasy.dll（懒加载，可选）
```

**为什么是单 exe**

1. **开箱即用**。用户双击就跑，不装运行时、不配环境。安装包 124MB 内置完整 mingw64，但程序本身零外部依赖。
2. **攻击面收窄**。只监听 loopback 地址，不对外网开放，端口用不易冲突的 <CDC_PORT>。
3. **本机优先**。所有重活（编译、对拍、生成、正则、转换）都在用户机器上跑，云端只是可选增强，离线也能用核心功能。

**前端为什么内嵌**

```
index.html → cdc.rc 的 IDR_INDEX(RCDATA) → windres → cdc_res.o → 链进 exe
```

好处是「用户手里的 exe 永远等于仓库里的源码」，没有版本错配。代价是一条铁律：**改前端必须重编 exe 才生效**，没有热更新。

**前后端桥接**

前端只有一个 `api` 对象，是 `Proxy(webBridge)` 的薄封装：

```javascript
const api = new Proxy({}, {
  get(_, name) { return (...args) => webBridge(name, ...args); }
});
```

`api.generate(...)` 不是 fetch，是进程内调用落到 C++ 路由。所以「只在 C++ 侧加路由、前端是调不到的」，新页面要独立发请求必须另起 `dpost()`。

**技术栈**

- C++23，`-std=c++23 -static -mwindows -municode`
- MinGW-w64 g++，静态链接
- Win32 API（不用 Qt/MFC）
- WebView2 渲染前端
- Inno Setup 打包

**为什么不用 Electron**

包体从 124MB 涨到 200MB+，内存占用翻倍，且 Intel 核显上更卡。单 exe 方案在这个场景下更合适。""",
    },
    {
        "id": "proj_003",
        "q": "CDC 有哪些「红线」？为什么说它们来自真实翻车？",
        "a": """18 条红线，每一条背后都是一次真实事故。按类别列：

**云端**

| 红线 | 违反后果 |
| --- | --- |
| 改 XOR 密钥必须同步重编码密文 | 解出乱码，云端断连 |

原事故：把密钥从 `cdc_7_1_xor` 改成 `cdc_8_0_xor` 却只改了密钥字符串，`DecodeCloud()` 解出乱码，域名指向不存在的地址，所有 `<AUTH_HEADER>` 调用被拒。

**目录与路径**

| 红线 | 违反后果 |
| --- | --- |
| 时间戳目录多 base + 先 EnsureDir | 目录不落在桌面 |
| 取特殊目录用 known folder | 重定向机器失效 |
| 中文路径走宽字符 `_wfopen` | 配置静默没写 |

原事故：`GetDesktopPath()` 返回「逻辑存在、物理未建」的路径，目录永远落进文档，用户说「桌面空空如也」。改用 `FOLDERID_Desktop` + 每个 base 先 `EnsureDir`。

**打包**

| 红线 | 违反后果 |
| --- | --- |
| 新增随包文件必进 iss `[Files]` | dll/资源静默缺失 |
| 默认只打本次记录 | 整目录误打包 |
| 注释行尾禁 `\\`；对象必设 Parent | 吞代码 / 窗不显 |

原事故：加了 `cdcfantasy.dll` 的 `LoadLibraryW` 却忘了改 `cdc_setup.iss`，装完「幻想增强引擎」整段消失。

**前端**

| 红线 | 违反后果 |
| --- | --- |
| 每页落点独立，不偷用别页输入 | `.out` 落错目录 |
| WebView 必给「粘贴路径」通道 | 取不到本地文件 |
| DOMContentLoaded 绑定带守卫 | 弹窗能开打不了字 |
| 只增量美化，禁从零重写 | 功能被删光 |

原事故：某轮「前端全部重写」把 gen/compile/zip/tools/account/msg/ai/settings 8 个功能页和多个模块全删了，用户震怒。之后确立「完整功能底稿永远是改动基线」。

**性能**

| 红线 | 违反后果 |
| --- | --- |
| 禁 fixed 背景 / 大面积毛玻璃 | 核显掉帧 |
| 动画只留极少、低频 | 占满合成线程 |

原事故：`background-attachment: fixed` 星空背景 + 大面积 `backdrop-filter`，在 Intel 核显笔记本上滚动掉到个位数帧。改 `body::before` 伪元素层后回到 58~60fps。

**工程纪律**

| 红线 | 违反后果 |
| --- | --- |
| 长行整行替换 + 花括号配平 | CSS 截断崩样式 |
| 删代码块前先 grep 内部具名函数 | 误删共享工具 |
| 服务循环与消息泵分线程 | 托盘收不到回调 |
| 过滤器永远兜底 `*.*` | 选文件一片空白 |
| 测速必须在服务端真实拉字节 | 失效节点判最快 |

**一句话**：这些不是教科书规范，是伤疤。每条都值 2¹⁰ 次重试。""",
    },
    {
        "id": "proj_004",
        "q": "CDC 的开源版怎么剥离云端凭据？具体改哪几行？",
        "a": """核心是**让解密函数返回空串**，云端主机和令牌密文全部不参与编译。

**原始实现的三个部件**

```cpp
static const char kCloudEnc[]    = { 0x1f, 0x08, ... };  // 密文数组
static const char kCloudXorKey[] = "cdc_8_0_xor";        // 密钥
static const char kTokenEnc[]    = { ... };              // 令牌密文

std::string DecodeCloud() {
    std::string out;
    for (size_t i = 0; i < sizeof(kCloudEnc)-1; ++i)
        out += (char)(kCloudEnc[i] ^ kCloudXorKey[i % (sizeof(kCloudXorKey)-1)]);
    return out;
}

std::string DecodeToken() {
    // 同理解码
}
```

**开源版改法**

```cpp
std::string DecodeCloud() { return ""; }   // 直接返回空
std::string DecodeToken() { return ""; }
```

只改这两行还不够，要做三件事才算干净：

1. **删掉密文数组**。留着 `kCloudEnc` 就是留着可被 XOR 还原的凭据，密钥也在旁边，等于没加密。
2. **删掉所有调用点的云端分支**。`if (!cloud.empty()) { ... }` 这类逻辑要整段移除，避免「空串也能进某个分支」。
3. **检查前端**。前端永不出现任何云端域名，`index.html` 里搜一遍 `http`、`mjhcsp`、`ser.`。

**验证方法**

```bash
# 1. 编译产物里搜不到域名
strings cdc_backend.exe | grep -i "mjhcsp\|ser\." && echo "有残留"

# 2. 前端源码里搜不到
grep -ri "mjhcsp\|<AUTH_HEADER>" index.html cdc.rc

# 3. 运行时抓包确认无外连
# 用 Process Monitor 或 Wireshark 看是否有 DNS 查询
```

**开源版的定位**

不是「功能阉割版」，是「纯本地版」：

| 功能 | 闭源版 | 开源版 |
| --- | --- | --- |
| 数据生成 | ✅ | ✅ |
| 对拍 | ✅ | ✅ |
| C++ 编译 | ✅ | ✅ |
| AI 助手（云端） | ✅ | ❌ 需自备 Key |
| 账号系统 | ✅ | ❌ 移除 |
| 云端更新检查 | ✅ | 保留（指向 GitCode Releases） |

**红线**：`DecodeCloud()` / `DecodeToken()` 必须返回空串，且密文数组必须物理删除。只改函数不删数组，等于把钥匙和锁一起送人。""",
    },
    {
        "id": "proj_005",
        "q": "CDC 的性能红线是怎么定出来的？具体数字是多少？",
        "a": """来自 **Intel 核显笔记本**上的实测：滚动从 8~15fps 回到 58~60fps，改的就是三条 CSS。

**测试环境**

- Intel Iris Xe 核显（96EU，共享显存）
- 1080p 屏幕
- 星云背景 + 多个功能页切换

**三条禁忌与替代**

| 禁忌 | 实测表现 | 替代方案 |
| --- | --- | --- |
| `background-attachment: fixed` 星空背景 | 滚动 8~15fps，每次滚动触发整页重绘 | `body::before` 固定伪元素层 |
| 大面积 `backdrop-filter: blur()` 毛玻璃 | 极卡，像素级合成 | 半透明实色 `rgba(10,12,20,.72)` |
| 高频持续动画 | 占满合成线程，其他动画卡顿 | 只留 1~2 个低频（`duration ≥ 8s`），`will-change: transform` |

**为什么 fixed 背景这么贵**

`background-attachment: fixed` 让背景相对于视口固定，每次滚动都需要重新计算背景位置并重绘整页。核显没有独立的合成资源，这个重绘代价直接吃掉帧预算。

改成伪元素：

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

伪元素进独立合成层，滚动时不重绘，只移动图层。

**为什么毛玻璃这么贵**

`backdrop-filter` 需要读取背景像素 → 高斯模糊 → 混合，是**逐像素**操作。1080p 下一块 1000×600 的区域就是 60 万像素的模糊计算，每帧都要算。

核显的填充率只有独显的十分之一左右，这个开销直接爆掉 16ms 预算。

**动画的克制**

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: .001ms !important;
    transition-duration: .001ms !important;
  }
}
```

用户开了「减少动态效果」就全关。这既是性能优化，也是无障碍要求。

**验证方法**

Chrome DevTools → Performance 面板录制滚动：

- 看 FPS 曲线是否稳定在 60
- 看 `Rendering` 是否每帧都在 `Paint`
- 看 `Layers` 面板图层数量

**一句话**：好看的前提是绝不卡。在核显机器上 60fps 是硬指标，达不到就砍效果。""",
    },
    {
        "id": "proj_006",
        "q": "CDC 的 Inno Setup 打包脚本有哪些坑？给出完整要点。",
        "a": """核心是四个坑，每个都有对应的写法。

**1. AppMutex 防多开**

```ini
[Setup]
AppMutex=CDCExceed80_Mutex
```

程序监听 `127.0.0.1:<CDC_PORT>`，第二个实例 `bind` 失败会静默退出。程序自己也要 `CreateMutexW` 同名互斥量，两边名字必须逐字一致。

**2. GUID 双花括号**

```ini
AppId={{8F3A21C4-6D72-4B19-9E55-CDC800000000}
```

`{` 在 Inno 里是常量起始符，字面量花括号要写 `{{`。用 `#define` 存时更绕：

```ini
#define MyGuid "{{8F3A21C4-...}"
AppId={#MyGuid}
```

**卸载注册表键必须用 GUID**，写成中文名会在「已安装的应用」里找不到，用户只能去注册表手工删。

**3. 注释行尾不能有反斜杠**

```ini
; 这条注释以反斜杠结尾 \\    ← 会吞掉下一行
```

Inno 把行尾 `\\` 当续行符，下一行代码整体失效，报的错指不到真凶。

**4. 新增文件必须同步 `[Files]`**

```ini
[Files]
Source: "cdc_backend.exe"; DestDir: "{app}"; DestName: "{#MyDestExeName}"; Components: main
Source: "cdcfantasy.dll";  DestDir: "{app}"; Components: main
Source: "mingw64\\*";       DestDir: "{app}\\mingw64"; Flags: recursesubdirs; Components: main
```

`cdcfantasy.dll` 漏写的那次，装完「幻想增强引擎」整段消失。源码引用和打包脚本是两处，改一处必漏另一处。

**5. 跨上下文与 Parent**

```pascal
[Code]
procedure InitializeWizard();
var
  Bmp: TBitmapImage;
begin
  Bmp := TBitmapImage.Create(WizardForm);
  Bmp.Parent := WizardForm.WelcomePage;   // 必须显式设置
  Bmp.Bitmap.LoadFromFile('wizard.bmp');
end;
```

`TBitmapImage.Create(Owner)` 只设了 Owner，不设 `Parent` 就不显示。`WizardSilent` / `UninstallSilent` 不能跨上下文调用。

**6. 卸载 42% 挂起**

mingw64 的 UCRT 依赖导致卸载时文件被占用。缓解方案：

- DLL 分离，把可选组件拆出去
- 卸载前先结束进程（`CloseApplications=yes`）
- `RestartApplications=no`

**7. 编译验证**

```bash
# 检查包内文件（压缩流不能明文 grep）
iscc /Q cdc_setup.iss
7z l Output/CodeDataCreation8.0.0_Setup.exe | head -50
```

`Compression=lzma2/ultra` 下包内是压缩流，**不能用明文 grep 验证包内容**，只能靠源码与构建日志，或者解包后检查。

**完整骨架**

```ini
#define MyAppName "Code data creation"
#define MyAppVer "8.0.0"
#define MyDestExeName "cdc_backend.exe"
#define MyGuid "{{8F3A21C4-6D72-4B19-9E55-CDC800000000}"

[Setup]
AppId={#MyGuid}
AppName={#MyAppName}
AppVersion={#MyAppVer}
AppMutex=CDCExceed80_Mutex
DefaultDirName={autopf}\\CDC
UninstallDisplayName={#MyAppName} {#MyAppVer}
Compression=lzma2/ultra
SolidCompression=yes
CloseApplications=yes

[Files]
Source: "cdc_backend.exe"; DestDir: "{app}"; Components: main
Source: "cdcfantasy.dll";  DestDir: "{app}"; Components: main
Source: "mingw64\\*";       DestDir: "{app}\\mingw64"; Flags: recursesubdirs; Components: main

[Icons]
Name: "{group}\\{#MyAppName}"; Filename: "{app}\\{#MyDestExeName}"
Name: "{autodesktop}\\{#MyAppName}"; Filename: "{app}\\{#MyDestExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"
```""",
    },
    {
        "id": "proj_007",
        "q": "CDCCMD 是什么？它怎么做到免管理员安装的？",
        "a": """**CDCCMD** 是一个 Windows 命令行工具（v1.2.0，MIT 协议），给系统加一组新的 CMD 命令。

**五个核心能力**

| 命令 | 作用 |
| --- | --- |
| `cdccmd` | 主入口，帮助与版本 |
| `cdcjs` | 交互式加速下载 GitHub Releases（替代 `git clone`） |
| `cdcgb` | 打开项目网址 |
| `uncdccmd` | 一键卸载 |
| `cdccmd check` | 检查自身更新 |

**免管理员的原理**

不用写 `HKLM`，只碰 `HKCU` 和用户目录：

1. **exe 放用户目录**：`%LOCALAPPDATA%\\CDC\\bin\\cdccmd.exe`
2. **追加用户 PATH**（`HKCU\\Environment`，不是系统 PATH）
3. **别名用 `.cmd` 转发**，`%~dp0` 定位自身目录

```bat
@echo off
"%~dp0cdccmd.exe" %*
```

**PATH 追加的正确写法**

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

`NeedsAddPath` 防止重复安装时 PATH 里出现多段。

**广播环境变更新窗口生效**

```cpp
SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0,
                    reinterpret_cast<LPARAM>(L"Environment"),
                    SMTO_ABORTIFHUNG, 5000, nullptr);
```

**13 个加速节点自动选最快**

`cdcjs` 用 `curl_multi` 并发探测，选最快的那个。主用 `github.akams.cn`，备用 `gh.zwy.one`。

**老系统兼容**

- Windows 7/8 缺 TLS 1.2 → 用 WinHTTP 的 `WINHTTP_OPTION_SECURE_PROTOCOLS` 显式打开
- 缺 UCRT → 随包带 `ucrtbase.dll` 等
- 32/64 位两套安装包

**卸载要干净**

- 删 `%LOCALAPPDATA%\\CDC\\bin` 整个目录
- 从用户 PATH 精确删自己那一段（按 `;` 切分逐段比，不用 replace）
- 删 `HKCU\\...\\Uninstall\\{GUID}`

**为什么用 MIT 而不是 GPL**

CDCCMD 是「工具」，希望别人能自由集成到自己的脚本和发行版里。GPL 会传染，MIT 不会。CDC 主程序用 GPL-3.0，因为它本身是完整应用。""",
    },
    {
        "id": "proj_008",
        "q": "CDCAI 浏览器是怎么做 AI 助手的？为什么要改成「本地自带 Key」？",
        "a": """**CDCAI 浏览器** v1.0.2 是基于 Microsoft Edge WebView2 内核的本地浏览器（C# / .NET 10）。

**v1.0.2 的关键改动**

| 项 | v1.0.1 | v1.0.2 |
| --- | --- | --- |
| AI 密钥 | 服务器代理 | **本地自带 Key**，存 `ai.cfg` |
| WebView2 | 依赖系统 Edge | 安装包内置运行时 |
| 更新 | 打开下载页 | 直接下载并打开安装包 |
| 主题 | 单一 | 白/黑 + 背景图 |

**为什么改成自带 Key**

1. **服务端 Key 会被刷爆**。免费不限次数的 AI 助手，一旦用户量上来，API 账单不可控。
2. **隐私**。用户的问题不该经过第三方服务器。
3. **可靠性**。服务端代理多一层故障点，服务器挂了浏览器就残废。

新方案：`ai.cfg` 存用户自己的 OpenAI 兼容 API Key，请求直连模型服务商。用户填哪个用哪个，项目方不碰流量。

**`ai.cfg` 的结构**

```ini
[ai]
endpoint=https://api.example.com/v1/chat/completions
key=sk-xxxxxxxx
model=gpt-4o-mini
```

存本地，不上传。设置页给「测试连接」按钮，直接发一条 `ping`。

**WebView2 运行时内置**

Windows 10 有些机器没装 Edge WebView2 Runtime，启动会白屏。v1.0.2 把运行时打进安装包（约 120MB），代价是包体变大，收益是「装了就能用」。

检测逻辑：

```csharp
// 检查 WebView2 运行时是否存在
string version = CoreWebView2Environment.GetAvailableBrowserVersionString();
if (string.IsNullOrEmpty(version)) {
    // 提示安装或使用内置运行时
}
```

**一键 AI 翻译**

选中文本 → 右键 → 翻译 → 把当前页内容 + 目标语言发给模型 → 替换显示。用同一套 `ai.cfg` 配置。

**书签导入**

支持从 Chrome / Edge 导入 `Bookmarks` JSON 文件，解析 `roots.bookmark_bar.children` 递归展开。

**自动更新走 GitCode**

`gitcode.com/starryfast/CDCAIonline/releases` 提供 `latest.json`，程序定时检查，有新版直接下载安装包并启动。

**技术栈的选择理由**

| 方案 | 包体 | 内存 | 开发速度 |
| --- | --- | --- | --- |
| Electron | 150MB+ | 高 | 快 |
| CEF | 200MB+ | 高 | 中 |
| **WebView2** | 依赖系统（或内置 ~120MB） | 低 | 快 |
| 原生 Win32 | 极小 | 极低 | 慢 |

WebView2 是「包体、性能、开发速度」的平衡点，且 Edge 内核在国内兼容性最好。""",
    },
    {
        "id": "proj_009",
        "q": "CDC 前端只有 api.xxx()，为什么不能直接 fetch 后端？dpost 是什么？",
        "a": """因为前端跑在 WebView 里，`api` 是**进程内桥**，不是 HTTP 客户端。

**三层结构**

```
前端 JS  →  api Proxy  →  webBridge（进程内）  →  C++ 路由
                                    ↓
                          只有 dpost 才走真 HTTP
```

**`api` 的实现**

```javascript
const api = new Proxy({}, {
  get(_, name) {
    return (...args) => webBridge(name, ...args);
  }
});

// 调用
const r = await api.generate({ n: 1000 });
```

`webBridge` 是 WebView2 注入的原生对象，调用直接进 C++，**不经过网络**。

**为什么不能直接 fetch**

后端监听 `127.0.0.1:<CDC_PORT>`，理论上能 fetch。但：

1. **CORS**。WebView 加载的是 `file://` 或自定义协议，跨源请求被拦。
2. **端口可能变**。多开时端口会协商，硬编码 <CDC_PORT> 会失败。
3. **基址要动态取**。`window.CPP_BASE` 由 C++ 注入，可能为空（说明走桥接）。

**`dpost` 的作用**

给「必须走 HTTP」的场景用（比如大文件上传、流式响应）：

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

**`dpost` 必须挂 `window`**

它是多个 IIFE 共享的工具。历史上删「文档中心」IIFE 时顺手删了它，对拍页整页报 `dpost is not defined`。

正确做法：

```javascript
// 在最早的脚本里定义一次
window.dpost = async function(path, body) { ... };

// 其他 IIFE 直接用 window.dpost
```

**调试顺序**

1. `typeof api.generate` 是不是 `function`？不是 → 名字写错或 C++ 没注册。
2. C++ 侧有没有对应路由？没有 → 加路由。
3. 路由名大小写对不对？`Generate` 和 `generate` 是两个。
4. 参数结构对不对？桥接是 JSON 序列化的，函数传不进去。

**一句话**：`api` 是「本地函数调用」，`dpost` 是「本地 HTTP 请求」。选哪个取决于数据量和是否需要流式。""",
    },
    {
        "id": "proj_010",
        "q": "CDC 的幻想增强引擎（cdcfantasy.dll）是怎么设计的？",
        "a": """**定位**：可选增强模块，提供 20 项本机校验与分析能力，全离线运行。

**为什么要拆成 dll**

1. **启动速度**。主程序不加载就不占内存，冷启动快。
2. **可选**。用户不需要就不装，安装包里带但可以不注册。
3. **独立更新**。dll 能单独替换，不用重编 exe。

**三条导出契约**

```cpp
// 版本与能力描述，返回 JSON 字符串
const char* CDC_FX_ABI();

// 调用入口，入参出参都是 JSON 字符串
const char* CDC_FX_CALL(const char* jsonIn);

// 能力清单，返回 JSON 数组
const char* CDC_FX_LIST();
```

名字必须**逐字一致**，`GetProcAddress` 找不到就懒加载失败。

**主程序侧的加载**

```cpp
HMODULE h = LoadLibraryW(L"cdcfantasy.dll");   // 绝对路径，不用裸名
if (h) {
    auto abi  = (CDC_FX_ABI_T) GetProcAddress(h, "CDC_FX_ABI");
    auto call = (CDC_FX_CALL_T)GetProcAddress(h, "CDC_FX_CALL");
    auto list = (CDC_FX_LIST_T)GetProcAddress(h, "CDC_FX_LIST");
    if (!abi || !call || !list) {
        FreeLibrary(h);   // 缺一个就回滚，别泄漏
        h = nullptr;
    }
}
```

**20 项能力举例**

| 分类 | 能力 |
| --- | --- |
| 数据校验 | 值域检查、格式检查、重复检测 |
| 性能分析 | 文件体积统计、行数统计、生成耗时 |
| 安全 | 弱密码检测、敏感信息扫描 |
| 转换 | 进制转换、时间戳转换、编码转换 |
| 对比 | 文件 diff、目录 diff |

**调用协议**

```json
// 请求
{"cmd": "scan_secrets", "args": {"path": "D:/data"}}

// 响应
{"ok": true, "data": {"found": 3, "items": [...]}}
```

统一用 JSON 字符串进出，避免 C++ 结构体的 ABI 兼容问题（不同编译器/版本的结构体布局可能不同）。

**懒加载的价值**

主程序启动时**不加载** dll，只在用户点「幻想增强」按钮时才 `LoadLibraryW`。冷启动时间从 800ms 降到 350ms。

**打包必须带**

`cdc_setup.iss` 的 `[Files]` 必须显式列 `cdcfantasy.dll`。漏了的话源码能编、exe 能跑，但装出来的版本「幻想引擎整段消失」。

**红线**：新增随包文件必须同时出现在源码引用和安装脚本两处。""",
    },
    {
        "id": "proj_011",
        "q": "CDC 的对拍引擎怎么用？它和普通的 diff 有什么区别？",
        "a": """**核心区别：按 token 比，不按行比**。这样丢空格、换行位置不同不会误判。

**使用方式**

1. 准备两份代码（你的和标程）
2. 准备一组数据
3. 分别编译运行
4. 自动定位第一个不同的 token

**输出示例**

```
差异 #1: 第 1523 个 token 不同
  A: 行 87 列 12 -> [1234567]
  B: 行 87 列 12 -> [1234568]
```

直接告诉你是第几个 token、在第几行第几列、两边的值各是多少。

**为什么按 token 比**

评测机的判定是「忽略多余空白」，所以：

```
1 2 3
```
和
```
1
2
3
```
在评测机上是同一份答案。整行 diff 会报假差异，浪费排查时间。

**实现要点**

```cpp
struct Tok { string v; int line; int col; };

vector<Tok> ReadTokens(const string& file) {
    // 逐字符扫，遇到空白就切分
    // 记录每个 token 的行号和列号
}
```

然后逐个比较，不同就打印。长度不同也算差异。

**与普通 diff 的对比**

| 场景 | `diff` | CDC 对拍引擎 |
| --- | --- | --- |
| 空格不同 | 报差异（假） | 不报 |
| 换行位置不同 | 报差异（假） | 不报 |
| 数值不同 | 报差异（真） | 报差异，定位到 token |
| 长度不同 | 报差异 | 报差异，指出多出首个 |
| 浮点精度 | 报差异 | 可按 `eps` 判定 |

**浮点支持**

```cpp
bool same(double a, double b, double eps = 1e-6) {
    return fabs(a - b) <= eps * max(1.0, max(fabs(a), fabs(b)));
}
```

相对误差，不是绝对误差。`ans = 1e9` 时绝对误差 1e-6 不可能达到。

**失败留存**

不一致时自动保存 `hack.in`、`hack.ans`、`hack.wrong`，并记录种子。下次能原地复现。

**局限**

对拍只能证明「两份代码在小数据上一致」，不能证明标程正确。如果两份都错在同一处（比如都误解题意），对拍永远发现不了。

所以还要配合：

- 手算小样例
- 第三份独立实现
- 极端数据人工验证""",
    },
    {
        "id": "proj_012",
        "q": "CDC 8.0.0 有哪些功能？分别解决什么问题？",
        "a": """按「造数据到交题」的完整链路排：

**1. 数据生成**

| 模式 | 说明 |
| --- | --- |
| 随机模式 | 按值域批量造点，支持空格/换行/逗号分隔 |
| 生成器模式 | 在界面里直接写 C++，控住边界 |
| 自编译模式 | 把你的 AC 代码跑成 `.out` |

**2. 数据校验**

- 值域检查、格式检查
- 20 项本机校验（幻想引擎）

**3. 对拍**

两份代码 + 数据，自动定位首个差异 token。

**4. C++ 在线运行器**

界面里写代码直接编译运行，不用开 IDE。内置 mingw64。

**5. 正则工场**

批量替换、提取、校验。支持 ECMAScript 正则。

**6. 安全凭据生成器**

生成强密码、随机 token，检测弱密码。

**7. 进制与时间戳转换**

十进制/十六进制/二进制互转，Unix 时间戳与日期互转。

**8. 数据可视化**

生成数据的分布直方图，快速判断「随机是否够随机」。

**9. 操作历史**

记录每次生成/编译/对拍的参数，可回滚。

**10. 一键打包**

把生成的 `.in/.out` 打成可提交的 zip。

**时间戳目录**

每次操作自动建 `CDC_20261113_210653` 这样的目录，落在桌面（OneDrive 重定向也不丢）。

**系统托盘**

后台常驻，可在设置里开关。`autostart_ui` 存在 `cdc_tray.cfg`。

**AI 助手**

- 写生成器
- 读报错
- 解释算法

支持双模式：浏览器 localStorage 自备密钥 / 服务器配额。

**一句话**：从造数据到交题，一个 exe 全包。""",
    },
    {
        "id": "proj_013",
        "q": "CDC 团队为什么归口 GitCode？这对项目有什么实际影响？",
        "a": """2026-09-29 是团队真正成形的一天。此前挂在别的平台组织下，问题很具体。

**归口前的四个问题**

| 问题 | 表现 |
| --- | --- |
| 署名分裂 | 同一份代码在不同地方挂不同团队名，「某某团队研发」这类含糊说法 |
| 账号不在自己手里 | 私聊、招募、反馈分散在别人平台 |
| 规则被动 | 外部平台改规则，自己的介绍就得跟着改 |
| 反馈入口不统一 | Issue 提在三个地方，没人看得全 |

**归口后的变化**

1. **署名只有一个来源**：`gitcode.com/starryfast`，组织名「Code data creation 编写」。
2. **账号与私聊回到自己服务器**：`cdc_backend.exe` 提供私聊、用户统计、封禁等能力。
3. **招募、反馈、Issue 指向同一地址**：`www.mjhcsp.xyz/feedback.php` + GitCode Issues。
4. **不再因外部规则变动被动改介绍**。

**对开源的实际影响**

| 项 | 归口前 | 归口后 |
| --- | --- | --- |
| 仓库地址 | 分散 | 统一 `gitcode.com/starryfast` |
| Release 托管 | 多平台 | GitCode Releases 为主 |
| 协议声明 | 不统一 | CDC 用 GPL-3.0，CDCCMD 用 MIT |
| 更新检查 | 各自实现 | 统一读 `latest.json` |

**为什么选 GitCode 而不是 GitHub**

- 国内访问速度（GitHub 直连经常超时）
- Releases 下载不需要代理
- 中文界面，对目标用户更友好

GitHub 仍然保留镜像仓库，但主仓库和 Release 在 GitCode。

**承诺**

不承诺「永远免费」，但承诺：真要调整收费或协议，一定提前在仓库说明，不会悄悄改。已发布的版本会一直能下载、能用。

**一句话**：归口不是为了好看，是为了「署名、账号、反馈」三件事有一个确定的归属。""",
    },
    {
        "id": "proj_014",
        "q": "我想给 CDC 提一个功能建议，应该怎么提？团队会怎么处理？",
        "a": """三个入口，按「结构化程度」选。

**入口 1：站内反馈表单（推荐）**

`www.mjhcsp.xyz/feedback.php`

适合：具体功能建议、Bug 报告、使用问题。

表单会直接进后台，作者逐条看。写清楚这四项，处理最快：

| 项 | 说明 |
| --- | --- |
| 版本号 | 例如 `8.0.0`，不同版本行为不同 |
| 复现步骤 | 从启动到出问题的完整路径 |
| 期望行为 | 你以为会发生什么 |
| 实际行为 | 实际发生了什么（带截图更好） |

**入口 2：GitCode Issue**

`gitcode.com/starryfast` 对应仓库的 Issues。

适合：需要长期跟踪的功能请求、需要讨论的技术方案。

**入口 3：论坛**

`lt.mjhcsp.xyz`

适合：闲聊、提议、互相搭话。不用注册复杂账号。

**团队的处理原则**

1. **未完成的功能直接标注「计划中」**，不提前放进介绍里。所以你在官网看到的都是已实现的。
2. **已知限制单列一节**，不藏在帮助文档深处。
3. **版本历史逐条可查**，改了什么、为什么改都写清楚。

**什么样的建议会被优先采纳**

| 特征 | 例子 |
| --- | --- |
| 解决真实痛点 | 「生成 100 万行时卡死」 |
| 可复现 | 带版本号 + 步骤 |
| 改动范围明确 | 「加一个分隔符选项」 |
| 不破坏现有功能 | 增量而非重写 |

**什么样的建议会被搁置**

- 「全部重写一遍」（历史上真发生过，结果删了 8 个功能页）
- 没有具体场景的「优化一下性能」
- 要求加云端依赖的功能（违背「本机优先」）
- 破解/增强版相关（一律与官方切割）

**团队的工作法**

``` 
根因 → 改动行 → 下一步
```

- 根因：说清为什么坏，不是哪里坏
- 改动行：精确到文件与行
- 下一步：还差什么、谁是阻塞

**反馈的用途**

只用于回复与改进，不会拿去做别的。

**一句话**：带版本号、带步骤、带期望与实际，这样的反馈当天就能被处理。""",
    },
    {
        "id": "proj_015",
        "q": "CDC 的构建流程是怎样的？从源码到安装包要几步？",
        "a": """五步，缺一步产物就不完整。

**第 1 步：编译资源**

```bash
windres cdc.rc -o cdc_res.o
```

`cdc.rc` 里定义了 `IDR_INDEX`（前端 HTML）、`IDI_APP`（图标）、版本信息。前端改动必须重跑这一步。

**第 2 步：编译主程序**

```bash
g++ -std=c++23 -O2 \\
    -static -static-libgcc -static-libstdc++ \\
    -mwindows -municode \\
    cdc_backend.cpp cdc_res.o -o cdc_backend.exe \\
    -lws2_32 -lcomctl32 -lshell32 -lgdi32 -luuid
```

| 开关 | 作用 |
| --- | --- |
| `-static` | 静态链接，无外部 DLL |
| `-static-libgcc/-libstdc++` | 链干净 GCC 运行时 |
| `-mwindows` | 无控制台窗口 |
| `-municode` | 用 `wWinMain` 入口 |
| `-luuid` | 链接 `SHGetKnownFolderPath` 需要的 GUID |

**第 3 步：编译 dll**

```bash
g++ -std=c++23 -O2 -shared -static \\
    cdcfantasy.cpp -o cdcfantasy.dll \\
    -Wl,--out-implib,libcdcfantasy.a
```

导出三个函数：`CDC_FX_ABI`、`CDC_FX_CALL`、`CDC_FX_LIST`。

**第 4 步：验证依赖**

```bash
objdump -p cdc_backend.exe | grep "DLL Name"
```

只应该看到 `KERNEL32.dll`、`USER32.dll`、`WS2_32.dll` 这类系统 DLL。出现 `libstdc++-6.dll`、`ucrtbase.dll` 说明没链干净。

**第 5 步：打包**

```bash
iscc cdc_setup.iss
```

输出 `Output/CodeDataCreation8.0.0_Setup.exe`，约 124MB（内置 mingw64）。

**验证包内容**

```bash
7z l Output/CodeDataCreation8.0.0_Setup.exe
```

`lzma2/ultra` 压缩下不能明文 grep，必须解包看。

**完整脚本**

```bash
#!/bin/bash
set -e

VERSION=8.0.0
echo "=== 1. 资源 ==="
windres cdc.rc -o cdc_res.o

echo "=== 2. 主程序 ==="
g++ -std=c++23 -O2 -static -static-libgcc -static-libstdc++ \\
    -mwindows -municode \\
    cdc_backend.cpp cdc_res.o -o cdc_backend.exe \\
    -lws2_32 -lcomctl32 -lshell32 -lgdi32 -luuid

echo "=== 3. dll ==="
g++ -std=c++23 -O2 -shared -static cdcfantasy.cpp -o cdcfantasy.dll

echo "=== 4. 依赖检查 ==="
objdump -p cdc_backend.exe | grep "DLL Name"

echo "=== 5. 打包 ==="
iscc cdc_setup.iss

echo "=== 完成: Output/CodeDataCreation${VERSION}_Setup.exe ==="
ls -lh Output/*.exe
```

**四个常见失败**

| 现象 | 原因 |
| --- | --- |
| `undefined reference to WinMain` | 漏了 `-municode` |
| 运行时缺 `libstdc++-6.dll` | 漏了 `-static-libstdc++` |
| 装完没图标 | `IDI_APP` 数值 ID 不一致，改用字符串名 |
| 装完幻想引擎消失 | `[Files]` 漏了 `cdcfantasy.dll` |

**上传大包**

124MB 超出 PHP 默认上传限制（`upload_max_filesize = 2M`），走 FTP：

```bash
curl -T Output/CodeDataCreation8.0.0_Setup.exe \\
     --ftp-create-dirs -u user:pass \\
     ftp://ftp.example.com/htdocs/download/
```""",
    },
    {
        "id": "proj_016",
        "q": "CDC 的「根因 → 改动行 → 下一步」工作法具体怎么用？给个例子。",
        "a": """这是一套**排查格式**，写进每次回复和每次提交说明。

**三段式**

```
根因   → 为什么坏（不是哪里坏）
改动行 → 精确到文件与行，给前后对照
下一步 → 还差什么、谁是阻塞、要不要回归
```

**完整例子：时间戳目录不在桌面**

**现象**：点「生成时间戳目录」，提示成功，但桌面找不到，实际落在「文档」。

**根因**（第一段）

`ApiMakeTsDir` 原本的逻辑是「取桌面路径，若不存在就跳到文档兜底」。问题是某些机器上 `GetDesktopPath()` 返回的是一个**尚未创建的虚拟桌面路径**（OneDrive 接管、组策略重定向都会导致），于是校验通过、目录建不出来，代码静默跳到文档。

不是「桌面路径取错了」，是「只校验了路径名字，没校验路径能不能用」。

**改动行**（第二段）

```cpp
// 改前
std::wstring dir = GetDesktopPath() + L"\\\\CDC_" + stamp;
if (!EnsureDir(dir)) dir = GetDocumentsPath() + L"\\\\CDC_" + stamp;
return dir;

// 改后
std::vector<std::wstring> bases = {
    GetDesktopPath(),
    UserProfileW() + L"\\\\Desktop",
    UserProfileW() + L"\\\\OneDrive\\\\Desktop",
    GetDocumentsPath(),
    ExeDirW()
};
for (auto& base : bases) {
    if (base.empty()) continue;
    if (!EnsureDirW(base)) continue;           // 先确保 base 真实存在
    std::wstring dir = base + L"\\\\CDC_" + NowStampW();
    if (EnsureDirW(dir)) return dir;            // 只认建成功的
}
return L"";                                     // 全失败就报错
```

**下一步**（第三段）

- 加回归测试：在 OneDrive 重定向的账号下点一次，确认落在 `OneDrive\\Desktop`
- 前端提示：`fallback: true` 时显示「桌面被重定向，已保存到 OneDrive」
- 阻塞项：无

**为什么这个格式有用**

| 只写现象 | 写根因 |
| --- | --- |
| 「目录不对，修好了」 | 「只校验名字没校验可用性，改成多 base + 先建后验」 |
| 三天后自己也看不懂 | 三个月后还能照着改 |

**配套三样东西**

1. **表格**：对比方案优劣
2. **明确步骤**：可复制执行
3. **大白话**：遇阻时把技术黑话翻成人话

**用户要的是什么**

不是「我建议你可以考虑」，是「自主交付完整可用成品 + 代码级补丁」。所以默认直接给改动、给补丁、给验证结果，只在确实歧义时才反问。

**一句话**：只描述现象的人永远在救火，能说出根因的人才在修水管。""",
    },
    {
        "id": "proj_017",
        "q": "CDC 项目用的是什么开源协议？为什么不同项目不一样？",
        "a": """按「项目性质」选协议，不一刀切。

| 项目 | 协议 | 理由 |
| --- | --- | --- |
| Code data creation | GPL-3.0 | 完整应用，派生作品必须同样开源 |
| CDCCMD | MIT | 工具，希望被自由集成 |
| CDCCLmc 启动器 | 开源（零侵权） | Minecraft 生态，避免法律风险 |
| PHP 图床 | 自建自用，不商业化 | 内部服务，不需要协议约束 |
| CDCAI 浏览器 | 自研 | 内置 WebView2，有微软组件约束 |

**GPL-3.0 用在 CDC 上的考虑**

CDC 是完整的数据生成器应用。用 GPL 能保证：

1. **派生作品必须开源**。别人改了 CDC 再发布，必须放源码。
2. **不能闭源商用**。防止有人拿它做付费版再掐死社区版。
3. **专利授权**。GPL-3.0 含明确的专利条款，比 GPL-2.0 更清晰。

代价是**不能链接闭源库**。CDC 的依赖全是静态编译的开源库，没有冲突。

**MIT 用在 CDCCMD 上的考虑**

CDCCMD 是「装命令」的小工具，价值在于被集成：

- 别人可以把它打进自己的安装包
- 可以改造成自己的版本
- 可以商用

MIT 只要求保留版权声明，没有任何传染性。这符合「工具应该自由流通」的定位。

**为什么不一刀切**

| 一刀切 GPL | 一刀切 MIT |
| --- | --- |
| 工具类项目没人敢集成 | 主程序被闭源fork，社区分裂 |

按性质分开，各取所需。

**协议承诺**

不承诺「永远免费」，但承诺：

- 真要调整收费或协议，一定提前在仓库里说明
- 不会悄悄改
- 已经发布出去的版本会一直能下载、能用

**红线**

- 破解版 / 增强版一律与官方切割，说明辨别方法
- 不在官方渠道分发任何违反协议的东西
- 第三方转载必须保留协议文件

**开源版与闭源版的关系**

| 版本 | 内容 | 协议 |
| --- | --- | --- |
| 闭源版 | 带云端能力（AI、账号、私聊） | GPL-3.0（源码公开但云端凭据剥离） |
| 开源版 | 纯本地，`DecodeCloud()` 返回空串 | GPL-3.0 |

两个版本功能主体相同，开源版少了云端依赖，多了可审计性。""",
    },
    {
        "id": "proj_018",
        "q": "如果我要在自己的项目里用 CDC 的某个技术方案，需要注意什么？",
        "a": """分三类，处理方式不同。

**第 1 类：技术思路（自由使用）**

这些是通用工程实践，不受协议约束：

| 方案 | 说明 |
| --- | --- |
| 单 exe + 内嵌前端 | 任何桌面应用都能用 |
| 多 base 兜底 + 先 EnsureDir | 通用路径处理 |
| 三色标记判环 | 教科书算法 |
| 按 token 对拍 | 通用测试思路 |
| 五档数据设计 | 通用造数据方法论 |
| 反悔贪心 | 标准算法 |

**第 2 类：代码（受协议约束）**

- **CDC 的代码**：GPL-3.0。你用了就必须同样 GPL 开源，且不能闭源分发。
- **CDCCMD 的代码**：MIT。保留版权声明即可，随便用。

判断标准：你是不是把它的代码**复制**进了自己的项目。是 → 受协议约束；只是看了思路自己写 → 不受约束。

**第 3 类：文档与文案（受版权约束）**

官网文案、技术文档、红线清单，这些是**文字作品**，默认保留所有权利。引用要注明出处：

```
参考：Code data creation 开发技术介绍
https://cdcgw.mjhcsp.xyz
```

**具体场景对照**

| 你想做的事 | 是否允许 | 条件 |
| --- | --- | --- |
| 学习 CDC 的架构 | ✅ | 无 |
| 在自己的项目里用「单 exe」思路 | ✅ | 无 |
| 复制 `ApiMakeTsDir` 函数 | ⚠️ | 你的项目必须 GPL-3.0 |
| 复制 CDCCMD 的 PATH 追加逻辑 | ✅ | 保留 MIT 声明 |
| 翻译官方文档发到自己博客 | ⚠️ | 注明出处与链接 |
| 把 CDC 打包成付费软件 | ❌ | 违反 GPL-3.0 |
| 改个名字闭源发布 | ❌ | 违反 GPL-3.0 |
| 用 CDC 生成数据用于自己的题目 | ✅ | 数据本身无版权争议 |

**最稳妥的做法**

1. **看 LICENSE 文件**，不要凭印象。
2. **只借思路不抄代码**，可以绕开大部分约束。
3. **必须抄代码时，先确认自己项目的协议能兼容**。
4. **有疑问直接问**：`www.mjhcsp.xyz/feedback.php`。

**一个常见误解**

「开源 = 随便用」是错的。开源是「在协议约束下自由使用」，不是「放弃所有权利」。GPL 的核心是「你必须同样开源」，MIT 的核心是「你随便用但别告我」。

**引用格式建议**

```markdown
本文部分思路参考 Code data creation 团队的技术文档：
- 团队官网：https://www.mjhcsp.xyz
- CDC 官网：https://cdcgw.mjhcsp.xyz
- 仓库：https://gitcode.com/starryfast
```""",
    },
]
