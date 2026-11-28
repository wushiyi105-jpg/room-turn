"""产品配置：文案、字段、样例和主题只在这里改。"""

PRODUCT = {
  "name": "Room Turn",
  "scope": "local",
  "slug": "room-turn",
  "pkg": "room_turn",
  "cn": "客房交接",
  "kicker": "退房到入住的清洁验收",
  "headline": "下一位客人到之前，哪间房还不能交。",
  "deck": "按入住时间排房间，逐项核对清洁结果；必要项未过就阻塞交房，返工记录保留两次检查。",
  "action": "计算交房状态",
  "steps": [
    "排今日退房与入住",
    "逐项检查",
    "锁定可交房"
  ],
  "fields": [
    {
      "name": "rooms",
      "label": "房间（room,checkout,checkin,items）",
      "rows": 6
    },
    {
      "name": "checks",
      "label": "检查（room,item,result）",
      "rows": 10
    },
    {
      "name": "now",
      "label": "当前时间（YYYY-MM-DD HH:MM）",
      "rows": 1
    }
  ],
  "sample": {
    "rooms": "room,checkout,checkin,items\n101,2026-11-28 10:30,2026-11-28 15:30,床品;台面;垃圾\n102,2026-11-28 11:00,2026-11-28 16:00,床品;台面;耗材\n103,2026-11-28 11:20,2026-11-28 14:40,床品;台面;垃圾\n104,2026-11-28 12:00,2026-11-29 10:00,床品;耗材\n105,2026-11-28 12:10,2026-11-28 17:00,床品;台面;垃圾;耗材",
    "checks": "room,item,result\n101,床品,pass\n101,台面,pass\n101,垃圾,pass\n102,床品,pass\n102,台面,fail\n102,耗材,pass\n103,床品,pass\n103,台面,pass\n103,垃圾,pass\n104,床品,pass\n105,床品,fail\n105,台面,fail",
    "now": "2026-11-28 14:30"
  },
  "theme": {
    "bg": "#eef0f2",
    "surface": "#ffffff",
    "ink": "#202a33",
    "muted": "#66717b",
    "line": "#d5dbe0",
    "accent": "#2d5f86",
    "accent2": "#b57134",
    "radius": "8px",
    "font": "system-ui, sans-serif",
    "serif": "Georgia, serif"
  },
  "layout": "queue"
}
