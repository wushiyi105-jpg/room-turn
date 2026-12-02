# Room Turn v0.1.6 发布证据

## 同提交对象

- 代码/证据提交：`15b92a140c03038e1c7d69e83857748f9e44b7f9`（`feat: add room turn v0.1.6 AI review`）
- 附注 tag：`v0.1.6`，tag object `c92443a3b10a0ff512e52f69d8b86c667804d178`，target 为上面的代码/证据提交。
- Release：<https://github.com/wushiyi105-jpg/room-turn/releases/tag/v0.1.6>，release id `465662638`，published_at `2026-12-02T00:52:09Z`，非 draft、非 prerelease。

## CI

| 范围 | run | job | 结果 |
| --- | ---: | ---: | --- |
| master 分支 | `46782110049` | `143122677575` | success |
| `v0.1.6` tag | `46782347392` | `143123482257` | success |
| post-release docs | `46782713702` | `143124733334` | success |

两次运行的步骤均 completed/success：`uv sync --locked`、`uv run ruff check .`、`Package mypy`、`pytest with JUnit`、`Test counts`、`JUnit log`、`uv run alembic upgrade head`。tag CI 的 checkout SHA 为 `15b92a140c03038e1c7d69e83857748f9e44b7f9`。

- 分支 CI：<https://github.com/wushiyi105-jpg/room-turn/actions/runs/46782110049>
- Tag CI：<https://github.com/wushiyi105-jpg/room-turn/actions/runs/46782347392>

## 本地检查

- `uv run pytest`：36 passed，0 failed，0 error，0 skipped，7.571s。
- `--cov=room_turn`：lines 1,315 / 1,637，80.33%。
- `uv run ruff check .`：All checks passed。
- `uv run mypy room_turn`：21 个源文件，0 问题。
- `uv lock --check`：Resolved 57 packages，通过；`uv sync --locked`：通过。
- `alembic upgrade head`：隔离 DB 通过 `0001 init records`。
- `pyproject.toml`、`uv.lock`、页脚和 CHANGELOG 均为 `0.1.6`。

## UI 证据

7 张 Playwright + Edge 真实视口截图，使用本机 uvicorn、`scripts/local_openai_stub.py`、独立 DB/设置文件；测试桩不是真实语言模型。

| 文件 | 视口 | scrollWidth/clientWidth | SHA-256 |
| --- | ---: | --- | --- |
| `room-turn-v0.1.6-session-1280.png` | 1280×1233 | 1280/1280 | `d7814cf92c4f2312c3380eb8795062301d38ec6af04d9f9cdfb6866160085724` |
| `room-turn-v0.1.6-review-consent-1280.png` | 1280×900 | 1280/1280 | `a33ffcc396d8d7229ead6ffd38e7db79dd96c59ecf5747c7b7dd6995e3441fa3` |
| `room-turn-v0.1.6-review-1280.png` | 1280×2189 | 1280/1280 | `182b1025f97342a4783e1d1d9677ccaf9e3c1ee60468e670f6b9d39181d4f529` |
| `room-turn-v0.1.6-review-saved-1280.png` | 1280×2246 | 1280/1280 | `a01ca0dfdb17ea8f98c0e1e1b807a800c025ba19ccba66f189796251a3c01b5c` |
| `room-turn-v0.1.6-review-conflict-409-1280.png` | 1280×2246 | 1280/1280 | `6c66c141f9cdb02c84c42b162d7c1d7a355b6ab5274fbde329494c7872da44a0` |
| `room-turn-v0.1.6-review-recovered-1280.png` | 1280×2246 | 1280/1280 | `f39b87845702ad4c38d062adca31f1ffb068f6a5decc141d10fa06da3cb65062` |
| `room-turn-v0.1.6-review-390.png` | 390×3227 | 390/390 | `c08cff637011256d0cb92d003c2f7a8e713162aef2a2822c6f21cb35045a2943` |

`assets/evidence/room-turn-v0.1.6-review-ui.json` 的 `session_id=076ed009635d`、`review_id=38047dd9b829`；所有检查为 true：`risk_high`、`has_judgment`、`has_explanation`、`has_tool_trace`、`has_blocked_rooms`、`has_room_context`、`has_handover_basis`、`has_memo`、`pending_notice`、`tool_step_count=5`、`conflict_http_status=409`、`conflict_preserved_input`、`conflict_message`、`conflict_current_revision=2`、`recovered_saved_banner`、`recovered_body`、`mobile_pending_notice`、`review_md_status=200`、`review_md_has_body`、`review_md_has_source`。7 张截图全部 `scrollWidth <= clientWidth`。

导出 Markdown：`assets/evidence/room-turn-v0.1.6-review.md`，2,752 bytes，SHA-256 `08938a123b4dd272574f33ccdb530dd9c626ab49ee34681f3bd65dbda0d7b372`。

## 工具分支

`scripts/capture_plan_branches_v016.py` 使用本地确定性决策类，不调用语言模型：

- 有返工/待检查/重复签到：`counts=5/2/1/0/4/1/1`，工具 `day_context → blocked_rooms → room_context → handover_basis → finish`，5 步，`stop_reason=finished`，备忘录含「待处理」。
- 全部已交房：`counts=5/0/0/5/0/0/0`，工具 `day_context → finish`，2 步，`stop_reason=finished`，备忘录不含「待处理」。

结果文件：`assets/evidence/room-turn-v0.1.6-plan-branches.json`，2,140 bytes，SHA-256 `1c7d33e1b2228cecb12e562295df9e7d0af3f331418913e69da4bed7eeff49ac`。

## Release 资产

- `room-turn-v0.1.6-evidence.zip`，asset id `819967634`，1,127,462 bytes，SHA-256 `0b629862b1eb33dc94bd73d367f7422dbd31c4fbfa7da9f7bfde401f433817fa`。
- `room-turn-v0.1.6-evidence.zip.sha256`，asset id `819967764`，97 bytes。
- 下载地址：<https://github.com/wushiyi105-jpg/room-turn/releases/download/v0.1.6/room-turn-v0.1.6-evidence.zip>
- 上传后重新下载复算 SHA-256 与本地一致；ZIP 36 个条目，包含 7 张截图、10 个证据文件、4 份文档、5 个提示词、README、CHANGELOG、pyproject、发布说明、`release-metadata.json`、`review.py`、`test_review.py` 和 3 个可复跑脚本。

## 边界

真实模型 Key、真实门店用户、现场房间状态、客人是否到店、照片、清洁质量、弱网、实体打印机和多门店权限未验证；截图使用本地 OpenAI 兼容测试桩，不是真实语言模型。复核不替代现场检查，也不自动交房。
