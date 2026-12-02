# Room Turn v0.1.6

## 新增

- **AI 交房复核**：今日客房页新增「AI 复核今日交房」。先确认发送范围，再读取今日客房台账，输出风险等级、阻塞解释和可编辑的「交房处置备忘录」。
- **四项能力**：规划（最多 5 步只读工具）、判断（有阻塞至少 high、临近入住至少 medium、全部已交房才 none）、解释（先插入领域层事实）、生成（可保存、可导出 Markdown）。
- **只读工具**：`day_context`、`blocked_rooms`、`room_context`、`handover_basis`、`finish`；`room_context` 只接受今日台账里的 `room_id`。
- **发送范围**：只发房态、入住时间、必要项进度和阻塞；不发客人联系方式、备注原文、照片、Key 或设置文件。
- **revision 保存**：旧页面 409 保留本次编辑并回填当前 revision，可直接再次保存。

## 验证

- 36/36 本地测试通过；ruff 通过；mypy 21 个源文件 0 问题；`uv lock --check`、`uv sync --locked`、Alembic upgrade head 通过。
- 7 张 Edge 截图：今日客房、发送范围确认、AI 复核、保存后、409、恢复后、手机 390；全部无横向溢出。
- 两条确定性工具分支：有问题样例 5 步，全部已交房 2 步。
- 代码、证据、CI、tag 和 Release 见 `docs/RELEASE-EVIDENCE-v0.1.6.md`。

## 边界

UI 证据使用本地 OpenAI 兼容测试桩，不是真实语言模型。真实模型 Key、真实门店用户、现场房间状态、客人到店、照片、清洁质量、弱网和实体打印机未验证；复核不自动交房。
