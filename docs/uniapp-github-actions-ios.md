# HBuilderX / uni-app 项目用 GitHub Actions 打包 iOS —— 标准路径

> 一条从「HBuilderX 可视化项目」到「手机上装好 App」的完整、可复现、零证书路径。
> 每一步都标注了**为什么**和**怎么验证**，避免踩坑后无从定位。

---

## 0. 先选路线（决定后面所有事）

| | 路线 A：云打包 | **路线 B：离线 SDK（本文）** |
|---|---|---|
| 产物 | DCloud 云服务器签名的 ipa | 本地 xcodebuild 产出的**未签名** ipa |
| 需要证书 | ✅ p12 + mobileprovision | ❌ **完全不需要** |
| 证书有效期 | 免费 Apple ID **7 天**（最多 3 台设备 / 3 个 App） | 无过期概念 |
| 安装方式 | 正常安装（每 7 天要重签） | **TrollStore**（伪签名，永久有效） |
| 成本 | 免费账号要反复折腾 | **零成本** |
| Mac | 云打包可在 Windows 发起 | **不需要 Mac**（CI 提供 macOS runner） |

**结论**：
- 有付费 Apple Developer 账号 → 路线 A 也能走，但必须用离线 SDK 的工程管理方式才适合 CI
- **没有付费账号 / 想永久安装 / 想自动构建 → 路线 B**（本文）

> DCloud 许可红线：uni-app 只能用 DCloud 官方的**云打包**或**离线 SDK**，
> 不能用第三方打包平台。路线 B 用的是官方离线 SDK，合规。

---

## 1. 全景图

```
 ① 项目 CLI 化          ② 申请 AppKey         ③ 准备离线 SDK
 HBuilderX 工程    →   dev.dcloud.net.cn  →  官方网盘下载
 (加 package.json)      各平台信息→创建Key      (无直链!)
      │                      │                       │
      │  npm run            │                       │ 脚本按 Podfile 裁剪
      │  build:app-plus     │                       │ 1727MB → 200MB
      ▼                      ▼                       ▼
 dist/build/app/        AppKey + BundleID      精简 SDK (Release asset)
      │                      │                       │
      └──────────────────────┴───────────────────────┘
                             ▼
              ④ 改造离线 SDK 工程（5 步脚本）
                             ▼
              ⑤ GitHub Actions (macos runner)
                 npm build → 改造 → pod install → xcodebuild → zip
                             ▼
              ⑥ Release 交付 unsigned.ipa
                             ▼
              ⑦ TrollStore 装机 → 永久有效
```

---

## 2. 判断你的项目类型

打开项目根目录：

| 有 `package.json` 且 `src/` 里有 `manifest.json` | **uni CLI 项目** → 跳过第 3 步 |
|---|---|
| 没有 `package.json`，`manifest.json` 在项目根 | **HBuilderX 可视化项目** → 走第 3 步 |

> 也可以直接看 `unpackage/` 目录：HBuilderX 可视化项目编译产物在
> `unpackage/dist/build/app-plus/`，CLI 项目在 `dist/build/app/`。

---

## 3. 步骤①：项目 CLI 化

**目标**：让 `npm run build:app-plus` 能编译出 app-plus 资源包，且**源码不搬目录**。

### 3.1 关键前提（先搞清，否则会白折腾）

uni-app CLI 编译器默认把 `src/` 当源码根：

```js
// @dcloudio/vite-plugin-uni/dist/cli/utils.js
process.env.UNI_INPUT_DIR = process.env.UNI_INPUT_DIR || path.resolve(process.cwd(), 'src');
```

⚠️ **这个环境变量必须在 `uni build` 启动前注入。**
写在 `vite.config.js` 里**无效** —— 编译器的 `initEnv` 在加载 vite 配置**之前**就执行了。
必须通过 npm scripts 注入：

```json
"build:app-plus": "cross-env UNI_INPUT_DIR=. VITE_ROOT_DIR=. uni build -p app"
```

