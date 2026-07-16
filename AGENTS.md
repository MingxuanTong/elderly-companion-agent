# AGENTS.md

本文件是本仓库中所有 Agent 的长期工作上下文。开始任务、恢复任务或对话被清空后，必须先完整阅读本文件，再执行任何修改。

## 1. 项目目标

这是一个用于课堂研究的“老人陪伴 Agent”实验项目，包含两种对话方式：

- `DailyChatAgent`：自然、简短的日常陪聊 baseline。
- `CBTAgent`：维护 CBT 对话状态，根据 Situation、Automatic Thought、Emotion、Behavior、Maintaining Cycle 选择阶段和 Skill。

项目已经从命令行实验扩展为 FastAPI 网页实验平台。学生通过匿名邀请码登录，扮演老年人与 Agent 对话；研究人员在管理员后台查看并导出实验数据。

当前项目用于系统测试和课堂角色扮演，不是正式心理治疗、医疗诊断或紧急救援服务。

## 2. 当前产品行为

### 学生端

1. 使用独立匿名邀请码登录。
2. 确认实验数据记录告知。
3. 选择 `Daily Chat` 或 `CBT`。
4. CBT 会话会随机分配一张老年人语境卡。
5. 学生阅读语境卡后，以老人身份逐轮对话。
6. 会话可结束、恢复查看或删除。

### CBT 语境卡

当前包含：

- `loneliness`
- `children_relationship`
- `health_anxiety`

最重要的不变量：

- 语境卡只展示给扮演老人的学生。
- 语境卡不得拼接到 CBT Agent 的 system prompt、user prompt 或模型请求中。
- Agent 只能依据学生实际发送的消息进行状态判断。
- 数据库必须保存 `scenario_id`、版本和加密后的语境快照，以便复现实验。

### 管理员端

- 按参与者、模式、语境、日期和状态筛选会话。
- 查看完整对话、CBT Trace、模型元数据、耗时、错误和安全事件。
- 导出单个会话的 JSON 或 CSV。
- 删除会话，并记录管理员审计日志。

## 3. 代码结构

```text
azure_chat_client.py       Azure OpenAI Chat Completions 客户端与模型元数据
agent_runtime.py           AgentTurnResult、ChatCompletionResult 兼容层
daily_agent/               Daily Chat Agent
cbt_agent/                 CBT 状态、阶段管理、Skills 和 Prompt
run_experiment.py          原始命令行实验入口
elderly_simulator.py       老人模拟器
llm_evaluator.py           LLM 实验评分器

webapp/main.py             FastAPI 页面与 API 路由
webapp/services.py         会话、消息、Agent 调用、审计和导出服务
webapp/models.py           SQLAlchemy 数据模型
webapp/security.py         Argon2、会话签名、CSRF、AES-GCM 加解密
webapp/scenarios.py        只展示给学生的 CBT 语境卡
webapp/templates/          Jinja2 页面
webapp/static/             原生 JavaScript 与 CSS

migrations/                Alembic 数据库迁移
tests/                     Agent 与网页测试
deploy/                    Nginx 配置
docker-compose.yml         FastAPI、PostgreSQL、Nginx 部署
docs/ECS_DEPLOYMENT.md     阿里云 ECS 部署说明
```

## 4. 数据与安全约束

- Azure API Key、数据库密码、加密密钥和管理员密码只能通过环境变量或 `.env` 注入。
- 永远不要提交、打印或在回复中暴露 `.env` 与任何真实密钥。
- `.env.example` 只能包含占位值。
- 邀请码在数据库中使用 Argon2 哈希保存。
- 消息正文、CBT 状态、语境快照、Trace 和错误详情使用 AES-GCM 加密保存。
- 浏览器不得直接调用 Azure OpenAI；所有模型调用必须经过服务端。
- 模型调用前先持久化用户消息和 pending 审计事件。
- 成功、失败、超时和安全拦截都必须产生可追踪的 `TurnEvent`。
- 同一会话需要幂等键和串行处理，避免重复消息或 CBT 状态错乱。
- 数据库保存完整历史，但传给模型时保持现有上下文窗口：Daily Chat 最近 12 条，CBT 最近 8 条。
- 应用日志只能记录匿名 participant ID、conversation ID、request ID 和状态，不记录聊天正文。

## 5. Agent 行为约束

- 保持现有公开接口兼容：`agent.reply(dialogue_history) -> str`。
- 网页侧丰富结果通过 `reply_turn()` 和 `AgentTurnResult` 提供。
- 修改 CBT 逻辑时必须保留并验证：
  - Safety 优先级最高。
  - 同一健康焦虑主题不会无限追问恐惧示例。
  - CBT 技术术语不得直接暴露给老人。
  - 回复保持自然、简短、像耐心晚辈，而不是输出分析报告。
  - CBT 的 `last_state`、`last_formulation` 和 `DialogueProgress` 可序列化、恢复。
