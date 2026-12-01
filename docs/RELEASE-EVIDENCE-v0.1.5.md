# Room Turn v0.1.5 发布证据

## 同提交对象

- 代码提交：`f89c52536c88e1fb59d06cc77500fb04d75ae056`（`v0.1.5: package mypy and settings save refresh evidence`）
- 附注 tag：`v0.1.5`，tag object `41712c8e35e0dd9f08bc717cd72e65f6c0132824`，target 为上面的代码提交。
- Release：<https://github.com/wushiyi105-jpg/room-turn/releases/tag/v0.1.5>，release id `464864046`。

## CI

| 范围 | run | job | 结果 |
| --- | ---: | ---: | --- |
| master 分支 | `46662323766` | `142694946116` | success |
| `v0.1.5` tag | `46662639095` | `142696012124` | success |
| post-release docs | `46663246334` | `142698188647` | success |

两次发布运行的步骤 6 都是 `Package mypy`，步骤 7 是 `pytest with JUnit`，均 completed/success；tag CI 的 checkout SHA 为 `f89c52536c88e1fb59d06cc77500fb04d75ae056`。master 工件 `15496335343`，tag 工件 `15495066636`，均为 `pytest-report`。post-release docs CI 的 checkout 为 `3cdfcb253de7abea37fd29163ad7507c4e4fadf8`（`docs: record v0.1.5 release evidence`）。

- 分支 CI：<https://github.com/wushiyi105-jpg/room-turn/actions/runs/46662323766>
- Tag CI：<https://github.com/wushiyi105-jpg/room-turn/actions/runs/46662639095>

## 本地检查

- `uv run pytest -q --cov=room_turn`：32 passed，0 failures，0 errors，coverage 82%。
- `uv run mypy room_turn`：20 个源文件，0 问题。
- `uv run ruff check .`：All checks passed。
- `uv sync --locked` 和 `uv run alembic upgrade head` 均通过。
- `pyproject.toml`、`uv.lock`、页脚和 CHANGELOG 均为 `0.1.5`。

## UI 证据

4 张 Playwright + Edge 真实视口截图，使用 `ROOM_TURN_SETTINGS=data/settings-v015-evidence.json` 隔离设置文件与独立证据库，不把测试称呼写成产品默认：

| 文件 | 视口 | scrollWidth/clientWidth | SHA-256 |
| --- | ---: | --- | --- |
| `assets/shots/room-turn-v0.1.5-settings-1280.png` | 1280×900 | 1280/1280 | `1e878985e2189f06606123c559529515eb354d1a9b491c0c62c9e7a36e3ad19c` |
| `assets/shots/room-turn-v0.1.5-settings-saved-1280.png` | 1280×900 | 1280/1280 | `aad777835fb4e4f7737b98438d1b557c7e9243ced52907ab026e5fd19287c1e6` |
| `assets/shots/room-turn-v0.1.5-settings-refreshed-1280.png` | 1280×900 | 1280/1280 | `ac510bc105aa3f6cc19be721970f2c7c88347c637bf7a172d2ea8b66ba6ff6ab` |
| `assets/shots/room-turn-v0.1.5-settings-saved-390.png` | 390×930 | 390/390 | `aafa9370c45a23c6d1836cb87fc1b60fe5811682357d2914d0df9b7563b2eaa0` |

`assets/evidence/room-turn-v0.1.5-settings.json` 的 15 项检查全为 true：初始默认值、初始无提示、POST 303 到 `?saved=1`、保存提示可见、保存值正确、刷新无查询串、刷新无提示、刷新值保留、手机保存跳转/提示/称呼/单位；4 张截图均 `scrollWidth <= clientWidth`。

## Release 资产

- `room-turn-v0.1.5-evidence.zip`，asset id `817678869`，174,925 bytes，SHA-256 `bd1ba5188159933e940d96612428af0f4adb99353f1d9f12dbaabfc23f7d9920`。
- 下载地址：<https://github.com/wushiyi105-jpg/room-turn/releases/download/v0.1.5/room-turn-v0.1.5-evidence.zip>
- 上传后重新下载复算 SHA-256 与本地一致；包内 16 个条目，包括 4 张截图、UI JSON、`docs/UI-EVIDENCE.md`、`docs/PAGES.md`、pytest XML/日志、覆盖率 XML、ruff/mypy 日志、README、CHANGELOG、pyproject 和 `release-metadata.json`。

## 边界

设置页证据使用隔离设置文件和独立证据库实跑，不是效果图；真实住客/门店用户、真实模型连接、弱网、实体手机键盘和实体打印机尚未实测。本版仍是本地单机工具，不含多门店账号、门锁、OTA 或支付。