- `UNI_INPUT_DIR=.` → 把项目根当源码根（适配 HBuilderX 可视化布局）
- `VITE_ROOT_DIR=.` → **必须同步设**，否则 vite 的 root 退到仓库根，`@/` 别名解析错位

### 3.2 需要的文件

**`package.json`**（Vue3）：

```json
{
  "name": "your-app",
  "private": true,
  "scripts": {
    "build:app-plus": "cross-env UNI_INPUT_DIR=. VITE_ROOT_DIR=. uni build -p app",
    "dev:h5": "cross-env UNI_INPUT_DIR=. VITE_ROOT_DIR=. uni"
  },
  "dependencies": {
    "@dcloudio/uni-app": "<编译器版本>",
    "@dcloudio/uni-app-plus": "<编译器版本>",
    "@dcloudio/uni-components": "<编译器版本>",
    "@dcloudio/uni-h5": "<编译器版本>",
    "vue": "^3.4.21"
  },
  "devDependencies": {
    "@dcloudio/uni-cli-shared": "<编译器版本>",
    "@dcloudio/vite-plugin-uni": "<编译器版本>",
    "cross-env": "^7.0.3",
    "vite": "5.2.8"
  }
}
```

**`vite.config.js`**：

```js
import path from 'path';
import { defineConfig } from 'vite';
import uni from '@dcloudio/vite-plugin-uni';

export default defineConfig({
  plugins: [uni()],
  resolve: {
    alias: { '@': path.resolve(__dirname, '.') },   // 匹配源码里的 @/xxx
  },
});
```

### 3.3 编译器版本怎么选

版本号规则：`3.0.0-<HBuilderX版本去点><日期><序号>`，例如
`3.0.0-5030420261029002` → HBuilderX **5.34**。

```bash
npm view @dcloudio/uni-app versions --json | tail -20
```

**编译器版本必须与离线 SDK 版本同代**（详见第 4 步）。

### 3.4 验证

```bash
npm install
npm run build:app-plus
```

必须出现 `编译器版本：5.xx（vue3）` + `DONE Build complete.`，产物在 `dist/build/app/`：

| 必查 | 期望 |
|---|---|
| `manifest.json` → `id` | 与 DCloud 后台的 appid 一致 |
| `manifest.json` → `plus.uni-app.compilerVersion` | 与 SDK 同代 |
| `app-service.js` / `app-config.js` / `app.css` | 存在 |
| 关键业务字符串 | 能在 `app-service.js` 里搜到（验证别名/分包正确） |

**对照法**：和 HBuilderX 原产物（`unpackage/dist/build/app-plus/`）逐项对比 `manifest.json`，
除 `compilerVersion` 外应基本一致。

---

## 4. 步骤②：申请 AppKey

### 4.1 入口（DCloud 改版后没有「离线打包」菜单）

```
https://dev.dcloud.net.cn/pages/app/list
  → 点你的应用名
  → 应用信息页 → 「各平台信息」Tab
  → 「新增」/「创建离线Key」
```

> 旁边的「离线打包Key管理」Tab 只是一句跳转提示，**真正的入口是「各平台信息」**。

填写时：
- **Bundle ID** = 最终 IPA 的 `CFBundleIdentifier`（必须完全一致）
- **版本**选「测试版」（Development）
- AppKey 不区分 debug/release

### 4.2 四处必须一致（不一致运行时报「未配置 AppKey 或配置错误」）

| # | 位置 | 值 |
|---|---|---|
| 1 | DCloud 后台 | appid + Bundle ID |
| 2 | `manifest.json` → `appid` | 与 #1 相同 |
| 3 | 离线工程 `control.xml` → `appid` | 与 #1 相同 |
| 4 | `Info.plist` → `CFBundleIdentifier` | 与 #1 的 Bundle ID 相同 |
| 5 | `Info.plist` → `dcloud_appkey` | #1 生成的 AppKey |

### 4.3 免费额度

