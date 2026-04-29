# 多智能体协作看板需求文档

## 1. 背景

用户当前同时使用多个命令行智能体工具，包括 Claude Code、OpenCode、Codex CLI、Gemini CLI，并通过 CCB（Claude Code Bridge）实现跨智能体通信。现有工作流主要发生在终端、tmux pane、各 CLI 会话和 CCB 消息队列中，缺少一个统一的 Web 可视化界面来观察和控制这些智能体。

本项目目标是构建一个本地运行的 Web 看板，以 Claude Code 作为主控 agent，Codex、OpenCode、Gemini CLI 作为协作 agent，通过 CCB 作为运行时和通信底座，实现任务交互、状态展示、通信过程可视化、token 使用展示和健康监控。

Hermes 暂不纳入本阶段范围。

## 2. 目标

### 2.1 产品目标

- 提供一个本地 Web UI，统一展示 Claude Code、Codex、OpenCode、Gemini CLI 的状态。
- 支持从 Web UI 向任意 agent 发送消息。
- 支持以 Claude Code 为主控，通过 CCB 触发跨 agent 协作。
- 展示 agent 间消息发送、回复、处理中状态和错误状态。
- 展示 token 使用概览和趋势图。
- 提供自动化页面测试和健康监控能力。

### 2.2 技术目标

- 在 macOS 上验证并使用 CCB 作为 agent runtime。
- 使用端口 `18787`，避免与其他本地应用冲突。
- 后端使用 FastAPI 封装 CCB CLI。
- 前端使用单页 React + Chart.js，无构建步骤，便于快速运行。
- 提供 Playwright E2E 测试脚本，自动验证页面核心功能。
- 提供健康监控脚本，定期探测 API 响应并写入日志。

## 3. 范围

### 3.1 本阶段包含

| 模块 | 内容 |
|---|---|
| CCB 集成 | 安装和验证 CCB，配置 `.ccb/ccb.config` |
| Agent 管理 | Claude、Codex、OpenCode、Gemini 四个 agent |
| Web 看板 | Agent 状态卡片、实时活动流、token usage、token chart |
| 消息发送 | 从 Web UI 调用 `/api/agents/{name}/ask` |
| 异步回复轮询 | 解析 `ccb ask` 的 job id，通过 `ccb pend` 轮询回复 |
| 运行控制 | 提供 `POST /api/ccb/start` 启动 CCB runtime |
| 测试 | Playwright E2E 测试，覆盖 API、页面、tab、图表、console error |
| 监控 | `monitor.py` 定期探测 API，日志写入 `logs/` |

### 3.2 暂不包含

- Hermes agent 接入。
- 真实 token 成本精确统计。
- Claude Code Hooks 对 subagent 的实时捕获。
- 持久化数据库。
- 多用户鉴权。
- 云端部署。
- CCB daemon 的内部协议重写。

## 4. 角色与 Agent 定义

### 4.1 Agent 列表

| Web 名称 | CCB Agent 名 | Provider | 角色 |
|---|---|---|---|
| Claude Code | `claude` | `claude` | 主控、任务拆解、调度入口 |
| Codex CLI | `codex` | `codex` | 代码实现、审查、深度推理 |
| OpenCode | `opencode` | `opencode` | 本地实现、工具执行、辅助开发 |
| Gemini CLI | `gemini` | `gemini` | 外部视角、方案补充、研究分析 |

### 4.2 CCB 配置

项目级配置文件：

```text
.ccb/ccb.config
```

当前配置：

```text
claude:claude; codex:codex, gemini:gemini; opencode:opencode
```

含义：

- `claude` 是 Claude Code 主控 agent。
- `codex`、`gemini`、`opencode` 是协作 agent。
- CCB 负责在 tmux 中启动和管理对应 provider。

## 5. 用户故事

### 5.1 查看全局状态

作为用户，我希望打开 `http://localhost:18787` 后，能看到所有 agent 是否在线、使用的模型、provider 和当前状态，以便快速判断系统是否可用。

验收标准：

- 页面显示 4 个 agent card。
- Claude Code 单独位于 Master Controller 区域。
- Codex、OpenCode、Gemini 位于 Specialist Agents 区域。
- 每个 card 显示 online/offline 状态。

### 5.2 从 Web UI 发送消息

作为用户，我希望能在任意 agent card 中输入消息并发送，以便不切换终端也能与 agent 交互。

验收标准：

