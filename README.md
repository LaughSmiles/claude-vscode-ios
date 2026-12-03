# Claude VSCode 手机桥 — iOS 构建仓库

[Claude VSCode](https://github.com/LaughSmiles/vscode-cursor-claude-code-extension-patches)
的 uni-app 手机端（扫码 → 连接桌面 VSCode 的 mobile-bridge）。

本仓库只做一件事：**在 GitHub Actions 上用 macOS runner 把 uni-app 打成未签名 iOS IPA**，
产出物用 [TrollStore](https://github.com/opa334/TrollStore) 安装到 iPhone —— **零证书、零成本、永久有效**。

## 为什么要单独一个公开仓库

| 原因 | 说明 |
|---|---|
| **macOS runner 计费** | GitHub 官方：公开仓库的标准 runner **免费且不占额度**；私有仓库要从 $12/月额度里扣（macOS 10 倍系数 ≈ 193 分钟），且**没有付款方式时会直接挂起队列**。本账号实测：私有仓库的 `macos-26` 无限 queued，公开仓库 30 秒跑完。 |
| **runner 镜像** | `macos-14` / `macos-13` 已被 GitHub 退役；`macos-26` 提供 macOS 26.7.2 + Xcode 26.6 + arm64，匹配 DCloud iOS 离线 SDK 5.38 的 Xcode 26.0+ 要求。 |
| **源码敏感度** | 主仓库 `vscode-cursor-claude-code-extension-patches` 保持私有；这里只放要打包成 App 的 uni-app 源码（本来就要分发给用户）。 |

## 目录

```
app/                              uni-app Vue3 源码（由主仓库同步）
├── manifest.json                 appid=__UNI__BA9311F / deploymentTarget 13.0 / Barcode 模块
├── pages/                        connect（扫码连接）+ webview
├── common/bridge-url.js          二维码内容解析（零依赖，同时被 node 单测引用）
├── scripts/
│   ├── prepare_offline_sdk.py    改造离线 SDK 工程（资源/control.xml/Info.plist/pbxproj/图标）
│   ├── slim_offline_sdk.py       按 Podfile 裁剪 SDK（1727MB → 85MB）
│   └── upload_offline_sdk.sh     精简后打包上传 Release
├── res-icons/                    应用图标
└── docs/ios-offline-build.md     完整落地文档（架构/装机/故障排查）
.github/workflows/ios-ipa.yml     构建流水线
```

## 构建

**Actions → Build iOS IPA (unsigned, TrollStore) → Run workflow**

产物：**Artifacts → ios-unsigned-ipa → `Claude_VSCode-unsigned.ipa`**

也可手动指定参数：`bundle_id` / `app_key`。

## 仓库变量（必须配置）

**Settings → Secrets and variables → Actions**

| 名称 | 类型 | 值 |
|---|---|---|
| `BUNDLE_ID` | variable | `com.claudecode.vscode` |
| `DCLOUD_APPKEY` | **secret** | 在 <https://dev.dcloud.net.cn/> → 我的应用 → 应用 `__UNI__BA9311F` → 各平台信息 → iOS → 创建离线Key |

## 流水线做了什么

```
① 从本仓库 Release 下载 iOS 离线 SDK 5.38（精简版 35MB）
② npm ci && npm run build:app-plus   → app/dist/build/app/
③ prepare_offline_sdk.py             → 资源进 Pandora/apps/<appid>/www/
                                      → control.xml appid / Info.plist dcloud_appkey
                                      → pbxproj 的 BundleID 与版本号 / 替换图标
④ pod install                        → CocoaPods 装 SDK 依赖
⑤ xcodebuild CODE_SIGNING_ALLOWED=NO → 未签名 .app
⑥ zip Payload/                        → Claude_VSCode-unsigned.ipa
```

## 安装到 iPhone（TrollStore）

iOS 16.2 / Dopamine 越狱 / iPhone 12 mini 完全适用。

1. 装 TrollStore（Sileo 加源 `https://havoc.app` → 搜 `TrollStore Helper`；或用 TrollInstallerX）
2. 把 IPA 传到手机，用「文件」App 点击 → TrollStore → Install
3. 装完永久有效（伪签名，不经过 Apple，不占 3 应用限制）

## 版本约束

| 项 | 版本 |
|---|---|
| uni-app 编译器 | 5.34（npm `3.0.0-5030420261029002`） |
| iOS 离线 SDK | 5.38（运行时 5.36.0） |
| Xcode | 26.6（`macos-26` runner） |

编译器版本低于运行时版本属安全方向（框架向下兼容），且 `manifest.json` 已设
`app-plus.compatible.ignoreVersion = true`，运行时不会弹版本不一致提示框。