- 每个账号 **前 20 个 AppID 免费**（私有仓库场景另算，见第 5 步）
- 每个 AppID **前 6 个离线打包 Key 免费**（同一配置重建不重复占用）
- 改包名或 SHA1 会占用新 Key 名额；删除不释放

---

## 5. 步骤③：准备离线 SDK

### 5.1 下载（官方只有网盘，无直链）

<https://nativesupport.dcloud.net.cn/AppDocs/download/ios.html>

解压后结构：

```
SDK/
├── HBuilder-Hello/          Xcode 工程（含 Podfile / .xcodeproj）
├── SDK/                     库文件 / 头文件 / 资源
├── Feature-iOS.xls          配置表
├── uniapp.podspec           ← Podfile 里 pod 'uniapp', :path => '..' 引用它
└── license.md               ← podspec 的 s.license 引用它
```

### 5.2 版本必须与编译器对齐

| | 说明 |
|---|---|
| 编译器 | npm 上的 `@dcloudio/*` 版本 |
| SDK | 官方发布版（`uniapp.podspec` 里的 `s.version` 是运行时版本） |

**编译器版本低于运行时版本是安全的**（框架向下兼容）；反过来（运行时旧、编译器新）才危险。

保险起见在 `manifest.json` 加：

```json
"app-plus": {
    "compatible": { "ignoreVersion": true }
}
```

运行时就不会弹版本不一致提示框。

### 5.3 精简 SDK（必做，否则 CI 上传/下载都是灾难）

官方 SDK **1.7 GB**，绝大部分是未启用模块的三方库（百度地图 228MB / IJK 播放器 194MB /
百度语音 175MB / 高德地图 108MB …）。这些在 Podfile 的 `uniapp_subspecs` 里全是注释掉的，
根本不会被链接。

**做法**：解析 Podfile 拿到启用的 subspec → 解析 `uniapp.podspec` 拿到这些 subspec 需要的
库 → 只拷这些。

⚠️ **解析 podspec 必须按「行 + 缩进」扫描 subspec 块**，不能用 `.*?\n\s*end` 正则：

```ruby
ss.vendored_libraries = lib.call(
  'liblibCache.a', 'liblibNavigator.a', ...    # ← 跨行！
)
```

行级正则会漏掉跨行的 `lib.call(...)`，结果 **Core 的 7 个库 + 4 个 framework 全丢**，
编译时才报缺符号。**`vendored_frameworks` 也必须一起解析。**

### 5.4 必须一起拷的文件（漏一个就构建失败）

| 文件 | 漏了会怎样 |
|---|---|
| `uniapp.podspec` | `[!] No podspec found for 'uniapp' in '..'` |
| `license.md` | podspec 校验失败 |
| `SDK/PrivacyInfo.xcprivacy` | Core subspec 的 resources 引用它 |

### 5.5 打包（Windows 上的坑）

⚠️ **PowerShell 的 `Compress-Archive` 不设置 UTF-8 文件名标志位 (bit 11)**，
带中文名的文件（如「uni-app本地Pod模块使用说明.md」）在 macOS/Linux 的 `unzip` 上乱码：

```
write error (disk full?).  Continue? (y/n/^C)
fchmod (file attributes) error: Bad file descriptor
warning: ... is probably truncated
```

**两个对策**（都做最保险）：
1. 精简时把非 ASCII 文件名重命名为 ASCII
2. 用 Python `zipfile` 打包（正确设置 bit 11）

---

## 6. 步骤④：改造离线 SDK 工程

固定 **5 步**：

| # | 做什么 | 目标位置 |
|---|---|---|
| 1 | App 资源拷入 | `HBuilder-Hello/HBuilder-Hello/Pandora/apps/<appid>/www/` |
| 2 | 改 appid | `HBuilder-Hello/HBuilder-Hello/control.xml` |
| 3 | 写 dcloud_appkey / 显示名 | `HBuilder-Hello/HBuilder-Hello/HBuilder-Hello-Info.plist` |
| 4 | 改 Bundle ID / 版本号 | `HBuilder-Hello.xcodeproj/project.pbxproj` |
| 5 | 填 AppIcon | `HBuilder-Hello/HBuilder/Images.xcassets/AppIcon.appiconset/` |

