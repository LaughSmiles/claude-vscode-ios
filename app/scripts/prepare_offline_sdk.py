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
import subprocess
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
    """
    2. control.xml：改 appid，并关掉 DCloud 的调试开关

    ⚠️ debug="true" 是【必须去掉】的：
      SDK 原文件是 <HBuilder debug="true" version="...">
      DCloud runtime 读到 debug="true" 就判定为**调试包**，走调试分支，
      启动时先绘制它自己那张 splash（DCloud 绿色 H 标志 + "HBuilder" 字样），
      之后才切到正常的 uni-app 启动页（你的图标 + 你的 App 名）。

      官方文档《iOS 原生工程配置 · 如何用离线打包工程制作自定义调试基座》原文：
        「在打包原生工程里找到 control.xml 文件，在 HBuilder 节点里查看是否有这 2 个：
          debug="true" syncDebug="true" 配置
          （注意——打 AppStore 包的时候，这个配置需要去掉，否则会导致热更新失败！）」

      社区 issue（dcloudio/uni-app#3831）也确认：正式包 debug 参数应设为 false。
    """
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

    # ---- 关掉调试开关（debug / syncDebug）----
    debug_fixed = []
    for attr in ("debug", "syncDebug"):
        new_content, n = re.subn(
            r'(%s=")true(")' % attr, r"\g<1>false\g<2>", content
        )
        if n:
            content = new_content
            debug_fixed.append(f"{attr}=false")

    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    ok(f"control.xml appid → {appid}   ({os.path.relpath(path, work_root)})")
    if debug_fixed:
        ok(f"control.xml 调试开关已关闭: {', '.join(debug_fixed)}")
    else:
        info("control.xml 未发现 debug/syncDebug=\"true\"（本身已是正式包模式）")
    return path


def step3_info_plist(work_root, appkey, bundle, name, version, build, appid=""):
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

    # CFBundleName 也要改 —— 它是 iOS 桌面标签的 fallback
    old_cn = plist.get("CFBundleName")
    if old_cn != name:
        plist["CFBundleName"] = name
        ok(f"CFBundleName: {old_cn!r} → {name!r}")

    # ---- marketChannel：SDK 模板里是占位符文字，必须填真实值 ----
    # 官方格式：包名|应用标识|广告标识|渠道
    # 云打包产物的实例：com.claudecode.vscode|__UNI__BA9311F|120849080608|
    old_mc = plist.get("marketChannel")
    if not old_mc or old_mc == D_CLOUD_MARKET_CHANNEL_TMPL:
        plist["marketChannel"] = "%s|%s||apple" % (bundle, appid)
        ok(f"marketChannel: {old_mc!r} → {plist['marketChannel']!r}")
    else:
        info(f"marketChannel 已是自定义值，保持不动: {old_mc!r}")

    # ---- UILaunchImages：SDK 模板残留的一堆 Default-xxxh 启动图 ----
    # 云打包产物里没有这两个键（旧式 Launch Images 机制，
    # 与 UILaunchStoryboardName 冲突）。留着可能干扰启动屏选择。
    for k in ("UILaunchImages", "UILaunchImages~ipad"):
        if k in plist:
            del plist[k]
            ok(f"已移除旧式启动图键 {k}")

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


def step4_pbxproj(work_root, bundle, version, build, exec_name=""):
    """
    4b. project.pbxproj:
        PRODUCT_BUNDLE_IDENTIFIER / MARKETING_VERSION / CURRENT_PROJECT_VERSION
        PRODUCT_NAME（可执行文件名）
        dclogo → dcloud_logo（启动画面图片资源改名）
    """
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

    # ---- PRODUCT_NAME：可执行文件名 ----
    # SDK 模板是 PRODUCT_NAME = "$(TARGET_NAME)"，target 名叫 HBuilder，
    # 于是可执行文件叫 HBuilder、.app 叫 HBuilder.app、
    # Info.plist 的 CFBundleExecutable 展开成 'HBuilder'。
    # DCloud runtime 的启动页会据此显示 'HBuilder'。
    # 云打包产物的 CFBundleExecutable 是 'UNIBA9311F'（appid 去掉下划线），
    # 这里照抄云打包的做法。
    # ⚠️ 只改 PRODUCT_NAME，不改 target 名 —— target 名被
    #    -scheme HBuilder / Pods-HBuilder.target 引用，改了会挂。
    if exec_name:
        content, n = re.subn(
            r'(PRODUCT_NAME\s*=\s*)"?\$\(TARGET_NAME\)"?;',
            r'\g<1>"%s";' % exec_name,
            content,
        )
        if n:
            ok(f"pbxproj PRODUCT_NAME → {exec_name}"
               f"（{n} 处；CFBundleExecutable / 可执行文件名随之改变）")
        else:
            warn("pbxproj 未找到 PRODUCT_NAME = $(TARGET_NAME)")

    # ---- dclogo → dcloud_logo ----
    # DCloud runtime 画启动页时找的是 dcloud_logo@2x.png / dcloud_logo@3x.png，
    # 找不到就用内置的 DCloud 绿 H 标志 + 'HBuilder' 兜底。
    # 云打包产物里就是 dcloud_logo@2x/@3x.png（内容 = 用户的 App 图标）。
    if "dclogo@" in content:
        content = content.replace("dclogo@", "dcloud_logo@")
        ok("pbxproj 资源名 dclogo@ → dcloud_logo@")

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


