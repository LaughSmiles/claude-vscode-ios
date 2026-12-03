#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DCloud iOS 离线 SDK 工程改造脚本（CI 用）

针对 DCloud iOS 离线 SDK 5.38 实际目录结构编写（已按真实 SDK 校验）：
    <SDK>/
      HBuilder-Hello/                       <- Xcode 工程根
        HBuilder-Hello.xcodeproj/
        HBuilder-Hello/                     <- 主 target 源码目录
          HBuilder-Hello-Info.plist         <- 注意：不是 Info.plist
          control.xml
          Pandora/apps/<appid>/www/         <- 注意：资源在 www 子目录
          icon/iconNN.png                   <- 注意：不是 xcassets
        Podfile / project.xcworkspace / uniapp.podspec
      SDK/                                  <- 库文件
      Feature-iOS.xls

做五件事（官方文档要求，缺一启动就报错）：
  1. App 资源 → Pandora/apps/<appid>/www/
  2. control.xml 的 appid 改成你的 appid
  3. Info.plist 写 dcloud_appkey
  4. Info.plist / pbxproj 的 Bundle ID、显示名、版本号对齐 manifest.json
  5. 图标替换 icon/iconNN.png

用法：
  python prepare_offline_sdk.py \
      --sdk /path/to/SDK \
      --appid __UNI__BA9311F \
      --appkey xxxxxxxxxxxx \
      --bundle com.claudecode.vscode \
      --name "Claude VSCode" \
      --version 1.0.0 --build 100 \
      --resources ./dist/build/app \
      --icons ./unpackage/res/icons \
      --out ./build/ios-app