### 各步骤的坑

**① 资源目录层级**
5.38 是 `Pandora/apps/<appid>/www/`（**多一层 www**），老版本是 `Pandora/apps/<appid>/`。
从 SDK 自带的示例目录反推最可靠（pbxproj 里 `Pandora` 是 target 源码目录的相对引用）。

**② control.xml 有两份**
`SDK/control.xml` 是**模板**不要改；改 `HBuilder-Hello/HBuilder-Hello/control.xml`。
同时删掉 SDK 自带的示例 App 目录，否则运行时可能加载错资源。

**③ Info.plist 文件名**
5.38 叫 `HBuilder-Hello-Info.plist`，**不是** `Info.plist`。且里面
`CFBundleIdentifier` / `CFBundleShortVersionString` / `CFBundleVersion`
可能是 `$(PRODUCT_BUNDLE_IDENTIFIER)` 这类**变量引用** —— 这种情况保持变量形式，
只改 pbxproj 里的实际值。

**④ pbxproj**
改 `PRODUCT_BUNDLE_IDENTIFIER` / `MARKETING_VERSION` / `CURRENT_PROJECT_VERSION`。

**⑤ AppIcon（最容易漏）**
DCloud SDK 里 `AppIcon.appiconset` 是**空目录**，而 pbxproj 有
`ASSETCATALOG_COMPILER_APPICON_NAME = AppIcon`，导致：

```
error: None of the input catalogs contained a matching stickers icon set,
       app icon set, or icon stack named "AppIcon".
```

要自己写标准 `Contents.json`（18 个尺寸）并填图。uni-app 的
`unpackage/res/icons/` 尺寸命名是 `<边长>x<边长>.png`（20x20 / 58x58 / 167x167 …），
需要映射到 `icon-20@2x.png` 这类命名。

---

## 7. 步骤⑤：GitHub Actions

### 7.1 选 runner —— **最容易卡住的一环**

GitHub 官方 runner 标签（`docs.github.com` → Choose the runner for a job）：

| OS | 架构 | 标签 | 规格 |
|---|---|---|---|
| Linux | x64 | `ubuntu-latest` / `ubuntu-24.04` | 2 core / 8 GB |
| Windows | x64 | `windows-latest` | 2 core / 8 GB |
| macOS | **arm64 (M1)** | `macos-latest` / `macos-15` / `macos-26` | 3 core / 7 GB |
| macOS | **Intel x64** | `macos-15-intel` / **`macos-26-intel`** | 4 core / 14 GB |

**三个必须知道的官方事实**：

1. **公开 vs 私有仓库的计费差异**
   > 公开仓库：*「Use of the standard GitHub-hosted runners is **free and unlimited**」*
   > 私有仓库：*「these runners **draw from your GitHub account's included compute usage**」*

   GitHub Free = $12/月；macOS $0.062/min（Linux 的 10 倍）≈ 193 分钟。
   **账户没有付款方式时，用量用完就 block** —— macOS job 表现为**无限 queued**。

2. **镜像退役**
   `macos-14` / `macos-13` 已退役 → job 被直接 `cancelled`（不是 failed）。
   永远 queued 也是退役标签的表现。

3. **macOS arm64 容量紧张**
   官方 annotation：*「Due to capacity constraints, jobs targeting macOS **arm64**
   runners may experience longer queue times」*
   且 macOS **不享受 multi-cloud 调度**（只有 Linux 有）。

**推荐**：
- 仓库是 **public** → 用 `macos-26-intel`（避开 arm64 池、独立容量、规格更高）
- SDK 要求 Xcode 26.0+ → `macos-26-intel` 自带 macOS 26.6.1 + Xcode 26.6 + CocoaPods 1.17.0
- 私有仓库 → 除非加付款方式，否则 macOS 基本跑不动 → **把 iOS 构建放到独立的 public 仓库**

