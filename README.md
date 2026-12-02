# Room Turn

**客房交接。按入住时间排房，逐项核对清洁；必要项未过就阻塞交房，返工保留每一次检查。**

Room Turn 只解决一个明确时刻：客人退房之后、下一位到店之前，哪间房还不能交。输入是退房/入住时间和清洁清单，输出是可打印、可导出的交房单，以及一份可编辑的 AI 交房复核备忘录。

## 真实样例

样例日 `2026-11-30`、5 间客房：

- **2 间临近入住**：103 提前到店，14:40 入住；101 15:30 入住。
- **1 间返工**：102 上次验收失败，镜面水渍；重新验收后保留 2 次检查。
- **1 间可交房**：101 必要项全部通过、验收通过。
- **1 间重复签到**：105 前台有两条同名入住记录，核对后才能交房。
- **104 次日入住**，用于看长剩余时间和待清洁状态。

样例结果是本地规则的实际计算，不是效果图；落地页、工作台、单房页、打印页和导出共用同一份 `build_report()` 结果。

## 跑起来

```powershell
uv sync --locked
uv run python -m room_turn demo
uv run python -m room_turn web --port 8000
```

打开 `http://127.0.0.1:8000`。数据库默认 `data/room-turn.db`，可用 `ROOM_TURN_DB` 覆盖；设置默认 `data/settings.json`，可用 `ROOM_TURN_SETTINGS` 指向隔离文件；验收照片写 `data/photos`，单张上限 5 MB。

## 主流程

1. **今日客房**按入住时间排序，显示剩余时间、清洁进度、验收次数和阻塞项。
2. 点单房进入分区清单，逐项「通过 / 未通过」；每一项都记检查人和时间。
3. 主管提交验收：通过转「待交房」，不通过转「返工」并保留记录。
4. 重复签到、必要项未过、验收未过都会阻塞交房；前台确认后锁定清单。
5. 打印交房单，导出 CSV / Markdown；历史日单从 `/app/records` 回看。
6. 需要复核时点「AI 复核今日交房」：先看发送范围，再由只读工具核对阻塞房，输出风险等级、解释和可编辑处置备忘录；保存走 revision，旧页面 409 不丢输入。

## 页面

| 页面 | 路径 | 用途 |
| --- | --- | --- |
| 落地页 | `/` | 用途与真实样例结果 |
| 工作台 | `/app` | 打开样例日、建空白日、CSV 导入、最近日单 |
| 今日客房 | `/app/sessions/{id}` | 按入住紧迫度排房、房间状态与阻塞 |
| 单房交接 | `/app/sessions/{id}/rooms/{room_id}` | 分区清单、验收、返工、重复签到、交房 |
| 交房单 | `/app/sessions/{id}/handover` | 可打印的当日交付记录 |
| 复核前确认 | `/app/sessions/{id}/review` | 发送范围、模型配置和边界确认 |
| AI 交房复核 | `/app/reviews/{id}` | 风险判断、阻塞解释、工具轨迹、可编辑备忘录；`.md` 导出 |
| CSV / Markdown | `/app/sessions/{id}/handover.csv`、`.md` | 可复核导出 |
| 交房记录 | `/app/records` | 新日单与旧版 CSV 记录 |
| AI 助手 | `/app/assistant` | 文本 → 房间/检查字段草稿，人工核对后导入 |
| 模型设置 | `/app/settings/ai` | 用户自己的 Base URL、模型、Key |
| 帮助 | `/help` | 五步流程、失败恢复、数据与照片位置 |

## 数据与异常

- SQLite 保存整张日单和 `revision`；写入在 `BEGIN IMMEDIATE` 中比较后整快照提交。
- 旧页面提交过期 revision 返回 409「页面已更新」，不静默覆盖。
- 必要项未完成时提交「通过」验收返回 400；重复签到未核对时交房返回 400。
- 已交房房间的清单、验收和交房字段锁定；需要返工请新建日单。
- Alembic 从空库建到 `0001`，也能从旧版 `records` 表升级并保留旧记录。

## 工程

FastAPI + Jinja + SQLite + SQLAlchemy + Alembic + Pydantic + Typer，Python ≥3.10。分层为 `domain/`、`app/`、`ports/`、`adapters/`、`iface/`；Web、CLI、测试和导出共用 `domain/handover.py`。

```powershell
uv run ruff check .
uv run mypy room_turn
uv run pytest
uv run alembic upgrade head
```

## AI 边界

助手通过 OpenAI 兼容的 `/chat/completions` 提取 `rooms`、`checks`、`now` 字段候选，每条标「待确认」；导入仍走 `state_from_csv()` 的校验。未配置、鉴权失败、限流、超时或 JSON 不合法时保留原文，用户可手填继续；不用本地规则假装 AI。Key 以 Fernet 密文本机保存，页面只显示末四位；CI 不调用第三方模型。

v0.1.6 的交房复核再往前走一步，但仍然是只读：`day_context → blocked_rooms → room_context → handover_basis → finish` 最多 5 步，工具只接受今日台账里的 `room_id`，拒绝文件路径、SQL、URL 和未登记房间。风险下限由领域层强制：有阻塞至少 high，临近入住至少 medium，全部已交房才 none；模型不能把返工房说成可交房。发送范围只含房态、时间和阻塞，不含客人联系方式、备注原文、照片、Key 或设置文件。复核备忘录保存走 `expected_revision`，旧页面 409 会保留本次输入并回填当前 revision；导出 Markdown。真实模型 Key、真实门店试用和现场质量核验未在本仓库验证。

## 已知边界

- 本地单机版，无多门店账号、角色权限、门锁、OTA 或支付；身份与偏好存 `data/settings.json`。
- 样例是合成种子，不是真实住客或门店数据；真实用户试用、弱网和实体打印机尚未实测。
- 验收照片是本机文件，未接对象存储或云端备份；分享版导出不含照片二进制。

## 界面证据

截图由 Playwright + Edge、按真实 CSS 视口截取。v0.1.3 的 18 张见 `assets/shots/`，指标与 SHA-256 见 `assets/evidence/room-turn-v0.1.3-ui.json`；v0.1.5 新增设置页桌面 1280 初始/保存/刷新和手机 390 保存后共 4 张，指标见 `assets/evidence/room-turn-v0.1.5-settings.json`。v0.1.6 新增今日客房、复核前确认、AI 复核、保存后、409、恢复后、手机 390 共 7 张，指标见 `assets/evidence/room-turn-v0.1.6-review-ui.json`。检查清单见 `docs/UI-EVIDENCE.md`，同提交 CI 与 Release 资产见 `docs/RELEASE-EVIDENCE-v0.1.6.md`。

## 许可

MIT。

## 作者

罗之之 · GitHub [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · 15071889700

v0.1.6 新增四项 AI 交房复核能力：规划、判断、解释、可编辑处置备忘录；四个只读工具最多 5 步，风险下限由领域层强制，保存走 revision 并在 409 时保留输入，支持 Markdown 导出。本版不替代现场验房，不自动交房。
v0.1.5 补包级 mypy CI 与设置页保存/刷新证据；设置 POST 303 到 `?saved=1`，刷新后提示消失、称呼和单位保留。业务逻辑与 v0.1.4 相同，v0.1.3 的 18 张业务截图继续有效。
v0.1.4 仅修正署名、联系方式和版本元数据；业务逻辑与 v0.1.3 相同，原有截图继续作为界面证据。
