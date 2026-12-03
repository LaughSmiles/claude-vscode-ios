#!/usr/bin/env bash
# ============================================================================
#  一次性准备：精简 DCloud iOS 离线 SDK 并上传到 GitHub Release
#
#  为什么需要这一步：
#    DCloud 官方只通过网盘（和彩云 / 百度网盘）分发 iOS 离线 SDK，没有公开直链，
#    CI 里无法自动下载。solution: 传一次到 GitHub Release，之后 CI 每次自动拉。
#
#  为什么要"精简"：
#    官方 SDK 5.38 解压后 1727 MB，绝大部分是未启用模块的巨型三方库
#    （百度地图 228MB / IJK 播放器 194MB / 百度语音 175MB …），
#    它们在 Podfile 里全是注释掉的，根本不会被链接。精简后 85 MB（zip 35MB）。
#
#  前提：
#    1. 已下载并解压 iOS 离线 SDK（见 docs/ios-offline-build.md）
#    2. 已安装 gh CLI 并登录（gh auth login）
#    3. Python 3 在 PATH 中
#
#  用法:
#    ./scripts/upload_offline_sdk.sh /path/to/extracted-sdk
# ============================================================================
set -euo pipefail

SDK_VERSION="5.38"
RELEASE_TAG="offline-sdk-ios-${SDK_VERSION}"
ASSET_NAME="HBuilder-Hello-iOS-${SDK_VERSION}-slim.zip"
MODULES="${MODULES:-Barcode}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

SDK_SRC="${1:-}"
if [ -z "$SDK_SRC" ]; then
    echo "用法: $0 <解压后的 iOS 离线 SDK 目录>"
    echo "示例: $0 /path/to/SDK"
    exit 1
fi

if [ ! -d "$SDK_SRC" ]; then
    echo "错误: 目录不存在: $SDK_SRC"
    exit 1
fi

# --- 结构校验 ---
for d in HBuilder-Hello SDK; do
    if [ ! -d "$SDK_SRC/$d" ]; then
        echo "错误: $SDK_SRC 下缺少目录 $d/"
        echo "期望结构:"
        echo "  $SDK_SRC/"
        echo "    ├── HBuilder-Hello/    (Xcode 工程 + Podfile)"
        echo "    ├── SDK/                (库文件/头文件/资源)"
        echo "    └── Feature-iOS.xls     (配置表)"
        ls -la "$SDK_SRC"
        exit 1
    fi
done
if [ ! -f "$SDK_SRC/uniapp.podspec" ]; then
    echo "错误: 缺少 uniapp.podspec（SDK 根目录应有）"
    exit 1
fi

echo "==> SDK 结构校验通过"

# --- 精简 ---
echo "==> 精简 SDK（启用模块: $MODULES）..."
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

SLIM="$WORKDIR/slim"
python3 "$SCRIPT_DIR/slim_offline_sdk.py" --sdk "$SDK_SRC" --out "$SLIM" --modules "$MODULES"

# --- 打包（顶层必须是 HBuilder-Hello/ + SDK/ + Feature-iOS.xls）---
echo "==> 打包 $ASSET_NAME ..."
( cd "$SLIM" && zip -qry "$WORKDIR/$ASSET_NAME" . )

ASSET_SIZE=$(du -h "$WORKDIR/$ASSET_NAME" | cut -f1)
echo "    大小: $ASSET_SIZE"

# --- 校验 zip 顶层结构 ---
echo "==> 校验 zip 结构 ..."
unzip -l "$WORKDIR/$ASSET_NAME" | grep -q 'HBuilder-Hello/' || {
    echo "错误: zip 内缺少 HBuilder-Hello/"; exit 1; }
unzip -l "$WORKDIR/$ASSET_NAME" | grep -q 'SDK/' || {
    echo "错误: zip 内缺少 SDK/"; exit 1; }
echo "    结构校验通过"

# --- 上传 ---
if gh release view "$RELEASE_TAG" >/dev/null 2>&1; then
    echo "==> Release [$RELEASE_TAG] 已存在，替换 asset ..."
    gh release upload "$RELEASE_TAG" "$WORKDIR/$ASSET_NAME" --clobber
else
    echo "==> 创建 Release [$RELEASE_TAG] ..."
    gh release create "$RELEASE_TAG" \
        "$WORKDIR/$ASSET_NAME" \
        --title "DCloud iOS 离线 SDK ${SDK_VERSION} (精简版)" \
        --notes "DCloud iOS 离线 SDK ${SDK_VERSION} 精简版。

裁剪依据：解析 Podfile 的 uniapp_subspecs，只保留实际链接的库 + SDK/inc + SDK/Bundles。
已额外启用模块：${MODULES}

编译器版本：uni-app 5.34
SDK 运行时版本：5.36.0
（编译器低于运行时，框架向下兼容；manifest.json 已设 compatible.ignoreVersion=true）

AppKey 需在 https://dev.dcloud.net.cn/ 申请，通过仓库 secret DCLOUD_APPKEY 提供。"
fi

echo
echo "==> 完成。CI workflow: .github/workflows/ios-ipa.yml"
echo "==> 现在可以在 Actions 里手动触发 'Build iOS IPA (unsigned, TrollStore)'"