### 7.2 流水线

```yaml
name: Build iOS IPA (unsigned, TrollStore)

on:
  workflow_dispatch:
  push:
    paths: ['app/**', '.github/workflows/ios-ipa.yml']

permissions:
  contents: write          # 需要发布 Release asset，缺了会 403

concurrency:
  group: ios-ipa-${{ github.run_id }}   # 用 run_id，避免互相取消
  cancel-in-progress: false

env:
  SDK_RELEASE_TAG: 'offline-sdk-ios-5.38'
  SDK_ASSET_NAME: 'HBuilder-Hello-iOS-5.38-slim.zip'
  UNI_APPID: '__UNI__XXXXXXX'
  APP_NAME: 'YourApp'
  APP_VERSION: '1.0.0'
  APP_BUILD: '100'

jobs:
  build:
    runs-on: macos-26-intel
    timeout-minutes: 45
    steps:
      - uses: actions/checkout@v4

      - name: Resolve parameters
        id: params
        env:
          IN_BUNDLE: ${{ inputs.bundle_id }}
          VAR_BUNDLE: ${{ vars.BUNDLE_ID }}
          SECRET_APPKEY: ${{ secrets.DCLOUD_APPKEY }}
        run: |
          BUNDLE="${IN_BUNDLE:-$VAR_BUNDLE}"
          APPKEY="${SECRET_APPKEY}"
          [ -n "$BUNDLE" ] && [ -n "$APPKEY" ] || { echo "::error::缺 BUNDLE_ID / DCLOUD_APPKEY"; exit 1; }
          echo "bundle_id=$BUNDLE" >> "$GITHUB_OUTPUT"
          echo "app_key=$APPKEY" >> "$GITHUB_OUTPUT"

      - name: Download iOS offline SDK        # ① 拉 SDK（存 Release）
        env: { GH_TOKEN: ${{ github.token }} }
        run: |
          set -euo pipefail
          mkdir -p "$HOME/offline-sdk"
          gh release download "$SDK_RELEASE_TAG" --repo "$GITHUB_REPOSITORY" \
            --pattern "$SDK_ASSET_NAME" --dir "$HOME/offline-sdk" --clobber
          unzip -q "$HOME/offline-sdk/$SDK_ASSET_NAME" -d "$HOME/offline-sdk/extracted"

      - name: Setup Node.js                   # ② 编译 uni-app 资源
        uses: actions/setup-node@v4
        with:
          node-version: '20'
          cache: 'npm'
          cache-dependency-path: app/package-lock.json   # ← lock 必须提交！

      - name: Install dependencies
        working-directory: app
        run: npm ci --no-audit --no-fund || npm install --no-audit --no-fund

      - name: Build app-plus resources
        working-directory: app
        run: |
          set -euo pipefail
          npm run build:app-plus
          test -f dist/build/app/app-service.js
          test -f dist/build/app/manifest.json

      - name: Prepare offline SDK project     # ③ 改造工程
        working-directory: app
        env:
          BUNDLE_ID: ${{ steps.params.outputs.bundle_id }}
          APP_KEY: ${{ steps.params.outputs.app_key }}
        run: |
          python3 scripts/prepare_offline_sdk.py \
            --sdk "$HOME/offline-sdk/extracted" \
            --appid "$UNI_APPID" --appkey "$APP_KEY" \
            --bundle "$BUNDLE_ID" --name "$APP_NAME" \
            --version "$APP_VERSION" --build "$APP_BUILD" \
            --resources "dist/build/app" \
            --icons "$GITHUB_WORKSPACE/app/res-icons" \
            --out "$GITHUB_WORKSPACE/build/ios-app"

      - name: pod install                     # ④ CocoaPods
        working-directory: build/ios-app/HBuilder-Hello
        run: |
          set -euo pipefail
          test -f ../uniapp.podspec || { echo "::error::缺 uniapp.podspec"; exit 1; }
          pod install
          test -d HBuilder-Hello.xcworkspace

      - name: Build with xcodebuild (unsigned) # ⑤ 编译（无签名）
        working-directory: build/ios-app/HBuilder-Hello
        run: |
          set -euo pipefail
          xcodebuild -workspace HBuilder-Hello.xcworkspace -scheme HBuilder \
            -configuration Release -sdk iphoneos -destination 'generic/platform=iOS' \
            -derivedDataPath "$GITHUB_WORKSPACE/build/DerivedData" \
            CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" build

      - name: Package unsigned IPA            # ⑥ 打包
        run: |
          set -euo pipefail
          APP_DIR=$(find "$GITHUB_WORKSPACE/build/DerivedData/Build/Products/Release-iphoneos" -maxdepth 1 -name '*.app' -type d | head -1)
          mkdir -p "$GITHUB_WORKSPACE/build/stage/Payload"
          cp -R "$APP_DIR" "$GITHUB_WORKSPACE/build/stage/Payload/"
          cd "$GITHUB_WORKSPACE/build/stage"
          zip -qry "$GITHUB_WORKSPACE/build/app-unsigned.ipa" Payload

      - name: Upload IPA to Release           # ⑦ 交付
        env: { GH_TOKEN: ${{ github.token }} }
        run: |
          set -euo pipefail
          gh release upload latest-ipa "$GITHUB_WORKSPACE/build/app-unsigned.ipa" --clobber || \
          gh release create latest-ipa "$GITHUB_WORKSPACE/build/app-unsigned.ipa" --title "unsigned IPA"
```