- 点击 SEND 后调用 `POST /api/agents/{name}/ask`。
- Activity Feed 中出现 ask 事件。
- 如果 CCB 返回 job id，看板显示 processing 状态。
- 如果 `ccb pend` 获取到 reply，看板显示 reply 内容。
- 如果 agent 未知，返回 404。

### 5.3 观察跨 agent 通信

作为用户，我希望当我让 Claude Code 向 Codex 或 Gemini 发送任务时，看板能够展示消息链路和回复情况。

验收标准：

- Activity Feed 能展示 from、to、type、message。
- CCB 异步提交标记不被误认为最终回复。
- 后端应继续轮询 `ccb pend` 获取真实回复。

### 5.4 查看 token 使用情况

作为用户，我希望看到各 agent 的 token 使用概览和趋势图，以便了解资源消耗。

验收标准：

- Token Usage tab 展示各 agent 的 input/output 总量。
- Token Chart tab 展示各 agent 的趋势折线图。
- 图表渲染不能依赖缺失的 Chart.js date adapter。
- 页面 console 不应出现 chart 相关 error。

当前阶段 token 数据为模拟数据，后续应接入真实来源。

### 5.5 页面自动测试

作为开发者，我希望有脚本自动检查页面和 API 功能，以便每次修改后快速发现问题。

验收标准：

- `python3 tests/e2e_test.py` 能运行。
- 覆盖 API、页面渲染、agent cards、tabs、token usage、token chart、console error。
- 测试通过时显示 `ALL TESTS PASSED`。

### 5.6 响应监控

作为开发者，我希望有后台监控脚本定期探测服务健康，以便发现卡死或接口异常。

验收标准：

- `python3 monitor.py` 每 15 秒探测一次。
- 探测 `/api/agents`、`/api/ccb/status`、`/api/tokens`、`/api/events`。
- 连续 3 次失败时打印 ALERT。
- 日志写入 `logs/monitor_YYYYMMDD.log`。

## 6. 功能需求

### 6.1 后端 API

#### GET `/api/agents`

返回所有 agent 状态。

响应字段：

- `agents`: agent 状态对象。
- `timestamp`: 当前服务时间。

#### GET `/api/agents/{name}`

返回单个 agent 状态。

未知 agent 返回 404。

#### POST `/api/agents/{name}/ask`

向指定 agent 发送消息。

请求体：

```json
{
  "message": "hello",
  "from_agent": "user"
}
```

行为：

1. 写入 ask event。
2. 调用 `ccb ask {name} {message}`。
3. 从 stdout 中解析 `job=`。
4. 使用 `ccb pend {name} 1` 每 3 秒轮询。
5. 获取 `reply:` 后写入 reply event。
6. 轮询超时后写入 still processing 状态。

#### GET `/api/ccb/status`

返回 CCB runtime 状态。

#### POST `/api/ccb/start`

尝试启动 CCB runtime。

#### GET `/api/events`

返回最近事件。

参数：

- `limit`: 默认 50，最大 200。

#### GET `/api/events/stream`

SSE 事件流，当前用于未来实时推送能力。

#### GET `/api/tokens`

返回 token history 和 totals。

当前为模拟数据。

### 6.2 前端页面

页面地址：

```text
http://localhost:18787
```

主要区域：

- 顶部状态栏。
- Master Controller 卡片。
- Specialist Agents 卡片网格。
- 右侧 tab 面板。
- Activity Feed。
- Token Usage。
- Token Chart。

### 6.3 CCB 启动

一键启动脚本：

```bash
./run.sh
```

行为：

1. 检测 `tmux` session `ccb-dashboard` 是否存在。
2. 不存在则执行：

```bash
tmux new-session -d -s ccb-dashboard "ccb"
```

3. 轮询 `ccb ping claude` 等待 daemon 就绪。
4. 启动 uvicorn 服务。

## 7. 非功能需求

### 7.1 运行环境

- macOS。
- Python 3.10+。
- tmux。
- CCB v6+。
- Codex、Gemini、OpenCode CLI 已安装。
- 浏览器支持现代 JS。

### 7.2 端口

服务固定端口：

```text
18787
```

### 7.3 可维护性

- 后端保持单文件 FastAPI，便于快速迭代。
- 前端保持单文件 React 原型，避免构建链复杂度。
- 后续稳定后可以拆分为正式前后端工程。

### 7.4 可观测性

