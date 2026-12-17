#!/bin/bash
cd "$(dirname "$0")" || exit 1
printf '仅在公司明确允许、可信 Wi-Fi 环境使用。HTTP 未加密。输入 YES 继续：'
read -r answer
[ "$answer" = YES ] || exit 1
python3 server.py --lan