### 7.3 仓库变量 / Secret

**Settings → Secrets and variables → Actions**

| 名称 | 类型 | 说明 |
|---|---|---|
| `BUNDLE_ID` | variable | 与 AppKey 申请时的 Bundle ID 一致 |
| `DCLOUD_APPKEY` | **secret** | AppKey（不要放 variable，那是明文可见） |

---

## 8. 步骤⑥：交付

**优先用 Release，不要只用 Actions artifact**：
- artifact 有账户级存储/egress 限制，下载可能 `503 Egress is over the account limit`
- Release 是永久的、浏览器直接下载、还能写说明

建议固定 tag（如 `latest-ipa`）+ `--clobber` 覆盖。

---

## 9. 步骤⑦：装机（TrollStore）

TrollStore 支持 **iOS 14.0b2 – 16.6.1**（16.7 RC / 17.0 另算）。
Dopamine 越狱（rootless）覆盖 iOS 15.0–16.5.1，A14/A15 机型适用。

1. **装 TrollStore**
   - Sileo 加源 `https://havoc.app` → 搜 `TrollStore Helper` → 安装 → 选一个系统 App 装 TrollStore
   - 或 <https://github.com/alfiecg24/TrollInstallerX/releases> 的 IPA，用 Sideloadly / ESign 侧载
2. **装你的 App**：IPA 传到手机 →「文件」App 点击 → TrollStore → Install
3. 完成后**永久有效**：伪签名不经过 Apple，不占「3 个 App / 7 天」限制

> TrollStore 需要设备处于**已越狱**或**有 TrollStore 漏洞利用**的状态。
> iOS 16.2 + Dopamine 越狱 → 直接满足。

---

## 10. 日常维护：同步脚本

源码在私有仓库、构建在公开仓库时，用一个脚本单向同步：

```powershell
pwsh -File scripts/sync-ios-build.ps1 -Trigger   # 同步 + 触发构建
pwsh -File scripts/sync-ios-build.ps1 -NoPush    # 只同步检查差异
```

⚠️ 脚本里**必须包含 `package-lock.json`**，否则 `git add -A` 会把它删掉，
CI 的 `setup-node(cache: npm)` 随即失败。

---

## 11. 故障速查表