- 监控脚本输出 JSON 日志。
- E2E 测试截图输出到 `/tmp/e2e_test_final.png`。
- 浏览器 console error 纳入测试失败条件。

## 8. 当前已知问题

### 8.1 Claude Code 内部 subagent 暂不可见

当前看板只能通过 CCB 层看到 agent 进程、ask、pend、reply 状态，不能实时穿透 Claude Code 内部的 Task tool、subagent start/stop、tool call。

后续方案：接入 Claude Code Hooks。

需要新增：

- hook forwarder 脚本。
- Claude settings hook 配置。
- 后端事件 ingest API。

### 8.2 Token 数据是模拟值

当前 token history 用随机数据初始化，并在 reply 后追加模拟值。

后续方案：

- Claude Code：解析 stream-json 或 hook payload。
- Codex：接入 OTel 或 session 日志。
- Gemini：接入 OTel。
- OpenCode：解析 session 或 CLI 输出。

### 8.3 CCB 异步回复可能长时间 running

当目标 agent 忙或 provider 未真正处理任务时，`ccb pend` 可能长期显示：

```text
status: running
reply:
```

当前策略：看板显示 processing 或 still processing，不将 `[CCB_ASYNC_SUBMITTED]` 当作最终回复。

### 8.4 `/api/agents` 响应较慢

该接口会对多个 agent 执行 `ccb ping`，耗时可能超过 5 秒。监控脚本已将该接口超时时间调到 15 秒。

后续方案：

- 缓存 agent status。
- 后台定时刷新，API 直接返回缓存。
- 降低页面轮询压力。

## 9. 测试需求

### 9.1 API 测试

必须验证：

- `/api/agents` 返回 200。
- agent 数量为 4。
- `/api/ccb/status` 返回 200。
- `/api/events` 返回 200。
- `/api/tokens` 返回 200。
- token history 非空。
- token totals 覆盖 4 个 agent。

### 9.2 浏览器测试

必须验证：

- 页面 title 正确。
- heading 可见。
- 4 个 agent card 渲染。
- Activity Feed / Token Usage / Token Chart 三个 tab 可见。
- Token Usage 有条形数据。
- Token Chart 有 canvas。
- Chart 渲染无 console error。
- Activity Feed 区域可见。

### 9.3 监控测试

必须验证：

- `monitor.py` 启动后能打印 OK。
- 日志写入 `logs/monitor_YYYYMMDD.log`。
- API 故障时能记录失败。

## 10. 后续路线图

### Phase 1：稳定当前 MVP

- 修复 CCB 启动/停止 UX。
- 优化 `/api/agents` 性能。
- 增加前端错误提示 toast。
- 将服务和监控状态显示在页面上。

### Phase 2：Claude Code Hooks 接入

- 捕获 `PreToolUse`、`PostToolUse`。
- 捕获 `SubagentStart`、`SubagentStop`。
- 展示 subagent 树和工具调用时间线。

### Phase 3：真实 token 统计

- Claude/Codex/Gemini/OpenCode 分别接入真实 usage 数据。
- 将 token 数据持久化。
- 增加按时间范围过滤。

### Phase 4：消息链路可视化

- 增加 agent communication graph。
- 展示 from/to、job id、status、latency。
- 支持查看完整 CCB job history。

### Phase 5：工程化

- 拆分前端工程。
- 引入 SQLite 持久化。
- 增加配置页面。
- 增加本地权限控制。

## 11. 运行命令

### 启动

```bash
cd /Users/chaos/Documents/trae_projects/multiagent-dashboard
./run.sh
```

### 访问

```text
http://localhost:18787
```

### 测试

```bash
python3 tests/e2e_test.py
```

### 监控

```bash
python3 monitor.py
```

### 停止

```bash
lsof -ti:18787 | xargs kill -9 2>/dev/null
pgrep -f "monitor.py" | xargs kill -9 2>/dev/null
tmux kill-session -t ccb-dashboard 2>/dev/null || true
```

## 12. 验收标准

项目达到当前阶段可用状态需要满足：

- CCB 在 macOS 上可启动。
- Dashboard 运行在 `18787`。
- Web UI 可以展示 4 个 agent。
- Web UI 可以向 `claude`、`codex`、`opencode`、`gemini` 发消息。
- Activity Feed 能展示 ask/status/reply/error。
- Token Usage 和 Token Chart 不为空。
- E2E 测试全部通过。
- Monitor 能记录健康状态。
