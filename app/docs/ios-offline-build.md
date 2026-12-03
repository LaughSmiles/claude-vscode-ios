# iOS 离线打包 → GitHub Actions → TrollStore 安装

> 目标：Windows 开发 + 越狱 iPhone 12 mini (iOS 16.2) + **无付费 Apple 开发者账号**
> 产出**未签名 IPA**，用 [TrollStore](https://github.com/opa334/TrollStore) 安装
> → **零证书、零成本、永久有效**。

---

## 0. 最终架构

```
本仓库（私有）                          公开仓库 LaughSmiles/claude-vscode-ios
patches/mobile-bridge/uniapp/     ──►   app/                     ← scripts/sync-ios-build.ps1 同步
  ├─ package.json  (CLI 化)              ├─ manifest.json
  ├─ vite.config.js                      ├─ pages/  common/
  ├─ scripts/                            ├─ scripts/
  │   ├─ slim_offline_sdk.py             ├─ res-icons/
  │   ├─ prepare_offline_sdk.py          └─ docs/
  │   ├─ repack_zip.py                        │
  │   └─ upload_offline_sdk.sh               ▼
  └─ unpackage/res/icons/            GitHub Actions (macos-26-intel)
                                            │
                                            ▼
                                     Release: offline-sdk-ios-5.38  (SDK 5.38 精简版 69MB)
                                            │
                                            ▼
                                     xcodebuild CODE_SIGNING_ALLOWED=NO
                                            │
                                            ▼
                                     Release: latest-ipa → Claude_VSCode-unsigned.ipa (10.5MB)
                                            │
                                            ▼
                                     TrollStore 装机 → 永久有效
```

**为什么拆成两个仓库**（关键决策，实测得出）：

| | 私有仓库 | 公开仓库 |
|---|---|---|
| 标准 runner | **从 $12/月额度扣**，无付款方式时 **macOS job 无限 queued** | **免费且不限量**（GitHub 官方文档明确） |
| 实测 | `macos-26` 排队 15 分钟被取消 | 同一标签 30 秒跑完 |

> 官方文档原文：
> *「Use of the standard GitHub-hosted runners is **free and unlimited on public repositories**.」*
> *「For private repositories, these runners **draw from your GitHub account's included compute usage**」*

主仓库的补丁集合、evidence、个人笔记保持私有；只有要打包成 App 的 uni-app 源码进公开仓库
（这部分本来就要分发给用户）。

---

## 1. 前置条件（已完成）

| 项 | 状态 |
|---|---|
| DCloud 应用 | `uniapp` / **`__UNI__BA9311F`**（与项目 manifest.json 一致） |
| iOS 包名 | **`com.claudecode.vscode`** |
| iOS AppKey | **`3bc79b944e6c5eedcd089a6309d9feab`**（在 `各平台信息 → 创建离线Key` 生成） |
| 离线 SDK | 5.38，官方网盘下载 → 精简版 69MB 存 Release |
| 仓库变量 | `BUNDLE_ID`（variable）、`DCLOUD_APPKEY`（secret） |

**AppKey 的正确入口**（DCloud 改版后容易找错）：

```
https://dev.dcloud.net.cn/pages/app/list
  → 点应用名 → 应用信息页 → 「各平台信息」Tab
  → iOS App / 测试版 / com.claudecode.vscode → 「创建离线Key」
```
（「离线打包Key管理」Tab 只是一句跳转提示，实际入口在「各平台信息」。）

---

## 2. 日常使用

```powershell
# 改完 uni-app 代码后：同步到公开构建仓库并触发打包
pwsh -File scripts/sync-ios-build.ps1 -Trigger
```

也可以在 <https://github.com/LaughSmiles/claude-vscode-ios/actions> 手动触发
**Build iOS IPA (unsigned, TrollStore)**。

**取产物**：<https://github.com/LaughSmiles/claude-vscode-ios/releases/tag/latest-ipa>
→ `Claude_VSCode-unsigned.ipa`（约 10.5 MB）

---

## 3. 安装到 iPhone（TrollStore）

环境：iPhone 12 mini / iOS 16.2 / **Dopamine 越狱** → TrollStore 支持区间
（iOS 14.0b2 – 16.6.1），完全适用。

1. **装 TrollStore**
   - Sileo → 添加源 `https://havoc.app` → 搜 `TrollStore Helper` → 安装 → 用它给一个系统 App 装 TrollStore
   - 或：<https://github.com/alfiecg24/TrollInstallerX/releases> 下载 IPA，用 Sideloadly / ESign 装
2. **装你的 App**：把 `Claude_VSCode-unsigned.ipa` 传到手机 → 「文件」App 点击 → TrollStore → **Install**
3. 装完桌面出现 **Claude VSCode**，**永久有效**（伪签名，不经过 Apple，不占 3 应用限制，不受 7 天证书约束）

---

## 4. 本地开发（不需要 Mac）

```bash
cd patches/mobile-bridge/uniapp
npm install
npm run dev:h5          # 浏览器调试
npm run build:app-plus  # → dist/build/app/
```

**HBuilderX GUI 仍可用**：直接打开 `patches/mobile-bridge/uniapp/` 即可，
HBuilderX 会识别为 CLI 项目并调用项目下的编译器。两条路共用同一份源码。

### CLI 化改造要点

原项目是 **HBuilderX 可视化模式**（源码在 `uniapp/` 根部，无 `package.json`）。
改造后两条路并存、源码零搬迁：

| 文件 | 作用 |
|---|---|
| `uniapp/package.json` | 依赖 + scripts，`UNI_INPUT_DIR=.` 让编译器把 `uniapp/` 当源码根 |
| `uniapp/vite.config.js` | `resolve.alias['@']` 指向项目根（匹配 `import ... from '@/common/bridge-url.js'`） |

> ⚠️ **`UNI_INPUT_DIR` 写在 `vite.config.js` 里无效** —— 编译器
> `@dcloudio/vite-plugin-uni/dist/cli/utils.js` 的 `initEnv` 在加载 vite 配置**之前**执行，
> 读的是**环境变量**，必须由 npm scripts 用 `cross-env` 注入。
> `VITE_ROOT_DIR` 也要同步设，否则 vite 的 root 会退到仓库根、`@/` 别名解析错位。

**产物目录名不同**：CLI → `dist/build/app/`，HBuilderX → `unpackage/dist/build/app-plus/`。

---

## 5. 踩坑记录（全部实测得出）

### 5.1 runner 镜像

- `macos-14` / `macos-13` **已被 GitHub 退役** → job 会被直接 `cancelled`
- `macos-26` / `macos-latest` 是 **arm64 (M1)**，官方 annotation 明确提示：
  > *「Due to capacity constraints, jobs targeting macOS **arm64** runners may experience longer queue times」*
- ✅ **用 `macos-26-intel`**（x64，4 核 / 14GB）—— 独立容量池，实测秒调度
- Intel 镜像自带 **macOS 26.6.1 + Xcode 26.6 + CocoaPods 1.17.0**，满足 SDK 5.38 的 Xcode 26.0+ 要求
- SDK 的 35 个库/framework 全是 **arm64 + x86_64 fat binary**，Intel runner 可正常链接

### 5.2 CocoaPods

| 坑 | 解法 |
|---|---|
| Podfile 用 git 源 `github.com/CocoaPods/Specs.git` → 要 clone 整个仓库，卡 5+ 分钟 | slim 脚本里换成 `source 'https://cdn.cocoapods.org/'` |
| `pod install --repo-update` 拖慢 | 去掉；CDN 源不需要 |
| workspace 名不是 `project.xcworkspace` | CocoaPods 依 `project 'HBuilder-Hello.xcodeproj'` 生成 **`HBuilder-Hello.xcworkspace`** |

### 5.3 离线 SDK 精简脚本（`slim_offline_sdk.py`）

官方 SDK 5.38 解压 **1727 MB**，绝大多数是未启用模块的三方库（百度地图 228MB /
IJK 播放器 194MB / 百度语音 175MB …）。脚本按 Podfile 的 `uniapp_subspecs` 只保留
实际链接的库 → **203 MB**（zip 69MB）。

**解析 podspec 必须按行+缩进扫描**，不能用 `.*?\n\s*end` 正则 —— 因为：

```ruby
ss.vendored_libraries = lib.call(
  'liblibCache.a', 'liblibNavigator.a', ...    # 跨行！
)
```

行级正则会漏掉跨行的 `lib.call(...)`，导致 **Core 的 7 个库 + 4 个 framework 全丢**。
另外 `vendored_frameworks` 也必须一起解析。

**还必须拷贝这些根目录文件**（漏一个就构建失败）：

| 文件 | 漏了会怎样 |
|---|---|
| `uniapp.podspec` | `pod install` 报 `[!] No podspec found for 'uniapp' in '..'` |
| `license.md` | podspec 里 `s.license = { :file => 'license.md' }` |
| `SDK/PrivacyInfo.xcprivacy` | Core subspec 的 resources 引用它 |

### 5.4 打包编码（Windows 上踩的坑）

Windows PowerShell 的 `Compress-Archive` **不设置 UTF-8 文件名标志位 (bit 11)**，
SDK 里带中文名的文件（如「uni-app本地Pod模块使用说明.md」）在 macOS 的 `unzip` 上乱码：

```
write error (disk full?).  Continue? (y/n/^C)
fchmod (file attributes) error: Bad file descriptor
warning: ... is probably truncated
```

**两个对策**（都做了）：
1. `slim_offline_sdk.py` 把非 ASCII 文件名重命名为 ASCII
2. `repack_zip.py` 用 Python `zipfile` 打包（正确设置 bit 11）

### 5.5 AppIcon

DCloud SDK 里 `HBuilder/Images.xcassets/AppIcon.appiconset` 是**空目录**，
而 pbxproj 里 `ASSETCATALOG_COMPILER_APPICON_NAME = AppIcon`，导致：

```
error: None of the input catalogs contained a matching stickers icon set,
       app icon set, or icon stack named "AppIcon".
```

`prepare_offline_sdk.py` 会写标准的 `Contents.json` 并按 18 个尺寸填入图标。

### 5.6 其它

| 坑 | 解法 |
|---|---|
| `setup-node` 的 `cache: 'npm'` 需要 `package-lock.json` | **提交** lock 文件（`.gitignore` 里不要忽略它） |
| `gh release create` 报 403 | workflow 顶层加 `permissions: contents: write` |
| YAML 里多行文本含 `: ` | 报 `mapping values are not allowed here` → 改成单行，或用块标量 |
| Actions artifact 下载 503 | `Egress is over the account limit` → 改用 Release 交付（不限 artifact 存储） |

---

## 6. 版本约束

| 项 | 版本 | 说明 |
|---|---|---|
| uni-app 编译器 | **5.34**（npm `3.0.0-5030420261029002`） | npm 上没有 `5023` 段 |
| iOS 离线 SDK | **5.38**（运行时 5.36.0） | `uniapp.podspec` 的 `s.version` |
| Xcode | **26.6**（`macos-26-intel` runner） | SDK 要求 26.0+ |

编译器版本**低于**运行时版本属安全方向（框架向下兼容）；且 `manifest.json` 已设
`app-plus.compatible.ignoreVersion = true`，运行时不会弹版本不一致提示框。

**HBuilderX 本地版本 5.23 的处理**：npm 上从未发布 `5023` 段（5.20 → 5.30 跳空），
离线 SDK 正式版也只有 5.34。CI 统一用 5.34 编译器 + 5.38 SDK，同代兼容。

---

## 7. 参考

- uni-app CLI 快速上手：<https://uniapp.dcloud.net.cn/quickstart-cli.html>
- iOS 离线 SDK 下载：<https://nativesupport.dcloud.net.cn/AppDocs/download/ios.html>
- iOS 原生工程配置：<https://nativesupport.dcloud.net.cn/AppDocs/usesdk/ios>
- iOS 导入 App 资源：<https://nativesupport.dcloud.net.cn/AppDocs/importfeproject/ios>
- 申请 AppKey：<https://nativesupport.dcloud.net.cn/AppDocs/usesdk/appkey.html>
- GitHub runner 规格（公开/私有仓库）：<https://docs.github.com/en/actions/how-tos/write-workflows/choose-where-workflows-run/choose-the-runner-for-a-job>
- GitHub Actions 计费：<https://docs.github.com/en/billing/concepts/product-billing/github-actions>
- TrollStore：<https://github.com/opa334/TrollStore>
- TrollInstallerX：<https://github.com/alfiecg24/TrollInstallerX>
