# iOS 离线打包 → GitHub Actions → TrollStore 安装

> 目标：Windows 开发 + 越狱 iPhone 12 mini (iOS 16.2) + 无付费 Apple 开发者账号
> 产出**未签名 IPA**，用 TrollStore 安装，**永久有效**、**零证书**、**零成本**。

---

## 0. 这条链路解决了什么

| 传统路线的痛点 | 本方案 |
|---|---|
| HBuilderX 云打包必须上传 p12 + mobileprovision | **完全不需要证书**（`CODE_SIGNING_ALLOWED=NO`） |
| 免费 Apple ID 的证书 7 天过期，要反复重签 | **无过期概念**，装完就一直在 |
| AppUploader 等工具只有 7 天免费试用 | **完全免费**（GitHub 公开仓库的 macOS runner 免费无限） |
| iOS 安心打包是 macOS 独占 | CI 用 macOS runner，Windows 本机只负责写代码 |
| 需要 Mac | **不需要**，CI 提供 macOS 环境 |

**许可合规**：DCloud 官方原文 —— 「可以且仅可以使用 DCloud 官方提供的云打包或离线 sdk 打包 SDK」。
本方案用的是**官方 iOS 离线 SDK**，合规。

---

## 1. 架构

```
patches/mobile-bridge/uniapp/          你的 uni-app Vue3 源码（HBuilderX 项目）
   ├─ package.json                     ← CLI 化新增
   ├─ vite.config.js                   ← CLI 化新增
   └─ scripts/
        ├─ prepare_offline_sdk.py      改造离线 SDK 工程
        └─ upload_offline_sdk.sh       一次性上传 SDK 到 Release
                    │
                    ▼
        GitHub Actions (macos-14)
          ① npm ci && npm run build:app-plus
             → dist/build/app/  （app-plus 资源）
          ② 从 GitHub Release 拉 iOS 离线 SDK 5.34
          ③ prepare_offline_sdk.py
             → 资源拷进 Pandora/apps/__UNI__BA9311F/
             → control.xml appid
             → Info.plist  dcloud_appkey / Bundle ID / 显示名 / 版本
             → project.pbxproj 同步
          ④ xcodebuild CODE_SIGNING_ALLOWED=NO
             → 未签名 .app
          ⑤ zip 成 Payload/ → xxx-unsigned.ipa
          ⑥ upload-artifact
                    │
                    ▼
        iPhone (TrollStore) → 打开 IPA → 安装 → 永久有效
```

---

## 2. 已完成的 CLI 化改造（已本地实测通过）

原项目是 **HBuilderX 可视化模式**（源码在 `uniapp/` 根部，无 `package.json`）。
改造后**两条路并存，源码零搬迁**：

| 文件 | 作用 |
|---|---|
| `uniapp/package.json` | 依赖 + scripts，`UNI_INPUT_DIR=.` 让编译器把 `uniapp/` 当源码根 |
| `uniapp/vite.config.js` | `resolve.alias['@']` 指向项目根，匹配源码里的 `@/common/bridge-url.js` |
| `uniapp/.gitignore` 追加 | 忽略 `node_modules/`、`dist/`、`package-lock.json` |

### 为什么用 `UNI_INPUT_DIR` 而不是搬进 `src/`

uni-app CLI 默认把 `src/` 当源码根：

```js
// @dcloudio/vite-plugin-uni/dist/cli/utils.js
process.env.UNI_INPUT_DIR = process.env.UNI_INPUT_DIR || path.resolve(process.cwd(), 'src');
```

它读的是**环境变量**，必须在 `uni build` 启动前注入 —— 所以写在 `vite.config.js` 里**无效**
（编译器在加载 vite 配置之前就执行了 `initEnv`）。正确做法是用 `cross-env` 在 npm scripts 里注入：

```json
"build:app-plus": "cross-env UNI_INPUT_DIR=. VITE_ROOT_DIR=. uni build -p app"
```

`VITE_ROOT_DIR` 也要同步，否则 vite 的 root 会退到仓库根，`@/` 别名解析错位。

### 实测结果

```
> uni build -p app
编译器版本：5.34（vue3）
DONE  Build complete.
```

| 校验项 | 结果 |
|---|---|
| appid | `__UNI__BA9311F` ✅ 与源码一致 |
| compilerVersion | `5.34` ✅ 与离线 SDK 正式版一致 |
| name / version | `Claude VSCode` / `1.0.0` / `100` ✅ |
| permissions | `Barcode, UniNView` ✅ |
| deploymentTarget | `13.0` ✅ |
| `app-service.js` 业务逻辑 | 与 HBuilderX 原产物逐条对照一致 ✅ |

