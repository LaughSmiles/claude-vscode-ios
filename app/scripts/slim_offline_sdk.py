#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
精简 DCloud iOS 离线 SDK（裁掉未启用模块的巨型三方库）

背景
----
官方 iOS 离线 SDK 5.38 解压后约 1.7 GB，其中绝大部分是「未启用模块」的
三方库（百度地图 228MB、IJK 播放器 194MB、百度语音 175MB、高德地图 108MB…）。
这些模块在 Podfile 的 uniapp_subspecs 里全是注释掉的，根本不会被链接。

做法
----
1. 解析 SDK/HBuilder-Hello/Podfile 的 uniapp_subspecs 列表（只取未注释的）
2. 解析 SDK/uniapp.podspec，把这些 subspec 对应的 vendored_libraries / frameworks
   映射到 SDK/Libs 下的实际文件
3. 只拷贝这些库 + SDK/inc 头文件 + SDK/Bundles 资源 + SDK/UTS
4. Podfile 里额外注入用户指定的模块（默认 Barcode —— 你的项目要用扫码）

产物
----
一个几十 MB 的精简 SDK，足够 CI 编译出 IPA。

用法：
  python slim_offline_sdk.py --sdk /path/to/SDK --out /path/to/slim-SDK --modules Barcode
"""

import argparse
import hashlib
import os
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


def parse_podfile_subspecs(podfile_path):
    """从 Podfile 的 uniapp_subspecs 数组里取出未注释的 subspec 名"""
    with open(podfile_path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    subs = []
    in_array = False
    for raw in lines:
        line = raw.split("#")[0].strip()  # 去掉行注释
        if not in_array:
            if re.match(r"^uniapp_subspecs\s*=\s*\[", line):
                in_array = True
            continue
        # 数组结束
        if line.startswith("]"):
            break
        m = re.match(r"^['\"]([^'\"]+)['\"]", line)
        if m:
            subs.append(m.group(1))
    return subs


def parse_podspec_libs(podspec_path):
    """
    解析 uniapp.podspec，返回 {subspec_name: [vendored_library 文件名...]}
    只关心 vendored_libraries。
    """
    with open(podspec_path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()

    result = {}
    # 逐个 subspec 块解析
    for m in re.finditer(
        r"s\.subspec\s+['\"]([^'\"]+)['\"]\s+do\s*\|ss\|(.*?)\n\s*end",
        content,
        re.S,
    ):
        name = m.group(1)
        block = m.group(2)
        libs = []
        vm = re.search(r"ss\.vendored_libraries\s*=\s*(.*)", block)
        if vm:
            raw = vm.group(1)
            # lib.call('a.a', 'b.a') → 取所有引号里的文件名
            libs += re.findall(r"['\"]([^'\"]+\.(?:a|framework))['\"]", raw)
            # lib.call('x') 单参数
            if not libs:
                libs += re.findall(r"lib\.call\(\s*['\"]([^'\"]+)['\"]\s*\)", raw)
        result[name] = libs
    return result


def sanitize_names(root):
    """
    把非 ASCII 文件名重命名为 ASCII。

    背景：DCloud SDK 里带中文名的文件（如「uni-app本地Pod模块使用说明.md」）
    在跨平台打包/解压时容易出编码问题（Windows Compress-Archive 不设 UTF-8 标志位，
    macOS unzip 会乱码并报 write error）。构建用不到这些 .md 文档，
    统一改成 ASCII 名最省事。
    """
    renamed = []
    for dirpath, dirnames, filenames in os.walk(root):
        for name in filenames + dirnames:
            if name.isascii():
                continue
            src = os.path.join(dirpath, name)
            stem, ext = os.path.splitext(name)
            # 保留可读的 ASCII 前缀 + 哈希后缀，避免重名
            ascii_stem = "".join(c for c in stem if c.isascii() and c.isalnum()) or "file"
            digest = hashlib.md5(name.encode("utf-8")).hexdigest()[:8]
            new_name = f"{ascii_stem}-{digest}{ext}"
            dst = os.path.join(dirpath, new_name)
            if os.path.exists(dst):
                continue
            try:
                os.rename(src, dst)
                renamed.append((name, new_name))
            except OSError:
                pass
    return renamed


def dir_size(path):
    if not os.path.isdir(path):
        return 0
    total = 0
    for root, dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def main():
    ap = argparse.ArgumentParser(description="精简 DCloud iOS 离线 SDK")
    ap.add_argument("--sdk", required=True, help="官方 SDK 根目录")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument(
        "--modules",
        default="Barcode",
        help="额外启用的模块（逗号分隔），会写入 Podfile 的 uniapp_subspecs",
    )
    args = ap.parse_args()

    src = os.path.abspath(args.sdk)
    out = os.path.abspath(args.out)

    hello = os.path.join(src, "HBuilder-Hello")
    sdk_dir = os.path.join(src, "SDK")
    podspec = os.path.join(src, "uniapp.podspec")
    podfile = os.path.join(hello, "Podfile")

    for p, name in ((hello, "HBuilder-Hello/"), (sdk_dir, "SDK/"), (podspec, "uniapp.podspec"), (podfile, "Podfile")):
        if not os.path.exists(p):
            bad(f"缺少 {name}: {p}")
            sys.exit(1)

    extra = [m.strip() for m in args.modules.split(",") if m.strip()]

    print(f"\n{'':4}===== 精简 DCloud iOS 离线 SDK =====")
    print(f"  源目录 : {src}")
    print(f"  输出   : {out}")
    print(f"  额外模块: {', '.join(extra) if extra else '(无)'}")
    print(f"  原始大小: {dir_size(src)/1024/1024:.1f} MB")

    # ---- 1. 解析需要哪些 subspec / 库 ----
    enabled = parse_podfile_subspecs(podfile)
    info(f"Podfile 已启用 {len(enabled)} 个模块: {', '.join(enabled)}")

    # 额外模块也要算上（它们在 Podfile 里被注释了，但我们的项目要用）
    for m in extra:
        if m not in enabled:
            enabled.append(m)
    if extra:
        info(f"追加模块后共 {len(enabled)} 个: {', '.join(enabled)}")

    podspec_map = parse_podspec_libs(podspec)
    needed_libs = []
    for s in enabled:
        needed_libs.extend(podspec_map.get(s, []))
    # 去重保序
    seen = set()
    needed_libs = [x for x in needed_libs if not (x in seen or seen.add(x))]
    info(f"需要链接的库 {len(needed_libs)} 个")

    # ---- 2. 准备输出目录 ----
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out, exist_ok=True)

    # 拷贝 HBuilder-Hello（工程 + Podfile + scripts），跳过巨大的示例工程
    out_hello = os.path.join(out, "HBuilder-Hello")
    os.makedirs(out_hello, exist_ok=True)
    for item in os.listdir(hello):
        s = os.path.join(hello, item)
        d = os.path.join(out_hello, item)
        if os.path.isdir(s):
            if item in ("UTSPlugins-Sample",):
                continue
            shutil.copytree(s, d, dirs_exist_ok=True)
        else:
            shutil.copy2(s, d)
    ok("已拷贝 HBuilder-Hello/（工程、Podfile、scripts）")

    # 拷贝 SDK/inc（头文件，不大但必须）
    out_sdk = os.path.join(out, "SDK")
    os.makedirs(out_sdk, exist_ok=True)
    if os.path.isdir(os.path.join(sdk_dir, "inc")):
        shutil.copytree(
            os.path.join(sdk_dir, "inc"), os.path.join(out_sdk, "inc"), dirs_exist_ok=True
        )
        ok("已拷贝 SDK/inc/（头文件）")

    # 拷贝 SDK/Bundles（运行时 JS 框架 + 资源 bundle）—— 必须完整
    if os.path.isdir(os.path.join(sdk_dir, "Bundles")):
        shutil.copytree(
            os.path.join(sdk_dir, "Bundles"),
            os.path.join(out_sdk, "Bundles"),
            dirs_exist_ok=True,
        )
        ok("已拷贝 SDK/Bundles/（运行时 JS + bundle 资源）")

    # 拷贝 SDK/UTS
    if os.path.isdir(os.path.join(sdk_dir, "UTS")):
        shutil.copytree(
            os.path.join(sdk_dir, "UTS"), os.path.join(out_sdk, "UTS"), dirs_exist_ok=True
        )
        ok("已拷贝 SDK/UTS/")

    # 拷贝 SDK/control.xml（模板）
    cx = os.path.join(sdk_dir, "control.xml")
    if os.path.isfile(cx):
        shutil.copy2(cx, os.path.join(out_sdk, "control.xml"))

    # ---- 3. 只拷贝需要的库 ----
    libs_src = os.path.join(sdk_dir, "Libs")
    libs_dst = os.path.join(out_sdk, "Libs")
    os.makedirs(libs_dst, exist_ok=True)
    copied, missing = 0, []
    for lib in needed_libs:
        sp = os.path.join(libs_src, lib)
        if os.path.exists(sp):
            if os.path.isdir(sp):
                shutil.copytree(sp, os.path.join(libs_dst, lib), dirs_exist_ok=True)
            else:
                shutil.copy2(sp, os.path.join(libs_dst, lib))
            copied += 1
        else:
            missing.append(lib)
    ok(f"已拷贝 {copied} 个库到 SDK/Libs/（原 {len(os.listdir(libs_src))} 个）")
    if missing:
        warn(f"未找到 {len(missing)} 个库: {', '.join(missing[:6])}")

    # ---- 4. 改写 Podfile：启用额外模块 ----
    out_podfile = os.path.join(out_hello, "Podfile")
    with open(out_podfile, "r", encoding="utf-8", errors="replace") as f:
        pf = f.read()
    for m in extra:
        # 把注释掉的  #   'Barcode',  取消注释
        pf = re.sub(
            r"^(\s*)#(\s*)'%s',\s*$" % re.escape(m),
            r"\1'%s'," % m,
            pf,
            flags=re.M,
        )
    with open(out_podfile, "w", encoding="utf-8") as f:
        f.write(pf)
    if extra:
        ok(f"Podfile 已启用模块: {', '.join(extra)}")

    # ---- 5. Feature-iOS.xls ----
    xls = os.path.join(src, "Feature-iOS.xls")
    if os.path.isfile(xls):
        shutil.copy2(xls, os.path.join(out, "Feature-iOS.xls"))

    # ---- 6. 非 ASCII 文件名净化（跨平台打包/解压编码安全）----
    renamed = sanitize_names(out)
    if renamed:
        ok(f"已重命名 {len(renamed)} 个非 ASCII 文件名为 ASCII")
        for old, new in renamed[:5]:
            info(f"  {old}  ->  {new}")
    else:
        info("无非 ASCII 文件名")

    # ---- 7. 校验 ----
    final_size = dir_size(out) / 1024 / 1024
    print(f"\n{GREEN}{'':4}===== 完成 ====={RESET}")
    print(f"  原始 : {dir_size(src)/1024/1024:.1f} MB")
    print(f"  精简 : {final_size:.1f} MB  （{final_size/(dir_size(src)/1024/1024)*100:.1f}%）")
    print(f"  路径 : {out}")
    print()
    print("  下一步: 把这个目录作为 Release asset 上传给 CI")


if __name__ == "__main__":
    main()