"""

import argparse
import glob
import os
import plistlib
import re
import shutil
import sys

GREEN = "\033[32m"
RED = "\033[31m"
YELLOW = "\033[33m"
CYAN = "\033[36m"
RESET = "\033[0m"

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def ok(m):
    print(f"{GREEN}[OK]{RESET}   {m}")


def bad(m):
    print(f"{RED}[FAIL]{RESET} {m}")


def warn(m):
    print(f"{YELLOW}[WARN]{RESET} {m}")


def info(m):
    print(f"{CYAN}[INFO]{RESET} {m}")


def step(n, total, m):
    print(f"\n{'':4}[{n}/{total}] {m}")


# ---------------------------------------------------------------------------
# 定位关键文件（兼容不同 SDK 版本的文件名差异）
# ---------------------------------------------------------------------------

def find_info_plist(work_root):
    """主工程的 Info.plist。5.38 是 HBuilder-Hello-Info.plist，老版本是 Info.plist。"""
    cands = []
    for pat in ("HBuilder-Hello-Info.plist", "Info.plist"):
        cands += glob.glob(
            os.path.join(work_root, "**", pat), recursive=True
        )
    # 排除 Pods / 插件示例工程
    cands = [
        c for c in cands
        if "Pods" not in c
        and "UTSPlugins-Sample" not in c
        and "HBuilder-uniPluginDemo" not in c
    ]
    if not cands:
        return None
    # 优先 HBuilder-Hello 主目录下的
    for c in cands:
        if os.sep + "HBuilder-Hello" + os.sep in c:
            return c
    return cands[0]


def find_control_xml(work_root):
    """control.xml：主工程目录里的那个（SDK/control.xml 是模板，不要改）"""
    cands = glob.glob(os.path.join(work_root, "**", "control.xml"), recursive=True)
    cands = [
        c for c in cands
        if "Pods" not in c
        and "UTSPlugins-Sample" not in c
        and "HBuilder-uniPluginDemo" not in c
    ]
    if not cands:
        return None
    # 主工程目录优先（HBuilder-Hello/HBuilder-Hello/control.xml）
    for c in cands:
        parts = c.replace("\\", "/").split("/")
        if parts[-3:-1] == ["HBuilder-Hello", "HBuilder-Hello"]:
            return c
    return cands[0]


def find_pbxproj(work_root):
    cands = glob.glob(os.path.join(work_root, "**", "project.pbxproj"), recursive=True)
    cands = [c for c in cands if "Pods" not in c and "UTSPlugins-Sample" not in c]
    if not cands:
        return None
    for c in cands:
        if os.sep + "HBuilder-Hello" + os.sep in c:
            return c
    return cands[0]


def find_icon_dir(work_root):
    """5.38 是 HBuilder-Hello/icon/；老版本是 *.xcassets"""
    hits = glob.glob(os.path.join(work_root, "**", "icon"), recursive=True)
    hits = [h for h in hits if os.path.isdir(h) and "Pods" not in h
            and "UTSPlugins-Sample" not in h]
    if hits:
        return hits[0], "dir"
    assets = glob.glob(os.path.join(work_root, "**", "Assets.xcassets"), recursive=True)
    assets = [a for a in assets if "Pods" not in a]
    if assets:
        return assets[0], "xcassets"
    return None, None


# ---------------------------------------------------------------------------
# iOS AppIcon.appiconset 定义
# ---------------------------------------------------------------------------

# (idiom, scale, size, 输出文件名, uni-app res/icons 里的源尺寸)
APP_ICON_ENTRIES = [
    ("iphone", "2x", "20x20", "icon-20@2x.png", "40x40"),
    ("iphone", "3x", "20x20", "icon-20@3x.png", "60x60"),
    ("iphone", "2x", "29x29", "icon-29@2x.png", "58x58"),
    ("iphone", "3x", "29x29", "icon-29@3x.png", "87x87"),
    ("iphone", "2x", "40x40", "icon-40@2x.png", "80x80"),
    ("iphone", "3x", "40x40", "icon-40@3x.png", "120x120"),
    ("iphone", "2x", "60x60", "icon-60@2x.png", "120x120"),
    ("iphone", "3x", "60x60", "icon-60@3x.png", "180x180"),
    ("ipad", "1x", "20x20", "icon-20.png", "20x20"),
    ("ipad", "2x", "20x20", "icon-20@2x.png", "40x40"),
    ("ipad", "1x", "29x29", "icon-29.png", "29x29"),
    ("ipad", "2x", "29x29", "icon-29@2x.png", "58x58"),
    ("ipad", "1x", "40x40", "icon-40.png", "40x40"),
    ("ipad", "2x", "40x40", "icon-40@2x.png", "80x80"),
    ("ipad", "1x", "76x76", "icon-76.png", "76x76"),
    ("ipad", "2x", "76x76", "icon-76@2x.png", "152x152"),
    ("ipad", "2x", "83.5x83.5", "icon-83.5@2x.png", "167x167"),
    ("ios-marketing", "1x", "1024x1024", "icon-1024.png", "1024x1024"),
]


def _appicon_contents_json():
    """生成标准 AppIcon.appiconset/Contents.json"""
    images = []
    for idiom, scale, size, filename, _src in APP_ICON_ENTRIES:
        images.append(
            "    {\n"
            '      "filename" : "%s",\n'
            '      "idiom" : "%s",\n'
            '      "scale" : "%s",\n'
            '      "size" : "%s"\n'
            "    }" % (filename, idiom, scale, size)
        )
    return (
        "{\n"
        '  "images" : [\n'
        + ",\n".join(images)
        + "\n  ],\n"
        '  "info" : {\n'
        '    "author" : "xcode",\n'
        '    "version" : 1\n'
        "  }\n"
        "}\n"
    )


# ---------------------------------------------------------------------------
# 五步改造
# ---------------------------------------------------------------------------

def find_pandora_apps(work_root):
    """
    定位 Pandora/apps 目录。

    5.38 的真实位置是 HBuilder-Hello/HBuilder-Hello/Pandora/apps/
    （主 target 源码目录内），而不是 HBuilder-Hello/Pandora/apps/。
    pbxproj 里 Pandora 是 target 源码目录的相对引用（path = Pandora），
    所以这里从 SDK 自带的示例目录（__UNI__33C5XXX 等）反推最可靠。
    """
    cands = glob.glob(os.path.join(work_root, "**", "Pandora", "apps"), recursive=True)
    cands = [c for c in cands if "Pods" not in c and "UTSPlugins-Sample" not in c]
    if not cands:
        return None
    # 优先选已有内容（SDK 自带示例）的那一个 —— 它就是 target 内的真实位置
    for c in cands:
        if os.path.isdir(c) and os.listdir(c):
            return c
    return cands[0]


def step1_resources(resources_dir, work_root, appid):
    """1. App 资源 → Pandora/apps/<appid>/www/"""
    if not os.path.isdir(resources_dir):
        bad(f"资源目录不存在: {resources_dir}")
        sys.exit(1)

    apps_root = find_pandora_apps(work_root)
    if apps_root:
        info(f"Pandora/apps 定位: {os.path.relpath(apps_root, work_root)}")
    else:
        # 兜底：按 SDK 结构推断（主 target 源码目录内）
        apps_root = os.path.join(
            work_root, "HBuilder-Hello", "HBuilder-Hello", "Pandora", "apps"
        )
        warn(f"未找到现有 Pandora/apps，使用推断路径: {apps_root}")
    os.makedirs(apps_root, exist_ok=True)

    # 清掉 SDK 自带的示例 App 目录（否则运行时可能加载错资源）
    removed = []
    for d in os.listdir(apps_root):
        if d != appid and os.path.isdir(os.path.join(apps_root, d)):
            shutil.rmtree(os.path.join(apps_root, d))
            removed.append(d)
    if removed:
        ok(f"已移除 SDK 示例 App 目录: {', '.join(removed)}")

    # 5.38 结构：Pandora/apps/<appid>/www/
    target = os.path.join(apps_root, appid)
    www = os.path.join(target, "www")
    if os.path.isdir(www):
        shutil.rmtree(www)
    elif os.path.isdir(target):
        shutil.rmtree(target)
    os.makedirs(www, exist_ok=True)

    count = 0
    for root, dirs, files in os.walk(resources_dir):
        for f in files:
            src = os.path.join(root, f)
            rel = os.path.relpath(src, resources_dir)
            dst = os.path.join(www, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            count += 1

    ok(f"App 资源已拷贝 {count} 个文件 → {os.path.relpath(www, work_root)}")
    return target


def step2_control_xml(work_root, appid):
    """2. control.xml 的 appid"""
    path = find_control_xml(work_root)
    if not path:
        warn("未找到 control.xml")
        return None

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()

    before = content
    # <app appid="..." .../>  或  <appid>...</appid>
    content = re.sub(
        r'(<app\b[^>]*?appid=")[^"]*(")',
        r"\g<1>%s\g<2>" % appid,
        content,
    )
    content = re.sub(
        r"(<appid>)[^<]*(</appid>)",
        r"\g<1>%s\g<2>" % appid,
        content,
    )
    if content == before:
        warn("control.xml 中未匹配到 appid 字段，请人工检查")

    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    ok(f"control.xml appid → {appid}   ({os.path.relpath(path, work_root)})")
    return path


def step3_info_plist(work_root, appkey, bundle, name, version, build):
    """3+4. Info.plist: dcloud_appkey / Bundle ID / 显示名 / 版本号"""
    path = find_info_plist(work_root)
    if not path:
        bad("未找到 Info.plist（尝试过 HBuilder-Hello-Info.plist 与 Info.plist）")
        sys.exit(1)

    with open(path, "rb") as f:
        plist = plistlib.load(f)

    plist["dcloud_appkey"] = appkey
    ok(f"dcloud_appkey → {appkey}")

    old_bundle = plist.get("CFBundleIdentifier")
    # 5.38 用的是 $(PRODUCT_BUNDLE_IDENTIFIER) 变量引用，
    # 真正的值在 pbxproj 里；这里保持变量形式，只在 pbxproj 改实际值。
    if isinstance(old_bundle, str) and old_bundle.startswith("$"):
        info(f"CFBundleIdentifier 保持变量引用: {old_bundle}")
    else:
        plist["CFBundleIdentifier"] = bundle
        ok(f"CFBundleIdentifier: {old_bundle} → {bundle}")

    plist["CFBundleDisplayName"] = name
    ok(f"CFBundleDisplayName → {name}")

    # 版本号：5.38 用 $(MARKETING_VERSION) / $(CURRENT_PROJECT_VERSION)
    old_v = plist.get("CFBundleShortVersionString")
    old_b = plist.get("CFBundleVersion")
    if isinstance(old_v, str) and old_v.startswith("$"):
        info(f"CFBundleShortVersionString 保持变量引用: {old_v}")
    else:
        plist["CFBundleShortVersionString"] = version
        ok(f"CFBundleShortVersionString → {version}")
    if isinstance(old_b, str) and old_b.startswith("$"):
        info(f"CFBundleVersion 保持变量引用: {old_b}")
    else:
        plist["CFBundleVersion"] = build
        ok(f"CFBundleVersion → {build}")

    with open(path, "wb") as f:
        plistlib.dump(plist, f)
    return path


def step4_pbxproj(work_root, bundle, version, build):
    """4b. project.pbxproj: PRODUCT_BUNDLE_IDENTIFIER / MARKETING_VERSION / CURRENT_PROJECT_VERSION"""
    path = find_pbxproj(work_root)
    if not path:
        warn("未找到 project.pbxproj")
        return None

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()

    before = content
    # 只改主 target 的（io.dcloud.HBuilder 是 SDK 自带的示例标识，
    # 改成你的真实 bundle id）
    content = re.sub(
        r"(PRODUCT_BUNDLE_IDENTIFIER\s*=\s*)[^;]+;",
        r"\g<1>%s;" % bundle,
        content,
    )
    content = re.sub(
        r"(MARKETING_VERSION\s*=\s*)[^;]+;",
        r"\g<1>%s;" % version,
        content,
    )
    content = re.sub(
        r"(CURRENT_PROJECT_VERSION\s*=\s*)[^;]+;",
        r"\g<1>%s;" % build,
        content,
    )
    if content == before:
        info("pbxproj 未发现需替换的键（可能已手动配置过）")
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        ok("pbxproj 已更新 (BundleID / MARKETING_VERSION / CURRENT_PROJECT_VERSION)")
    return path


def step5_icons(work_root, icons_dir):
    """
    5. 安装应用图标。

    DCloud SDK 的 `HBuilder/Images.xcassets/AppIcon.appiconset` 是**空目录**，
    而 pbxproj 里 `ASSETCATALOG_COMPILER_APPICON_NAME = AppIcon`，
    所以 xcodebuild 会报：
        None of the input catalogs contained a matching stickers icon set,
        app icon set, or icon stack named "AppIcon".

    这里负责：
      1. 写 AppIcon.appiconset/Contents.json
      2. 按尺寸拷入图标 PNG
      3. 顺带更新老式 icon/iconNN.png（部分 SDK 版本仍引用）
    """
    if not os.path.isdir(icons_dir):
        warn(f"图标目录不存在，跳过: {icons_dir}")
        return

    # ---- asset catalog 里的 AppIcon ----
    catalogs = glob.glob(os.path.join(work_root, "**", "*.xcassets"), recursive=True)
    catalogs = [c for c in catalogs if "Pods" not in c and "UTSPlugins-Sample" not in c]
    if not catalogs:
        warn("未找到 .xcassets，跳过 asset catalog 图标")
    else:
        for cat in catalogs:
            appiconset = os.path.join(cat, "AppIcon.appiconset")
            os.makedirs(appiconset, exist_ok=True)

            with open(os.path.join(appiconset, "Contents.json"), "w", encoding="utf-8") as f:
                f.write(_appicon_contents_json())

            copied, missing = 0, []
            for _idiom, _scale, _size, out_name, src_size in APP_ICON_ENTRIES:
                src = os.path.join(icons_dir, f"{src_size}.png")
                if os.path.isfile(src):
                    shutil.copy2(src, os.path.join(appiconset, out_name))
                    copied += 1
                else:
                    missing.append(src_size)
            rel = os.path.relpath(appiconset, work_root)
            ok(f"AppIcon.appiconset 已填充 {copied} 个图标 → {rel}")
            if missing:
                warn(f"缺少源图标尺寸: {', '.join(sorted(set(missing)))}")

    # ---- 老式 icon/iconNN.png ----
    icon_dirs = glob.glob(os.path.join(work_root, "**", "icon"), recursive=True)
    icon_dirs = [d for d in icon_dirs if os.path.isdir(d)
                 and "Pods" not in d and "UTSPlugins-Sample" not in d]
    legacy = {
        "1024x1024": "icon1024.png", "120x120": "icon120.png",
        "180x180": "icon180.png", "76x76": "icon76.png",
        "152x152": "icon152.png", "167x167": "icon167.png",
        "40x40": "icon40.png", "60x60": "icon60.png",
        "29x29": "icon29.png", "58x58": "icon58.png",
        "20x20": "icon20.png",
    }
    for icon_dir in icon_dirs:
        n = 0
        for src_size, out_name in legacy.items():
            src = os.path.join(icons_dir, f"{src_size}.png")
            dest = os.path.join(icon_dir, out_name)
            if os.path.isfile(src) and os.path.isfile(dest):
                shutil.copy2(src, dest)
                n += 1
        if n:
            ok(f"已替换 {n} 个老式图标 → {os.path.relpath(icon_dir, work_root)}/")


def main():
    ap = argparse.ArgumentParser(description="改造 DCloud iOS 离线 SDK 工程")
    ap.add_argument("--sdk", required=True, help="离线 SDK 根目录（含 HBuilder-Hello/ 与 SDK/）")
    ap.add_argument("--appid", required=True, help="uni-app appid")
    ap.add_argument("--appkey", required=True, help="DCloud 离线 AppKey")
    ap.add_argument("--bundle", required=True, help="Bundle Identifier")
    ap.add_argument("--name", default="", help="应用显示名")
    ap.add_argument("--version", default="1.0.0", help="版本号")
    ap.add_argument("--build", default="100", help="构建号")
    ap.add_argument("--resources", required=True, help="app-plus 资源目录")
    ap.add_argument("--icons", default="", help="图标目录")
    ap.add_argument("--out", default="", help="输出目录（默认原地改）")
    args = ap.parse_args()

    total = 5
    print(f"\n{'':4}===== DCloud iOS 离线 SDK 改造 =====")
    print(f"  SDK      : {args.sdk}")
    print(f"  appid    : {args.appid}")
    print(f"  BundleID : {args.bundle}")
    print(f"  AppKey   : {args.appkey}")

    sdk_root = os.path.abspath(args.sdk)
    if not os.path.isdir(sdk_root):
        bad(f"SDK 目录不存在: {sdk_root}")
        sys.exit(1)

    # 复制工程出来改，保留 SDK 原件
    if args.out:
        out_dir = os.path.abspath(args.out)
        hello = os.path.join(sdk_root, "HBuilder-Hello")
        if not os.path.isdir(hello):
            bad(f"SDK 中未找到 HBuilder-Hello/ 目录: {hello}")
            sys.exit(1)
        if os.path.isdir(out_dir):
            shutil.rmtree(out_dir)
        os.makedirs(out_dir, exist_ok=True)
        shutil.copytree(hello, os.path.join(out_dir, "HBuilder-Hello"))
        # SDK 库目录也带过去（Podfile 引用 ../SDK 之类）
        sdk_lib = os.path.join(sdk_root, "SDK")
        if os.path.isdir(sdk_lib):
            shutil.copytree(sdk_lib, os.path.join(out_dir, "SDK"), dirs_exist_ok=True)
        # Feature-iOS.xls
        xls = os.path.join(sdk_root, "Feature-iOS.xls")
        if os.path.isfile(xls):
            shutil.copy2(xls, os.path.join(out_dir, "Feature-iOS.xls"))
        # uniapp.podspec —— Podfile 里 `pod 'uniapp', :path => '..'` 引用的是
        # SDK 根目录的这个文件，漏掉会导致：
        #     [!] No podspec found for `uniapp' in `..'
        for extra_file in ("uniapp.podspec", "license.md", "readme.txt"):
            sp = os.path.join(sdk_root, extra_file)
            if os.path.isfile(sp):
                shutil.copy2(sp, os.path.join(out_dir, extra_file))
        work_root = out_dir
        ok(f"工程已复制到 {out_dir}")
    else:
        work_root = sdk_root

    hello_dir = os.path.join(work_root, "HBuilder-Hello")

    step(1, total, "拷贝 App 资源 → Pandora/apps/<appid>/www/")
    step1_resources(os.path.abspath(args.resources), work_root, args.appid)

    step(2, total, "改写 control.xml 的 appid")
    step2_control_xml(work_root, args.appid)

    step(3, total, "写入 Info.plist（dcloud_appkey / 显示名）")
    step3_info_plist(
        work_root, args.appkey, args.bundle,
        args.name or "UniApp", args.version, args.build,
    )

    step(4, total, "同步 project.pbxproj（BundleID / 版本号）")
    step4_pbxproj(work_root, args.bundle, args.version, args.build)

    step(5, total, "替换应用图标")
    if args.icons:
        step5_icons(work_root, os.path.abspath(args.icons))
    else:
        info("未指定 --icons，跳过")

    print(f"\n{GREEN}{'':4}===== 改造完成 ====={RESET}")
    print(f"  Xcode 工程: {os.path.join(hello_dir, 'HBuilder-Hello.xcodeproj')}")
    print(f"  Workspace : {os.path.join(hello_dir, 'project.xcworkspace')}")
    print(f"  下一步:")
    print(f"    cd {os.path.relpath(hello_dir, os.getcwd())}")
    print(f"    pod install   # CocoaPods 工程需要先装依赖")
    print(f"    xcodebuild -workspace project.xcworkspace -scheme HBuilder \\")
    print(f"      -configuration Release -sdk iphoneos -destination 'generic/platform=iOS' \\")
    print(f"      CODE_SIGNING_ALLOWED=NO build")
    print()


if __name__ == "__main__":
    main()