# ---------------------------------------------------------------------------
# 第六步：清除 DCloud 品牌残留（显示名 / 启动画面）
# ---------------------------------------------------------------------------

# LaunchScreen.storyboard 里 imageView 的约束是 width=81 height=81（pt），
# 所以 @2x 需要 162px、@3x 需要 243px。
LAUNCH_LOGO_PT = 81

# SDK 模板里 marketChannel 的占位符文字，必须替换成真实值
D_CLOUD_MARKET_CHANNEL_TMPL = "按照文档格式配置对应的值"

# DCloud 在这些文件里留下的品牌字样
DLOUD_BRAND_TEXTS = ("HBuilder Hello", "HBuilder 你好", "HBuilder")

# 版本不一致弹窗的原文案（DCloud 的）
DLOUD_VERSION_MSG = re.compile(
    r'("E"\s*=\s*")[^"]*(")', re.DOTALL
)


def _iter_lproj_dirs(work_root, only_under=None):
    """
    所有 .lproj 目录。

    only_under 非空时，只返回该目录**之下**的 .lproj
    （用来避免误伤三方 framework 自带的本地化文件）。
    """
    out = []
    for p in glob.glob(os.path.join(work_root, "**", "*.lproj"), recursive=True):
        if not os.path.isdir(p):
            continue
        if "Pods" in p or "UTSPlugins-Sample" in p or "HBuilder-uniPluginDemo" in p:
            continue
        # 三方 framework / bundle 自带的本地化文件不能动
        if ".framework" in p or ".bundle" in p:
            continue
        if only_under and not _is_under(p, only_under):
            continue
        out.append(p)
    return out


def _is_under(path, parent):
    try:
        return os.path.commonpath([os.path.abspath(path), os.path.abspath(parent)]) == os.path.abspath(parent)
    except ValueError:
        return False


def _read_text_auto(path):
    """
    读可能是 UTF-16 / UTF-8 / GBK 的文本，返回 (text, encoding)。

    注意探测顺序：**不能**先试无 BOM 的 utf-16 —— 偶数字节的 UTF-8 文件
    会被 utf-16 成功「解码」成乱码而不报错，导致后面的正则全部匹配不上。
    必须先看 BOM，再按 UTF-8 strict 试。
    """
    with open(path, "rb") as f:
        raw = f.read()

    # ① BOM 优先
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return raw.decode("utf-16"), "utf-16"
        except UnicodeError:
            pass
    if raw[:3] == b"\xef\xbb\xbf":
        try:
            return raw.decode("utf-8-sig"), "utf-8-sig"
        except UnicodeError:
            pass

    # ② UTF-8 strict（绝大多数 .strings 都是这个）
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass

    # ③ 无 BOM 的 UTF-16
    if len(raw) % 2 == 0:
        for enc in ("utf-16-le", "utf-16-be"):
            try:
                return raw.decode(enc), enc
            except UnicodeError:
                continue

    # ④ GBK
    try:
        return raw.decode("gbk"), "gbk"
    except UnicodeDecodeError:
        pass

    return raw.decode("utf-8", "replace"), "utf-8"


def _write_text_auto(path, text, enc):
    if enc.startswith("utf-16"):
        data = text.encode("utf-16")          # 带 BOM，.strings 的常规格式
    elif enc == "utf-8-sig":
        data = text.encode("utf-8-sig")
    else:
        data = text.encode(enc, "replace")
    with open(path, "wb") as f:
        f.write(data)


