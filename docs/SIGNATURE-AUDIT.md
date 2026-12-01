# 署名路径与摘要 · Room Turn v0.1.4

映射来源：`D:\agent-portfolio\signature-map.md`。
本仓署名：罗之之 / Luo Zhizhi，手机号 `15071889700`，GitHub `@wushiyi105-jpg`。

| 路径 | 处理 | SHA-256 |
|---|---|---|
| `README.md` | 新增独立作者块；改为罗之之 / 15071889700；说明仅补丁 | `074b0bfc62d1bcd2febb502f2d69fd9c756b946033ec41517bf44411e2848696` |
| `room_turn/iface/config.py` | `version=0.1.4`，`author=罗之之`，新增 `author_phone` | `2f2c4fd0542cd59853cf9a448296319155e33d97510b1b14c50a69c83b191bd0` |
| `templates/help.html` | 作者区显示姓名与 `15071889700` | `ec506f137e96de30f9cd846b2945dcaa1bded8fc97a189287d8d68f93141cd8f` |
| `pyproject.toml` | 版本 0.1.4；authors 改为罗之之 | `e2a61e93320db63eeb628fda95e54cf3d2c4f98c0a0c69e093a0e9e111d69806` |
| `uv.lock` | editable 包版本同步 0.1.4，保持原镜像源 | `ebacbddb1eb5d502f413816472a93074e8db9c057d7a7e8d82ba69fb65952e63` |
| `tests/test_web.py` | 帮助页断言罗之之 / 15071889700，拒绝旧作者 | `e16e223cf8704a12ba5e68501f79d2f53bee120d58f6be8b13ce058e67245548` |

## 渲染响应证据

- 用 FastAPI `TestClient` 对当前应用发真实 ASGI 请求：`/help` 返回 HTTP 200，2,867 bytes。
- 作者区为 `罗之之 · 15071889700`；旧作者 `小米` 与旧号 `17612850106` 均未出现。
- 原始响应：`docs/SIGNATURE-HELP-0.1.4.html`，SHA-256 `0d5d59f36f6d74936370e35ed32972b89656968e257c11d09e9da0eeda3b526e`。

## 说明

- 本次是署名与版本元数据补丁，不改业务逻辑、数据库迁移、页面布局和导出格式。
- v0.1.3 tag 与 Release 保持不动；v0.1.4 从新提交重新打包。
- v0.1.3 的 18 张截图、交房单和 CSV/Markdown 继续作为业务界面证据。