- 新增语境时，只能修改学生侧语境数据和展示，不得让 Agent 偷看语境。
- 不要把本项目描述为医疗产品或让 Agent 作出诊断。

## 6. 本地开发

### 首次安装

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

本地 `.env` 至少应使用：

```dotenv
APP_ENV=development
DATABASE_URL=sqlite:///./roleplay_chat.db
COOKIE_SECURE=false
```

同时配置 Azure OpenAI endpoint、API key、deployment 和 API version。不要把实际值写入文档。

### 数据库迁移

```bash
.venv/bin/alembic upgrade head
```

### 启动网页

```bash
.venv/bin/uvicorn webapp.main:app \
  --host 127.0.0.1 \
  --port 8000 \
  --reload \
  --env-file .env
```

访问：

- 学生端：`http://127.0.0.1:8000/`
- 管理员端：`http://127.0.0.1:8000/admin`
- 健康检查：`http://127.0.0.1:8000/healthz`

不要假设网页服务仍在运行。恢复任务时应先检查端口或健康检查，再决定是否启动；不要重复占用 8000 端口。

### 命令行实验

```bash
python3 run_experiment.py --mode daily_chat --persona lonely_daily --turns 5 --agent daily_chat
python3 run_experiment.py --mode cbt_support --persona health_anxiety --turns 5 --agent cbt
```

## 7. 验证要求

任何代码修改后至少执行：

```bash
.venv/bin/python -m unittest discover tests -v
```

当前回归测试覆盖原始 Agent 行为以及网页的邀请登录、同意、语境分配、语境隔离、状态恢复、加密、幂等、失败审计、页面路由、导出与删除。

涉及不同层级时还应执行：

- Python 语法：`.venv/bin/python -m compileall -q agent_runtime.py azure_chat_client.py daily_agent cbt_agent webapp tests`
- JavaScript 语法：`node --check webapp/static/app.js`
- 迁移：在临时空数据库执行 `alembic upgrade head`。
- 页面：检查 `/healthz`、登录页、CBT 语境确认页和管理员详情页。
- 部署：有 Docker 环境时执行 `docker compose config` 和镜像构建。

测试必须特别证明：

- CBT 语境卡在刷新和重启后保持不变。
- 语境卡文本没有进入模型消息。
- Daily Chat 不创建 CBT 语境卡。
- CBT 状态能在新 Agent 实例中恢复。
- 模型成功、错误和安全拦截都有审计记录。
- 不同邀请码不能读取彼此会话。

## 8. 修改与 Git 规则

- 工作区可能包含用户尚未提交的实现，先运行 `git status --short`，不得覆盖或丢弃现有修改。
- 未经用户明确要求，不执行 `git reset --hard`、`git checkout --`、删除数据库或删除用户数据。
- 不修改与当前需求无关的文件。
- 数据模型变化必须新增或更新 Alembic migration，并验证空库升级。
- API 行为变化必须同步测试和 README/规格文档。
- 保持环境变量模板、Docker 配置、运行文档三者一致。
- 不因为追求“重构整洁”而破坏原始命令行实验接口。

## 9. Spec-Driven Development 方向

用户希望后续使用 Spec-Driven Development（SDD）形式开发。

当前阶段只要求先建立本 `AGENTS.md`；尚未创建正式 SDD 目录与模板。后续用户确认后，优先采用：

- 中文为主。
- Spec Kit 兼容结构。
- 严格的“先规格、后实现”门禁。
- 每个功能先明确需求、用户场景、接口/数据影响、验收条件，再生成 plan 和 tasks。

在正式 SDD 文档建立后，应以规格为需求真相来源，并在本节加入对应入口链接。

## 10. 对话清空后的恢复流程

新 Agent 或清空上下文后的 Agent 必须按以下顺序恢复：

1. 完整阅读根目录 `AGENTS.md`。
2. 阅读 `README.md` 和与任务相关的文档。
3. 执行 `git status --short`，确认现有未提交修改。
4. 使用 `rg` 定位相关入口、测试和数据模型，不凭记忆重写。
5. 如果任务与网页运行有关，检查 `/healthz` 或 8000 端口，不假设服务仍在运行。
6. 如果任务涉及 Azure，只检查变量是否存在，不输出变量值。
7. 修改前确认不会违反“语境卡不得传给 Agent”等关键不变量。
8. 完成后运行与风险相匹配的测试并报告结果。

## 11. 与用户协作方式

- 默认使用中文交流。
- 先给结果，再说明关键实现和验证情况。
- 对能够从仓库发现的事实先检查文件，不询问用户。
- 产品偏好、SDD 门禁或会显著改变实现的选择，优先使用 Question UI 提问；Question UI 不可用时再用一句简短问题确认。
- 用户要求实现时应完成安全范围内的实现和验证，而不是只给建议。
- 用户要求诊断时先说明原因，不在未授权情况下扩大修改范围。
