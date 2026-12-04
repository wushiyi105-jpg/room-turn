# 变更记录

## 0.1.11 · 2026-12-04

- D2：`claim_attempt` 增加显式执行者 owner，执行者身份只来自本次执行令牌，不再从数据库快照的 `lease_owner` 继承；活跃租约下第二执行者直接冲突，过期才可接管。
- 执行者令牌不写入持久化 payload；paused/cancelled 清租约；`save_task` 用同一令牌做运行态回写门禁；`drive` 不再用进程内锁串行化租约判定。
- 新增 `tests/test_lease_owner.py`：A 持租约时 B 重载后零推进、到期接管与旧 owner 回写拒绝、失败/取消释放、attempts 预算。远端 CI 结果见本 tag JUnit。


## 0.1.10 · 2026-12-03

- D1 任务页暂停/失败表单改为提交 `/resume`，advance 在暂停态先做恢复状态转换，按钮不再静默无效。
- D2 模型调用前抢占改为带 owner 的租约 CAS：未到期租约拒绝第二个执行者，过期租约才可接管；只有持有者能续租或写运行态结果。
- D3 `/reconfirm` 绑定页面配置指纹并展示旧/新目的地与模型；页面打开后配置再变返回 409，不再自动采用最新配置。
- D4 复核结果 ID 改为由 task_id 决定的稳定值，column-map 完成态补写引用且保存幂等。
- D5 任务页截图改为同提交 uvicorn 真实路由 + SQLite 持久化任务 + Playwright 实际访问，记录 URL、任务 ID 与动作状态。
- 版本 0.1.10。## 0.1.9 · 2026-12-03

- C1 重放检查点新增工具名、规范化参数和源版本绑定；复用前逐项比对，参数不一致直接拒绝，避免跨任务或改参后误用旧结果。
- C10 完成态与固定结果 ID 按同一顺序落库；config-map 增加“结果已写、引用未写”恢复路径，任务页可补引用且不重跑模型；取消任务不再被复核入口自动改回运行。
- 回归覆盖重放元数据、暂停后真实 `/resume` 端点和完成态补引用；版本 0.1.9。

## 0.1.8 · 2026-12-03

- 按 Codex C1–C10 复验整改：工具执行改为显式注入，避免并发任务串线；模型调用前在数据库抢占执行权并预留 attempt，失败调用也计入 8 次预算；恢复、取消、配置指纹和确认页过期校验补齐。
- 复核完成时先落结果再写完成态，任务 ID 派生固定结果 ID，重复恢复不会重复生成复核单；任务页恢复真实产品用语和返回路由，补 1280/768/390/360 截图。
- 版本 0.1.8。

## 0.1.7 · 2026-12-03

- 按 R2 增加可恢复的 AI 复核任务：每次模型/工具调用成功即写 `records`（kind=`room-task`）检查点；进程退出或请求中断后从第一个未完成调用继续，已完成的工具步骤不重复执行。
- 任务支持暂停恢复、取消、幂等键（台账 id + revision）、并发 `version` 条件写、8 次成功模型调用/15 分钟预算；目的地/模型/Key 指纹变化停在 `config_changed`。
- 按 R4 把模型调用移入线程池，避免同步 httpx 阻塞 FastAPI 事件循环。
- 按 R8 在确认页和任务页显示本次请求目的地主机与模型名。
- 版本 `0.1.6 → 0.1.7`。

## 0.1.6 · 2026-12-02

- 新增四项 AI 交房复核：规划（最多 5 步只读工具）、风险判断（领域层强制下限）、业务解释（先插入领域事实）、可编辑交房处置备忘录（保存走 revision，409 保留输入，支持 Markdown）。
- 新增 `day_context`、`blocked_rooms`、`room_context`、`handover_basis`、`finish` 五个工具；`room_context` 只接受今日台账里的 `room_id`，拒绝文件路径、SQL、URL、未登记房间和多余参数。
- 新增复核前发送范围确认页，只发送房态、入住时间、必要项进度和阻塞；不发送客人联系方式、备注原文、照片、Key 或设置文件。
- 新增 `/app/sessions/{id}/review`、`POST /app/sessions/{id}/review`、`/app/reviews/{id}`、`POST /app/reviews/{id}/memo`、`/app/reviews/{id}.md`；旧页面保存 409 后回填当前 revision，可直接再次保存。
- 新增 `tests/test_review.py` 4 条复核测试，总计 36 条；新增 7 张同提交 Edge 截图（今日客房、确认、复核、保存、409、恢复、手机 390），全部无横向溢出。
- 新增两条确定性工具分支证据：有问题样例 5 步（`day_context → blocked_rooms → room_context → handover_basis → finish`），全部已交房 2 步（`day_context → finish`）。
- 本地 36/36、ruff、mypy 21 源文件、`uv lock --check`、`uv sync --locked`、Alembic upgrade head 通过；版本同步 `pyproject.toml`、`uv.lock`、`PRODUCT` 和页脚。
- 边界：真实模型 Key、真实门店用户、现场房间状态、客人到店、照片和清洁质量未验证；UI 使用本地 OpenAI 兼容测试桩；不自动交房。

