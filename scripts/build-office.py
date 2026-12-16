#!/usr/bin/env python3
"""从主配置 Shadowrocket.conf 生成完整的上班配置 Shadowrocket-Office.conf。

上班配置与主配置只有两处不同：
1. update-url 指向上班配置自己的远程地址（否则在 Shadowrocket 里“更新配置”会拉回主配置）；
2. 「在公司走代理」默认选 🚀 节点选择（主配置默认 DIRECT）。

用法（在仓库根目录）：
    python3 scripts/build-office.py          # 重新生成
    python3 scripts/build-office.py --check  # 只检查是否与主配置同步，不同步时退出码为 1
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAIN = ROOT / "Shadowrocket.conf"
OFFICE = ROOT / "Shadowrocket-Office.conf"

MAIN_URL = "https://raw.githubusercontent.com/bapexboz/shadowrocket-config/main/Shadowrocket.conf"
OFFICE_URL = "https://raw.githubusercontent.com/bapexboz/shadowrocket-config/main/Shadowrocket-Office.conf"
GROUP = "在公司走代理"
OFFICE_DEFAULT = "🚀 节点选择"

HEADER = (
    "# 上班配置：由 scripts/build-office.py 从 Shadowrocket.conf 自动生成，请勿手改；改主配置后重新运行脚本。\n"
    f"# 与主配置的区别：update-url 指向本文件；「{GROUP}」默认 {OFFICE_DEFAULT}。\n"
)


def build(text: str) -> str:
    update_line = f"update-url = {MAIN_URL}"
    if text.count(update_line) != 1:
        sys.exit(f"主配置里找不到唯一的一行：{update_line}")
    text = text.replace(update_line, f"update-url = {OFFICE_URL}")

    pattern = re.compile(rf"^({re.escape(GROUP)} = select,.*,policy-select-name=)[^,\n]+$", re.M)
    match = pattern.search(text)
    if not match or len(pattern.findall(text)) != 1:
        sys.exit(f"主配置里找不到唯一的「{GROUP}」分组（需带 policy-select-name）")
    members = match.group(0).split(" = ", 1)[1].split(",")[1:]
    if OFFICE_DEFAULT not in members:
        sys.exit(f"「{GROUP}」的可选项里没有 {OFFICE_DEFAULT}")
    text = pattern.sub(lambda m: m.group(1) + OFFICE_DEFAULT, text)
    return HEADER + text.rstrip("\n") + "\n"


def main() -> None:
    result = build(MAIN.read_text(encoding="utf-8"))
    if "--check" in sys.argv:
        current = OFFICE.read_text(encoding="utf-8") if OFFICE.exists() else ""
        if current != result:
            print("Shadowrocket-Office.conf 与主配置不同步，请运行 python3 scripts/build-office.py")
            sys.exit(1)
        print("上班配置与主配置同步")
        return
    OFFICE.write_text(result, encoding="utf-8")
    print(f"已生成 {OFFICE.name}")


if __name__ == "__main__":
    main()