def _resize_png(src, dst, size):
    """
    把 src 缩放成 size×size 写入 dst。
    优先 PIL（Windows 本地 / 装了 pillow 的 runner），其次 macOS 自带 sips，
    都没有就原样复制（iOS 会自己缩放显示，只是文件大一点）。
    返回使用的工具名。
    """
    try:
        from PIL import Image

        with Image.open(src) as im:
            im = im.convert("RGBA").resize((size, size), Image.LANCZOS)
            im.save(dst, "PNG")
        return "PIL"
    except Exception:
        pass

    if shutil.which("sips"):
        try:
            r = subprocess.run(
                ["sips", "-Z", str(size), src, "--out", dst],
                capture_output=True,
                timeout=60,
            )
            if r.returncode == 0 and os.path.isfile(dst):
                return "sips"
        except Exception:
            pass

    shutil.copy2(src, dst)
    return "copy(未缩放)"


def _patch_storyboard(path, app_name):
    """把 storyboard 里 DCloud 的文字替换成应用名。返回是否改到。"""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except Exception:
        return False

    before = content
    for brand in DLOUD_BRAND_TEXTS:
        content = content.replace(
            'text="%s"' % brand, 'text="%s"' % app_name
        )
    if content != before:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return True
    return False


def _patch_info_plist_strings(path, app_name):
    """把 InfoPlist.strings 里的 CFBundleDisplayName 改成应用名。"""
    text, enc = _read_text_auto(path)
    new = re.sub(
        r'(CFBundleDisplayName\s*=\s*")[^"]*(")',
        lambda m: m.group(1) + app_name + m.group(2),
        text,
    )
    if new == text:
        return False
    _write_text_auto(path, new, enc)
    return True


def _patch_launch_strings(path, app_name):
    """把 LaunchScreen.strings 里的 "text" 改成应用名。"""
    text, enc = _read_text_auto(path)
    new = re.sub(
        r'("text"\s*=\s*")[^"]*(")',
        lambda m: m.group(1) + app_name + m.group(2),
        text,
    )
    if new == text:
        return False
    _write_text_auto(path, new, enc)
    return True


