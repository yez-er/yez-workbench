#!/bin/bash
cd "$(dirname "$0")" || exit 1
printf '%s\n' '仅在公司 IT 许可、可信网络使用；HTTP 明文传输。不开放公网。'
read -r -p '你确认已获许可并要开启局域网吗？输入 y: ' yes
[ "$yes" = "y" ] || exit 0
python3 install_background.py --lan