| 现象 | 原因 | 解法 |
|---|---|---|
| job 秒 `cancelled`，0 step | runner 标签已退役（`macos-14`/`macos-13`） | 换 `macos-26-intel` |
| job 无限 queued，15 分钟后被取消 | macOS **arm64** 池容量紧张 | 换 `macos-26-intel` |
| job 无限 queued（私有仓库） | 无付款方式 → included usage 用完 | 改公开仓库 / 加付款方式 |
| `No podspec found for 'uniapp'` | 漏拷 `uniapp.podspec` | 补拷 |
| `project.xcworkspace does not exist` | CocoaPods 生成的是 `HBuilder-Hello.xcworkspace` | 改 workspace 名 |
| `pod install` 卡 5+ 分钟 | Podfile 用 git 源要 clone 整个 Specs | 换 `source 'https://cdn.cocoapods.org/'` + 去掉 `--repo-update` |
| `write error (disk full?)` / `is probably truncated` | zip 没设 UTF-8 标志位，中文名乱码 | Python `zipfile` 打包 + 文件名净化 |
| `None of the input catalogs contained ... AppIcon` | SDK 里 `AppIcon.appiconset` 是空目录 | 写 Contents.json + 填图标 |
| `unable to cache dependencies` | `package-lock.json` 未提交 | 提交 lock |
| `HTTP 403` (release create) | GITHUB_TOKEN 无权限 | 加 `permissions: contents: write` |
| `mapping values are not allowed here` | YAML 里多行文本含 `: ` | 改单行或用块标量 |
| artifact 下载 `503 Egress is over the account limit` | artifact 存储/egress 限制 | 改用 Release 交付 |
| 运行时弹「版本不一致」 | 编译器与 SDK 不同代 | 对齐版本 + `compatible.ignoreVersion=true` |
| 运行时弹「未配置 AppKey」 | appid / Bundle ID / AppKey 三处不一致 | 见第 4.2 节 |
| `Undefined symbols` | podspec 解析漏了跨行 `lib.call` | 改行+缩进扫描，并解析 `vendored_frameworks` |

---

## 12. 一页纸检查清单

**项目侧**
- [ ] `package.json` 存在，`build:app-plus` 用 `cross-env UNI_INPUT_DIR=. VITE_ROOT_DIR=.`
- [ ] `vite.config.js` 有 `resolve.alias['@']` 指向源码根
- [ ] `package-lock.json` 已提交（不在 .gitignore 里）
- [ ] `manifest.json` 有 `app-plus.compatible.ignoreVersion = true`
- [ ] `npm run build:app-plus` 本地成功，产物在 `dist/build/app/`

**DCloud 侧**
- [ ] 应用已创建，`appid` 与 `manifest.json` 一致
- [ ] 「各平台信息」里已配置 iOS Bundle ID
- [ ] 已点「创建离线Key」，拿到 AppKey

**SDK 侧**
- [ ] SDK 版本与编译器同代
- [ ] 已精简（按 Podfile），根目录含 `uniapp.podspec` / `license.md`
- [ ] `SDK/PrivacyInfo.xcprivacy` 已带
- [ ] 打包用 Python zipfile（UTF-8 标志位正确）
- [ ] 已上传到 Release，CI 能 `gh release download`

**CI 侧**
- [ ] `runs-on: macos-26-intel`
- [ ] `permissions: contents: write`
- [ ] `cache-dependency-path` 指向存在的 lock 文件
- [ ] workspace 名 = CocoaPods 实际生成的
- [ ] `CODE_SIGNING_ALLOWED=NO`
- [ ] 仓库变量 `BUNDLE_ID` + secret `DCLOUD_APPKEY` 已配

**产物侧**
- [ ] IPA 里 `Pandora/apps/<appid>/www/` 资源齐全
- [ ] `Info.plist` 的 `dcloud_appkey` / `CFBundleIdentifier` 正确
- [ ] `Assets.car` 存在（图标已编译进去）
- [ ] Release 上能下载到 `.ipa`