def step6_branding(work_root, app_name, icons_dir):
    """
    6. 清除 DCloud 品牌残留

    SDK 自带三样东西会让你的 App 看起来还是「HBuilder 你好」：

    ① <lang>.lproj/InfoPlist.strings
         CFBundleDisplayName="HBuilder 你好";
       → iOS 在中文系统下优先读本地化字符串，会**盖掉** Info.plist 里
         我们写的 CFBundleDisplayName。表现：桌面图标下面写着 HBuilder 你好。

    ② LaunchScreen.storyboard
         <imageView image="dclogo.png">  +  <label text="HBuilder Hello">
       → 启动界面显示 DCloud 的 logo 和文字。

    ③ dclogo@2x.png / dclogo@3x.png
       → 启动界面那张 DCloud 官方 logo 的图片本体。

    处理方式：
       - 删除所有 <lang>.lproj/InfoPlist.strings（iOS 回落到 Info.plist 的值）
       - 删除所有 <lang>.lproj/LaunchScreen.strings（iOS 回落到 storyboard 的值）
       - storyboard 的 text 换成应用名
       - dclogo 图片换成我们自己的图标（缩放到 81pt@2x/@3x）
    """
    # ---- ① 改写本地化的 CFBundleDisplayName / 启动画面文字 ----
    #
    # ⚠️ 这里**不能删文件** —— pbxproj 的 Resources build phase 引用了它们：
    #     path = "zh-Hans.lproj/InfoPlist.strings";
    #     path = "en.lproj/InfoPlist.strings";
    # 删掉文件而不同步改 pbxproj，xcodebuild 会报：
    #     error: Build input file cannot be found: '.../zh-Hans.lproj/InfoPlist.strings'
    # 所以改成**原地改写值**，pbxproj 的引用保持有效。
    #
    # 只处理主 target 源码目录（Info.plist 所在目录）下的，
    # 三方 framework 自带的 .lproj 一律不动。
    info_plist = find_info_plist(work_root)
    main_src = os.path.dirname(info_plist) if info_plist else None
    if main_src:
        info(f"主工程源码目录: {os.path.relpath(main_src, work_root)}")

    patched_strings = []
    for lproj in _iter_lproj_dirs(work_root, only_under=main_src):
        ip = os.path.join(lproj, "InfoPlist.strings")
        if os.path.isfile(ip) and _patch_info_plist_strings(ip, app_name):
            patched_strings.append(os.path.relpath(ip, work_root))
        lp = os.path.join(lproj, "LaunchScreen.strings")
        if os.path.isfile(lp) and _patch_launch_strings(lp, app_name):
            patched_strings.append(os.path.relpath(lp, work_root))
    if patched_strings:
        ok(f"本地化显示名 → {app_name}（{len(patched_strings)} 个 .strings）")
        for r in patched_strings:
            info(f"    {r}")
    else:
        warn("未找到需要改写的本地化显示名文件")

    # ---- ② storyboard 的文字 ----
    patched = []
    for pat in ("LaunchScreen.storyboard", "LaunchScreenAD.storyboard"):
        for p in glob.glob(
            os.path.join(work_root, "**", pat), recursive=True
        ):
            if "Pods" in p or "UTSPlugins-Sample" in p:
                continue
            if ".framework" in p or ".bundle" in p:
                continue
            if main_src and not _is_under(p, main_src):
                continue
            if _patch_storyboard(p, app_name):
                patched.append(os.path.relpath(p, work_root))
    if patched:
        ok(f"启动界面文字 → {app_name}（{len(patched)} 个 storyboard）")
        for r in patched:
            info(f"    {r}")
    else:
        warn("未在 storyboard 中找到 DCloud 文字")

    # ---- ③ 启动画面的 DCloud logo → 我们的图标 ----
    #
    # ⚠️ 关键：文件名必须叫 **dcloud_logo**（不是 dclogo）。
    # DCloud runtime 画自己的启动页时找的是 bundle 里的
    #   dcloud_logo@2x.png / dcloud_logo@3x.png
    # 找不到就用**内置的 DCloud 绿 H 标志 + 'HBuilder' 文字**兜底
    # —— 这正是「启动界面还是 HBuilder 的」的成因。
    # 云打包产物里就是 dcloud_logo@2x/@3x.png（内容 = 用户的 App 图标，
    # md5 与 AppIcon60x60@2x.png 完全相同）。
    src_1024 = os.path.join(icons_dir, "1024x1024.png") if icons_dir else ""
    logos = glob.glob(os.path.join(work_root, "**", "dclogo@*.png"), recursive=True)
    logos = [p for p in logos if "Pods" not in p and "UTSPlugins-Sample" not in p]
    if not logos:
        warn("未找到 dclogo@*.png（启动画面可能不含 DCloud logo）")
    elif not os.path.isfile(src_1024):
        warn(f"缺少 1024x1024.png，跳过启动 logo 替换: {src_1024}")
    else:
        for p in logos:
            scale = 3 if p.endswith("@3x.png") else 2
            size = LAUNCH_LOGO_PT * scale
            new_path = os.path.join(os.path.dirname(p), p.replace("dclogo@", "dcloud_logo@"))
            tool = _resize_png(src_1024, new_path, size)
            if os.path.abspath(new_path) != os.path.abspath(p):
                os.remove(p)
            ok(
                f"启动 logo → {os.path.relpath(new_path, work_root)} "
                f"({size}×{size}, {tool})"
            )

    # storyboard 里的 image 引用也要跟着改名
    for pat in ("LaunchScreen.storyboard", "LaunchScreenAD.storyboard"):
        for p in glob.glob(os.path.join(work_root, "**", pat), recursive=True):
            if "Pods" in p or "UTSPlugins-Sample" in p:
                continue
            if ".framework" in p or ".bundle" in p:
                continue
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    txt = f.read()
            except Exception:
                continue
            if 'image="dclogo.png"' in txt:
                txt = txt.replace('image="dclogo.png"', 'image="dcloud_logo.png"')
                with open(p, "w", encoding="utf-8") as f:
                    f.write(txt)
                info(f"    storyboard 图片引用 → dcloud_logo.png  ({os.path.relpath(p, work_root)})")

    # ---- ④ 版本不一致弹窗的文案（DCloud → 中性文案）----
    msgs = {
        "zh": "本应用由 Claude VSCode 编译，手机端 SDK 版本为 %@。版本不一致可能造成应用异常。",
        "en": "This application is compiled with %@, and the mobile SDK version is %@. "
              "A mismatched version may cause an application exception.",
    }
    n = 0
    for lproj in _iter_lproj_dirs(work_root, only_under=main_src):
        p = os.path.join(lproj, "Localizable.strings")
        if not os.path.isfile(p):
            continue
        text, enc = _read_text_auto(p)
        if "HBuilderX" not in text:
            continue
        msg = msgs["zh"] if _has_cjk(text) else msgs["en"]
        new_text, cnt = DLOUD_VERSION_MSG.subn(
            lambda m: m.group(1) + msg + m.group(2), text, count=1
        )
        if cnt:
            _write_text_auto(p, new_text, enc)
            n += 1
            info(f"    版本弹窗文案 → {os.path.relpath(p, work_root)}")
    if n:
        ok(f"版本不一致弹窗文案已替换 {n} 处")
    else:
        info("未找到 DCloud 版本弹窗文案（可能已被 ignoreVersion 屏蔽）")


