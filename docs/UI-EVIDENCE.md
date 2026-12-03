# UI 证据 · v0.1.3 / v0.1.5 / v0.1.6

## v0.1.6 AI 交房复核

7 张截图由 Playwright 驱动 Microsoft Edge，在本机 uvicorn + `scripts/local_openai_stub.py` + 独立 DB/设置文件上实跑；这是 OpenAI 兼容测试桩，不是真实语言模型。脚本 `scripts/capture_review_v016.py` 可复跑，原始指标在 `assets/evidence/room-turn-v0.1.6-review-ui.json`，导出 Markdown 在 `assets/evidence/room-turn-v0.1.6-review.md`。

| 文件 | 视口 | 页面与结果 |
| --- | ---: | --- |
| `room-turn-v0.1.6-session-1280.png` | 1280 | 今日客房，右上角出现「AI 复核今日交房」入口 |
| `room-turn-v0.1.6-review-consent-1280.png` | 1280 | 复核前确认：会发送 / 不会发送、模型 Key 不进请求、边界 |
| `room-turn-v0.1.6-review-1280.png` | 1280 | 高风险判断、2 项待核实、4 条引用、5 步工具轨迹、备忘录 |
| `room-turn-v0.1.6-review-saved-1280.png` | 1280 | 保存后提示，正文保留人工追加内容 |
| `room-turn-v0.1.6-review-conflict-409-1280.png` | 1280 | 旧页面保存 409，保留「旧页面这次编辑不能丢」，回填 revision 2 |
| `room-turn-v0.1.6-review-recovered-1280.png` | 1280 | 用 revision 2 再次保存成功 |
| `room-turn-v0.1.6-review-390.png` | 390 | 手机单列，工具轨迹卡片化，摘要换行，指标与边界可见 |

JSON 检查全部为 true：`risk_high`、`has_judgment`、`has_explanation`、`has_tool_trace`、`has_blocked_rooms`、`has_room_context`、`has_handover_basis`、`has_memo`、`pending_notice`、`tool_step_count=5`、`conflict_http_status=409`、`conflict_preserved_input`、`conflict_current_revision=2`、`recovered_saved_banner`、`mobile_pending_notice`、`review_md_status=200`、`review_md_has_body`、`review_md_has_source`。7 张截图 `doc_scroll_width` 与 `body_scroll_width` 均等于视口宽，1280 与 390 均无横向溢出。

## v0.1.5 设置页保存与刷新

v0.1.5 补的是设置页「保存后提示、刷新后保留」的可见证据。4 张截图由 Playwright 驱动 Microsoft Edge，在独立设置文件（`ROOM_TURN_SETTINGS=data/settings-v015-evidence.json`）和独立证据库上实跑，避免把测试写入的称呼当产品默认；脚本 `scripts/capture_settings_v015.py` 可复跑，原始指标在 `assets/evidence/room-turn-v0.1.5-settings.json`（生成时间 2026-12-01 21:55 +08）。

| 文件 | 视口宽 | scrollWidth/clientWidth | 页面与结果 |
| --- | ---: | --- | --- |
| `assets/shots/room-turn-v0.1.5-settings-1280.png` | 1280 | 1280/1280 | 隔离设置初始态：本机用户 / 件，无保存提示 |
| `assets/shots/room-turn-v0.1.5-settings-saved-1280.png` | 1280 | 1280/1280 | 填罗师傅 / 间保存后：地址带 `?saved=1`，显示「设置已保存；刷新后仍会保留当前称呼和单位。」 |
| `assets/shots/room-turn-v0.1.5-settings-refreshed-1280.png` | 1280 | 1280/1280 | 去掉查询串刷新：提示消失，罗师傅 / 间仍在 |
| `assets/shots/room-turn-v0.1.5-settings-saved-390.png` | 390 | 390/390 | 手机 390 保存后：提示、称呼和单位单列可见，无横向溢出 |

JSON 记录的 15 项检查全部为 true：初始默认值、初始无提示、POST 303 到 `?saved=1`、保存提示可见、保存值正确、刷新无查询串、刷新无提示、刷新值保留、手机保存跳转/提示/称呼/单位。POST 的 303 与刷新逻辑同时由 `tests/test_web.py::test_settings_save_redirect_and_refresh_keep_values` 覆盖，测试使用 `tmp_path` 注入临时 `SettingsStore`。

## v0.1.3 页面证据

v0.1.3 的 18 张截图由 Playwright 驱动 Microsoft Edge、按真实 CSS 视口截取（`full_page=True`），不是效果图，也不是旧版截图复用。截图脚本 `scripts/capture_ui.py` 可复跑；指标与 SHA-256 在 `assets/evidence/room-turn-v0.1.3-ui.json`（生成时间 2026-11-30 16:51 +08）。

### 截图清单