> ⚠️ **产物目录名不同**：CLI 输出在 `dist/build/app/`，HBuilderX 输出在 `unpackage/dist/build/app-plus/`。
> 两者内容结构完全一致，CI 脚本已按 `dist/build/app` 取。

### 版本对齐说明

你本机 HBuilderX 是 **5.23**（编译器 `compilerVersion: 5.23`），但 npm 上没有 `5023` 这个版本串
（正式版 5.20 → 5.30，5.23 从未发到 npm），离线 SDK 正式版只有 **5.34**。

**统一到 5.34**：编译器用 `3.0.0-5030420261029002`（对应 HBuilderX 5.30/5.34 系），
离线 SDK 用 5.34 —— 同代兼容，且 CI 编译器自报就是 `5.34（vue3）`。

---

## 3. 一次性准备（只需做一次，约 20 分钟）

### 3.1 申请 DCloud 离线 AppKey

1. 打开 <https://dev.dcloud.net.cn/> → 登录（免费 DCloud 账号即可）
2. 进入 **应用中心 → 离线打包 → iOS**
3. 新建应用，填 Bundle ID（要和最终 IPA 的 Bundle ID **完全一致**）
4. 获得 **AppKey**（一串字符）

> 注意：这里的 Bundle ID 要和下面 3.3 填的一致，否则运行时提示 appkey 错误。

### 3.2 下载并上传 iOS 离线 SDK

官方下载页：<https://nativesupport.dcloud.net.cn/AppDocs/download/ios.html>

- **正式版 5.34（2026-10-29）**
  - 和彩云：<https://yun.139.com/shareweb/#/w/i/2yA8ygNYm8tjn>
  - 百度网盘（提取码 `a6sb`）：<https://pan.baidu.com/s/1B5bLwMcEQ3P6LRSgl4tQ3g?pwd=a6sb>

解压后应得到：

```
HBuilder-Hello-iOS-5.34/
├── HBuilder-Hello/     ← Xcode 工程
├── SDK/                ← 库文件、资源
└── Feature-iOS.xls     ← 配置表
```

**把它传到 GitHub Release**（因为官方只有网盘，CI 无法自动下载）：

```bash
# 在仓库根目录
gh auth login
gh release create offline-sdk-ios-5.34 \
  "HBuilder-Hello-iOS-5.34.zip#HBuilder-Hello-iOS-5.34.zip" \
  --title "DCloud iOS 离线 SDK 5.34" \
  --notes "官方网盘分发，转存以便 CI 自动拉取"

# 或者用打包脚本（会自动 zip HBuilder-Hello/ + SDK/ 并上传）
bash patches/mobile-bridge/uniapp/scripts/upload_offline_sdk.sh /path/to/HBuilder-Hello-iOS-5.34
```

> ZIP 里的顶层结构必须是 `HBuilder-Hello/` 和 `SDK/`，CI 会校验。

### 3.3 配置仓库变量

**Settings → Secrets and variables → Actions → Variables** 添加两个：

| 名称 | 值 | 例 |
|---|---|---|
| `BUNDLE_ID` | 你的 Bundle ID | `com.laughsmiles.claudevscode` |
| `DCLOUD_APPKEY` | 3.1 申请的 AppKey | `a1b2c3d4e5f6...` |

---

## 4. 触发构建

**Actions → Build iOS IPA (unsigned, TrollStore) → Run workflow**

也可以在 workflow 输入框直接填（覆盖变量）：

- `bundle_id`
- `app_key`

产物在 **Artifacts → ios-unsigned-ipa → `Claude_VSCode-unsigned.ipa`**。

---

## 5. 安装到 iPhone（TrollStore）

你的环境：iPhone 12 mini / iOS 16.2 / **Dopamine 越狱** → TrollStore 官方支持区间
（iOS 14.0b2 – 16.6.1），完全适用。

### 5.1 装 TrollStore（若已有则跳过）

**方式 A：Sileo 装（最简单）**

1. Sileo → 添加软件源 → `https://havoc.app` → 添加
2. 刷新源 → 搜索 **TrollStore Helper** → 安装
3. 打开 TrollStore Helper → 选择一个系统 App（如 Safari）→ Install
4. 设备注销（respring）→ 桌面出现 TrollStore

**方式 B：TrollInstallerX（不需要额外源）**