def _has_cjk(text):
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff":
            return True
    return False


def _verify_pbxproj_inputs(work_root, main_src):
    """
    自检：pbxproj 里引用了、但磁盘上不存在的文件 → xcodebuild 一定会失败。

    背景：曾因为删掉 zh-Hans.lproj/InfoPlist.strings（pbxproj 引用着它）
    导致 xcodebuild 报：
        error: Build input file cannot be found: '.../zh-Hans.lproj/InfoPlist.strings'
    这个自检能在提交 CI 之前就把它拦下来。
    """
    pbx = find_pbxproj(work_root)
    if not pbx:
        warn("未找到 project.pbxproj，跳过输入文件自检")
        return
    with open(pbx, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()

    # 只关心带子目录的相对路径（如 zh-Hans.lproj/InfoPlist.strings）
    # pbxproj 里路径有两种写法：带引号和不带引号，两种都要抓
    paths = set(re.findall(r'path\s*=\s*"([^"/][^"]*/[^"]+)"', content))
    paths |= set(
        re.findall(r'path\s*=\s*([A-Za-z0-9_.\-]+/[A-Za-z0-9_./\-]+)\s*;', content)
    )

    # pbxproj 里的 path 是相对于「所在 group」解析的，实测能落地的基准目录：
    #   main_src                      → HBuilder-Hello/HBuilder-Hello/   （zh-Hans.lproj/xxx.strings）
    #   dirname(dirname(pbxproj))     → HBuilder-Hello/                   （../SDK/Libs/xxx.a、HBuilder/xxx.entitlements）
    #   dirname(pbxproj)              → HBuilder-Hello.xcodeproj/
    bases = []
    for b in (main_src, os.path.dirname(os.path.dirname(pbx)), os.path.dirname(pbx)):
        if b and b not in bases:
            bases.append(b)

    missing = []
    for rel in sorted(paths):
        found = False
        for base in bases:
            if os.path.exists(os.path.join(base, rel.replace("/", os.sep))):
                found = True
                break
        if not found:
            missing.append(rel)

    if missing:
        bad(f"pbxproj 引用了 {len(missing)} 个不存在的文件：")
        for m in missing:
            info(f"    {m}")
        info(f"    搜索基准目录: {', '.join(os.path.relpath(b, work_root) for b in bases)}")
        sys.exit(1)
    ok(f"pbxproj 输入文件自检通过（{len(paths)} 个带路径的引用全部存在）")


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

    total = 6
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

    step(3, total, "写入 Info.plist（dcloud_appkey / 显示名 / marketChannel）")
    step3_info_plist(
        work_root, args.appkey, args.bundle,
        args.name or "UniApp", args.version, args.build, args.appid,
    )

    # 可执行文件名：照抄云打包的做法 —— appid 去掉下划线
    #   __UNI__BA9311F  →  UNIBA9311F
    # SDK 模板下 PRODUCT_NAME = $(TARGET_NAME) = HBuilder，
    # 会让 DCloud runtime 的启动页显示 'HBuilder'。
    exec_name = re.sub(r"[^A-Za-z0-9]", "", args.appid) or ""

    step(4, total, "同步 project.pbxproj（BundleID / 版本号 / 可执行名）")
    step4_pbxproj(work_root, args.bundle, args.version, args.build, exec_name)

    step(5, total, "替换应用图标")
    if args.icons:
        step5_icons(work_root, os.path.abspath(args.icons))
    else:
        info("未指定 --icons，跳过")

    step(6, total, "清除 DCloud 品牌残留（显示名 / 启动画面）")
    step6_branding(
        work_root, args.name or "UniApp", os.path.abspath(args.icons) if args.icons else ""
    )

    # 自检：pbxproj 引用的文件必须都存在，否则 xcodebuild 必挂
    _info_plist = find_info_plist(work_root)
    _main_src = os.path.dirname(_info_plist) if _info_plist else None
    _verify_pbxproj_inputs(work_root, _main_src)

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