## 0.1.5 · 2026-12-01

- 包级 mypy 加入 dev 依赖与 CI：`uv run mypy room_turn`，20 个源文件 0 问题；修复 `PRODUCT` 收窄、状态字典推断、旧 CSV 字段和上传文件联合类型等 9 个类型错误。
- 设置页保存改为 POST 303 到 `/app/settings?saved=1`，GET 显示「设置已保存；刷新后仍会保留当前称呼和单位。」；去掉查询串刷新后提示消失，称呼和单位保留。
- 新增 `ROOM_TURN_SETTINGS`，截图和测试可指向隔离设置文件，不覆盖本机 `data/settings.json`。
- 新增 4 张同提交 Edge 截图：1280 初始 / 保存后 / 刷新后、390 保存后，全部 `scrollWidth <= clientWidth`；15 项检查全为 true，见 `assets/evidence/room-turn-v0.1.5-settings.json`。
- 同步 README 作者为签名映射的「罗之之 · 15071889700」，与 `pyproject.toml`、`PRODUCT` 和帮助页一致。
- 本地 32/32、ruff、mypy、`uv sync --locked`、Alembic upgrade head 通过；业务逻辑、数据库迁移和导出格式未变。
- 发布证据见 `docs/RELEASE-EVIDENCE-v0.1.5.md`：master/tag CI、4 张截图哈希与 174,925 bytes 证据包下载复算。

## 0.1.4 · 2026-12-01

- 署名补丁：按 `signature-map.md` 将作者从 `小米` 修正为 `罗之之`，补充联系方式 `15071889700`。
- 同步 `README.md`、帮助页、`PRODUCT` 配置、`pyproject.toml` 作者、`uv.lock` 和页面测试断言。
- 业务逻辑、数据库迁移、导出格式和测试集未变；v0.1.3 的 18 张截图继续作为界面证据。

## 0.1.3 · 2026-11-30

- 新增「今日客房」周转型工作台：按入住紧迫度排房，显示剩余时间、清洁进度、验收次数、返工和重复签到；单房页跑分区清单、验收、返工与交房。
- 必要项未通过、验收未通过、重复签到未核对都会阻塞交房；已交房房间锁定，需返工请新建日单。
- 新增可打印交房单与 `handover.csv` / `handover.md`；打印页含交房人、时间、未交房原因和签字位。
- SQLite 整快照 + `revision` 比较提交：旧页面 409「页面已更新」，验收/交房错误返回 400。
- 新增验收异常照片上传：PNG/JPG/WebP、单张 ≤ 5 MB，本机 `data/photos` 保存并在记录中回到原照片。
- Alembic `0001` 改为幂等建表，旧 `records` 表升级保留；支持 `ROOM_TURN_DB`。
- 样例 5 间房：103 早到、102 验收失败、105 重复签到；101 可交房，104 次日入住。
- 新增 31 个本地测试（领域、Web、CLI、日期、迁移、照片和 revision 冲突）；18 张 Edge 截图全部无横向溢出。
- 边界：真实用户、弱网、实体打印机未实测；样例是合成种子。

## 0.1.1 · 2026-11-29

- 新增独立模型设置页 `/app/settings/ai`：OpenAI 兼容 Base URL、模型名、Key；Key 以 Fernet 密文本机保存，页面只显示末四位。
- 保存配置不请求模型；测试连接才发一次最小请求，失败码进页面。
- AI 助手改为真实模型适配器：只提出字段候选，每条标“待确认”；无模型/超时/JSON 错误保留原文，不再用本地规则假装 AI。
- 工作台顶部显示最近处理摘要，并加入“让 AI 帮我填”入口。
- CI 使用 `set -o pipefail`，pytest 失败码不被 `tee` 吞掉；同提交 JUnit 写入 job summary 和公开日志。
- 边界：真实模型连接与真实用户试用仍需你用自己的 Key/真实任务验证；不以开发者 Key 代验。

## 0.1.0 · 2026-11-28

- 首个可运行版本：客房交接主流程、Web 工作台、CLI、SQLite 持久化与导出。
- 样例：3 间不可交房。