1. 下载 <https://github.com/alfiecg24/TrollInstallerX/releases> 的 `TrollInstallerX.ipa`
2. 用 Sideloadly / ESign 装到手机
3. 打开 → 选择 TrollStore Helper → Install

### 5.2 装你的 App

1. 把 `Claude_VSCode-unsigned.ipa` 传到手机（AirDrop / 微信 / Safari 下载）
2. 在**文件 App** 里点击这个 IPA
3. 弹出 **TrollStore** → **Install**
4. 等待完成，桌面出现 **Claude VSCode**

> TrollStore 使用 iOS 的 AMFI/CoreTrust 签名漏洞做伪签名，**不经过 Apple 签名校验**，
> 所以未签名的 IPA 也能装，而且**永久有效**、不占 3 应用限制、7 天过期与它无关。

### 5.3 验证

打开 App →「扫 码 连 接」→ 扫电脑端 VSCode 设置面板「手机桥」标签的二维码 → 应能连上。

---

## 6. 本地开发（不依赖 CI）

```bash
cd patches/mobile-bridge/uniapp

npm install                 # 首次
npm run dev:h5              # 浏览器调试（最快）
npm run dev:app             # 到手机运行（需 HBuilderX 或自定义基座）
npm run build:app-plus      # 产出 dist/build/app/
```

**HBuilderX GUI 仍可用**：直接打开 `patches/mobile-bridge/uniapp/` 目录即可，
HBuilderX 会识别为 CLI 项目并调用项目下的编译器。两种方式共用同一份源码。

---

## 7. 常见问题

### 启动时弹「版本不一致」

编译器版本与离线 SDK 版本必须一致。当前配置：编译器 `5.34` + SDK `5.34`。

若升级 SDK 版本，同步改 `package.json` 里的 `@dcloudio/*` 版本号：

```bash
# 查最新正式版
npm view @dcloudio/uni-app versions --json | tail -20
# 版本号规则: 3.0.0-<HBuilderX版本去点><日期><序号>
#   5030420261029002 → HBuilderX 5.34
```

### 提示 appkey 错误

四处必须一致：

| 项 | 值来源 |
|---|---|
| AppKey | DCloud 离线打包后台申请 |
| `control.xml` 的 appid | `__UNI__BA9311F` |
| `Pandora/apps/` 目录名 | `__UNI__BA9311F` |
| Bundle ID | AppKey 申请时填的，必须与 `Info.plist` 的 `CFBundleIdentifier` 一致 |

### CI 卡在下载 SDK

Release 里没有该 asset。检查：

```bash
gh release view offline-sdk-ios-5.34
```

### xcodebuild 报错找不到 scheme

SDK 版本较新时 scheme 名可能不是 `HBuilder`。查看：

```bash
xcodebuild -list -project HBuilder-Hello.xcodeproj
```

### 私有仓库 macOS 分钟不够

GitHub 私有仓库 Free 计划：macOS runner 按 **10 倍**计费（2000 分钟 ≈ 200 macOS 分钟）。
本仓库是**公开**的 → 免费无限。

---

## 8. 文件清单

| 路径 | 说明 |
|---|---|
| `patches/mobile-bridge/uniapp/package.json` | **新增** CLI 化：依赖 + scripts（`UNI_INPUT_DIR=.`） |
| `patches/mobile-bridge/uniapp/vite.config.js` | **新增** `@` 别名指向项目根 |
| `patches/mobile-bridge/uniapp/scripts/prepare_offline_sdk.py` | **新增** 离线 SDK 工程改造（5 步） |
| `patches/mobile-bridge/uniapp/scripts/upload_offline_sdk.sh` | **新增** SDK 一次性上传 Release |
| `.github/workflows/ios-ipa.yml` | **新增** 完整 CI 流水线 |
| `.gitignore` | **修改** 忽略 `node_modules/`、`dist/`、`build/` |

---

## 9. 参考

- uni-app CLI 快速上手：<https://uniapp.dcloud.net.cn/quickstart-cli.html>
- iOS 离线 SDK 下载：<https://nativesupport.dcloud.net.cn/AppDocs/download/ios.html>
- iOS 原生工程配置：<https://nativesupport.dcloud.net.cn/AppDocs/usesdk/ios>
- iOS 导入 App 资源：<https://nativesupport.dcloud.net.cn/AppDocs/importfeproject/ios>
- 申请 AppKey：<https://nativesupport.dcloud.net.cn/AppDocs/usesdk/appkey.html>
- TrollStore：<https://github.com/opa334/TrollStore>
- TrollInstallerX：<https://github.com/alfiecg24/TrollInstallerX>
