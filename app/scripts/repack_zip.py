#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用 Python zipfile 重新打包 —— 修复中文文件名在 macOS/Linux unzip 上乱码的问题。

背景
----
Windows PowerShell 的 Compress-Archive 打包时**不会设置 UTF-8 文件名标志位 (bit 11)**，
非 ASCII 文件名（如 DCloud SDK 里的「uni-app本地Pod模块使用说明.md」）在
macOS / Linux 的 unzip 上会乱码，导致解压失败：
    write error (disk full?).  Continue? (y/n/^C)
    fchmod (file attributes) error: Bad file descriptor
    warning: ... is probably truncated

Python 的 zipfile 会正确设置 bit 11，跨平台安全。

用法：
  python repack_zip.py <源目录> <输出zip>
"""
import os
import sys
import zipfile

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    src = os.path.abspath(sys.argv[1])
    out = os.path.abspath(sys.argv[2])

    if not os.path.isdir(src):
        print(f"错误: 目录不存在: {src}")
        sys.exit(1)
    if os.path.exists(out):
        os.remove(out)

    count = 0
    nonascii = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, dirs, files in os.walk(src):
            for name in files:
                p = os.path.join(root, name)
                rel = os.path.relpath(p, src).replace("\\", "/")
                if not rel.isascii():
                    nonascii.append(rel)
                zf.write(p, rel)
                count += 1

    size = os.path.getsize(out) / 1024 / 1024
    print(f"已打包 {count} 个文件 -> {out}  ({size:.1f} MB)")
    if nonascii:
        print(f"含 {len(nonascii)} 个非 ASCII 路径（zipfile 已设 UTF-8 标志位 bit 11）:")
        for n in nonascii[:10]:
            print(f"  - {n}")

    # 校验：读回来确认 UTF-8 标志位
    with zipfile.ZipFile(out) as zf:
        bad = [i.filename for i in zf.infolist()
               if not i.filename.isascii() and not (i.flag_bits & 0x800)]
        if bad:
            print(f"警告: {len(bad)} 个条目未设 UTF-8 标志位")
            sys.exit(1)
        print("校验通过: 所有非 ASCII 条目均已设置 UTF-8 标志位")


if __name__ == "__main__":
    main()
