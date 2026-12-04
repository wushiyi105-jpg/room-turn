"""产品配置：文案、字段、样例和主题只在这里改。"""
from __future__ import annotations

from typing import Any

PRODUCT: dict[str, Any] = {
  "name": "Room Turn",
  "scope": "local",
  "slug": "room-turn",
  "pkg": "room_turn",
  "cn": "客房交接",
  "kicker": "退房到入住的清洁验收",
  "headline": "下一位客人到之前，哪间房还不能交。",
  "deck": "按入住时间排房，逐项核对清洁；必要项未通过就阻塞交房，返工保留每一次检查。",
  "action": "打开今日客房",
  "version": "0.1.11",
  "author": "罗之之",
  "author_phone": "15071889700",
  "steps": ["排退房与入住", "下发清洁清单", "验收与返工", "交房并留档"],
  "fields": [
    {"name": "rooms", "label": "房间（room,checkout,checkin,items）", "rows": 6},
    {"name": "checks", "label": "检查（room,item,result）", "rows": 8},
    {"name": "now", "label": "当前时间（YYYY-MM-DD HH:MM）", "rows": 1},
  ],
  "sample": {
    "rooms": "room,checkout,checkin,items,name,assignee,duplicate,early\n"
             "101,2026-11-30 10:30,2026-11-30 15:30,床品;台面;垃圾,山景大床,阿青,no,no\n"
             "102,2026-11-30 11:00,2026-11-30 16:00,床品;台面;耗材,庭院双床,小满,no,no\n"
             "103,2026-11-30 11:20,2026-11-30 14:40,床品;台面;垃圾,临溪套房,阿青,no,yes\n"
             "104,2026-11-30 12:00,2026-12-01 10:00,床品;台面;耗材,竹影家庭房,小禾,no,no\n"
             "105,2026-11-30 12:10,2026-11-30 17:00,床品;台面;垃圾,露台景观房,小满,yes,no",
    "checks": "room,item,result\n101,床品,pass\n101,台面,pass\n101,垃圾,pass\n"
              "102,床品,pass\n102,台面,fail\n102,耗材,pass\n"
              "103,床品,pass\n103,台面,pending\n103,垃圾,pending\n"
              "105,床品,pending\n105,台面,pending\n105,垃圾,pending",
    "now": "2026-11-30 13:50",
  },
  "theme": {
    "bg": "#eef1f2",
    "surface": "#fffdf8",
    "ink": "#1f2c33",
    "muted": "#63717a",
    "line": "#d5dde1",
    "accent": "#2f6470",
    "accent2": "#c06a43",
    "radius": "8px",
    "font": "system-ui, sans-serif",
    "serif": "Georgia, serif"
  },
  "layout": "console",
}