| 文件 | 视口 | 页面与检查点 |
| --- | --- | --- |
| `room-turn-v0.1.3-landing-1280.png` | 1280×900 | 落地页；样例 5 间房，2 临近入住 / 1 返工 / 1 可交 / 1 重复签到。 |
| `room-turn-v0.1.3-workbench-1280.png` | 1280×900 | 建单工作台；最近日单已出现，样例日可从按钮打开。 |
| `room-turn-v0.1.3-session-1280.png` | 1280×900 | 今日客房；按入住时间排房，显示剩余时间、进度、验收次数与阻塞。 |
| `room-turn-v0.1.3-room-103-1280.png` | 1280×900 | 103 早到：14:40 入住，仅剩 50 分钟，2 项待检查。 |
| `room-turn-v0.1.3-room-102-rework-1280.png` | 1280×900 | 102 上次验收失败：返工次数 1，保留 fail 检查。 |
| `room-turn-v0.1.3-room-105-duplicate-1280.png` | 1280×900 | 105 重复签到：未核对前交房阻塞。 |
| `room-turn-v0.1.3-session-confirmed-1280.png` | 1280×900 | 101 已交房；房间卡出现交房人/时间并锁定。 |
| `room-turn-v0.1.3-blocked-400-1280.png` | 1280×900 | 103 必要项未完成时提交通过验收：400 保留页并提示具体未通过项。 |
| `room-turn-v0.1.3-room-102-photo-1280.png` | 1280×900 | 102 上传验收照片后通过复验：fail+pass 两条记录，照片可回看。 |
| `room-turn-v0.1.3-stale-409-1280.png` | 1280×900 | 旧 revision=1 提交：409 页面已更新，不静默覆盖。 |
| `room-turn-v0.1.3-handover-1280.png` | 1280×900 | 可打印交房单；101 已交房、102 待交房，未交房原因与签字位齐全。 |
| `room-turn-v0.1.3-records-1280.png` | 1280×900 | 交房记录：新日单列表；旧 CSV 记录入口保留（临时证据库无旧记录）。 |
| `room-turn-v0.1.3-session-390.png` | 390×844 | 手机 390：单列房间卡，无横向溢出。 |
| `room-turn-v0.1.3-room-103-390.png` | 390×844 | 手机 390：清单与验收表单单列。 |
| `room-turn-v0.1.3-handover-390.png` | 390×844 | 手机 390：交房单表格收窄，保留全部列。 |
| `room-turn-v0.1.3-blank-390.png` | 390×844 | 手机 390 空白日：空态说明与补录入口。 |
| `room-turn-v0.1.3-records-390.png` | 390×844 | 手机 390 交房记录：样例日与空白日都在，时间本地化。 |
| `room-turn-v0.1.3-focus-390x520.png` | 390×520 | 手机键盘高度：备注输入框聚焦，表单不被遮挡。 |

18 张全部满足 `scrollWidth <= innerWidth`，即正文无横向溢出。

## 已核对的交互

- 工作台「打开样例日」进入 `/app/sessions/{id}`；首屏显示 5 间房、2 间临近入住、1 间返工、1 间可交、0 间已交。
- 103 早到卡显示「剩余 50 分钟」和 2 项待检查；105 重复签到显示阻塞；102 保留上次 fail 检查。
- 102 补全清洁项后上传异常照片并通过复验，页面保留 fail + pass 两条检查记录和照片链接。
- 101 交房后显示交房人「本机前台」和本地时间，清单入口锁定；再次提交清单返回 400「已交房」。
- 旧 revision 1 提交返回 409「页面已更新（2），请刷新后再提交」，页面不丢失输入。
- 交房单 1280 和 390 都保留房间、入住/退房、清洁/验收次数、未交房原因、交房人/时间与主管/前台签字位。
- 手机 390 的清单与验收表单为单列；390×520 聚焦备注时输入框仍在视口内。

## 导出与照片证据

- `assets/evidence/room-turn-v0.1.3-handover.csv`：样例日逐房交房记录。
- `assets/evidence/room-turn-v0.1.3-handover.md`：组合交房单，含未交房原因和检查记录。
- `assets/evidence/room-turn-v0.1.3-uploaded-photo.png`：实际上传并通过 `/photos/` 回看的 PNG。
- `assets/evidence/room-turn-v0.1.3-ui.json`：18 张截图的宽高、scroll/inner width、SHA-256、HTTP 200/400/409 检查与全部断言。

## 未覆盖

- 真实住客/门店用户试用、真实模型连接、弱网和实体打印机未实测。
- 截图中的 5 间房和异常照片是合成种子；没有把它冒充真实住客或真实门店记录。
- 打印版式已用浏览器打印样式检查，但未连接实体打印机做纸张走纸验证。

## 真实路由截图（D5）

- 截图不是离线模板渲染：同提交启动 uvicorn，SQLite 中创建真实暂停任务，Playwright 访问 `/app/review-tasks/{task_id}`。
- 宽度：1280 / 768 / 390 / 360；证据 JSON 同时记录取消 POST、恢复 POST 与完成态页面检查。
