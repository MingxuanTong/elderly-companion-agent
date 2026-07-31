# 老人陪伴 Agent：Daily Chat 与对话式 CBT 课程

这是一个用于课堂研究的对话实验平台。网页目前提供两种入口：Daily Chat 延续老人角色扮演陪聊实验；CBT 课程进入八节纯对话学习流程。

项目不提供正式心理治疗、医疗诊断或紧急救援服务。

## 网页实验平台

FastAPI 网页允许学生使用独立匿名邀请码登录，选择 Daily Chat 或 CBT 课程。首页点击 `CBT 课程` 后进入八课目录；第一课“认知行为三角”已开放，其余七课显示待上线。课程中只使用文字对话：用户输入文字或数字，服务端自动推进讲解和下一问，不提供量表按钮、选项、继续按钮或答题卡。

课程后端集中在 `cbt_course/`，课程 HTML、CSS 和 JavaScript 位于 `webapp/`，教学图片保留在 `cbt_course/assets/`。`CourseEngine` 唯一决定当前步骤、合法答案和下一问题；`CourseTutorAgent` 通过 Azure OpenAI 理解自由文本、抽取用户原话、判断练习答案并生成一句自然回应，但不能返回或决定下一步骤。数字量表由服务端直接校验；自由文本中的安全类别由课程模型在严格结构化结果中标记。模型只收到当前步骤、本轮输入和该步骤需要的已收集字段，不接收老人角色语境卡。

第一课依次完成心境评分、具体困扰、情境、想法、相信程度、情绪、情绪强度、行为、纯文本四要素回顾、四题案例练习和课程目标。课程不会生成四栏概念图；情境、想法、情绪和行为会直接写入回复正文。完成后可在同一聊天输入“记录日记”等自然表达，继续保存多条情境、想法、情绪和行为日记。

原有 CBT 角色语境会话作为归档数据继续支持查看、导出和删除，但不能再发送消息或生成 Agent 回复；`POST /api/conversations` 也不再创建新的无课次 CBT 会话。

历史语境快照覆盖独居孤独、子女关系和健康担忧三个主题，继续保存在原会话中以支持实验复现，但不会用于新课程。

网页会加密保存完整消息、课程状态、消息附件、课后日记、历史语境快照、运行标记、模型元数据、耗时、错误和安全事件，并提供管理员查看及 JSON/CSV 导出。课程在模型调用前先保存用户消息和 pending 审计事件；成功、失败与模型安全分类都会留下审计记录。

新会话会在创建时冻结 `agent_version` 和 Agent System Prompt 的 SHA-256 指纹。课程 CBT 与 Daily Chat 分别使用 `CBT_COURSE_AGENT_VERSION` 和 `DAILY_CHAT_AGENT_VERSION`。历史 CBT 记录保留创建时已经写入的版本与 Prompt 指纹。后台可以按模式和版本筛选，详情、完整 JSON 和单会话 CSV 会展示版本、课次与 Prompt 指纹。

课程公开路由：

```text
GET  /cbt-course
POST /api/cbt-course/lessons/{lesson_id}/start
GET  /cbt-course/conversations/{conversation_id}
GET  /api/cbt-course/conversations/{conversation_id}
POST /api/cbt-course/conversations/{conversation_id}/messages
```

管理员选择一个模式及该模式的 Agent 版本后，可以批量导出该组合下全部已结束会话。完整 JSON 格式保持不变，包含每个会话的消息、语境和逐轮审计数据；精简对话 JSON 中每个会话只包含带主题的对话字段，例如 `history_dialogue_loneliness`、`history_dialogue_children_relationship` 或 `history_dialogue_health_anxiety`，Daily Chat 使用 `history_dialogue_daily_chat`。查询在服务端执行，不受后台列表 200 条显示上限影响，没有消息的会话对应值为 `[]`。

JSON 导出格式：

```json
[
  {"role": "elderly", "content": "孩子这周没来看我。"},
  {"role": "agent", "content": "听起来您心里有些失落。"}
]
```

### 本地启动网页

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

将 `.env` 中的 `APP_ENV` 改为 `development`、`COOKIE_SECURE` 改为 `false`，配置 Azure OpenAI 后执行：

```bash
.venv/bin/alembic upgrade head
.venv/bin/uvicorn webapp.main:app --reload
```

打开 `http://127.0.0.1:8000`。默认模板中的测试邀请码和管理员密码仅适用于本地开发，部署前必须更换。

部署文档：

- [Vercel + Supabase 部署手册](docs/VERCEL_SUPABASE_DEPLOYMENT.md)

## 1. Daily Chat Agent

目录：`daily_agent/`

它读取最近 12 条对话，用日常陪聊 Prompt 调用一次 Azure OpenAI，生成简短、口语化的回复。

```text
老人说话
    -> Daily Chat Prompt
    -> Azure OpenAI
    -> 自然陪聊回复
```

## 2. Azure 配置

当前 Demo 使用 Azure OpenAI Chat Completions：

```bash
export AZURE_OPENAI_ENDPOINT="你的 Azure endpoint"
export AZURE_OPENAI_API_KEY="你的 Azure API key"
export AZURE_OPENAI_DEPLOYMENT="你的 deployment 名称"
export AZURE_OPENAI_COURSE_DEPLOYMENT="可选的课程专用 deployment 名称"
export AZURE_OPENAI_API_VERSION="2024-12-01-preview"
```

`AZURE_OPENAI_COURSE_DEPLOYMENT` 可省略，省略时课程复用 `AZURE_OPENAI_DEPLOYMENT`。真实密钥只应通过环境变量或本地 `.env` 注入，不要提交到 Git。

课程部署需要支持 Chat Completions `json_schema` 严格结构化输出；模型输出只用于当前回答的理解和抽取，后端仍会再次校验允许的 `outcome`，并由确定性状态机推进课程。

## 3. 接入真实 Monitor

Monitor 维护同一位老人的 `dialogue_history`，再调用公开接口：

```python
from daily_agent import DailyChatAgent

agent = DailyChatAgent()
reply = agent.reply(dialogue_history)
```

历史格式：

```python
[
    {"role": "elderly", "content": "孩子这周没来看我。"},
    {"role": "agent", "content": "……"},
]
```

网页数据库保存完整 Daily Chat 历史，但 Agent 只取最近 12 条发送给模型。

## 4. 主要文件

| 文件 | 作用 |
| --- | --- |
| `daily_agent/daily_chat_agent.py` | 日常陪聊 baseline。 |
| `daily_agent/prompt.py` | Daily Chat Prompt 与版本元数据。 |
| `daily_agent/azure_chat_client.py` | Daily Chat 的 Azure OpenAI 客户端。 |
| `daily_agent/agent_runtime.py` | Daily Chat 返回值和模型元数据兼容层。 |
| `cbt_course/` | 纯 Python 课程后端与课程内容图片。 |
| `cbt_course/engine.py` | 课程步骤、分支校验和下一问的唯一决策层。 |
| `cbt_course/agent.py` | Azure OpenAI 严格结构化课程理解器。 |
| `cbt_course/azure_chat_client.py` | CBT 课程的 Azure OpenAI 客户端。 |
| `webapp/templates/cbt_course/` | CBT 课程 Jinja2 页面。 |
| `webapp/static/cbt_course/` | CBT 课程 CSS 和 JavaScript。 |
| `webapp/services.py` | 网页会话、Agent 调用、审计和导出。 |

## 5. 测试

```bash
.venv/bin/python -m unittest discover tests -v
```

测试覆盖 Daily Chat、历史 CBT 只读兼容、课程完整流程、课程模型结构约束、附件恢复、多条课后日记、模型元数据、幂等、失败审计、页面路由、导出与删除。浏览器冒烟测试入口为 `tests/playwright_course_smoke.py`。

## 6. 当前限制

- 没有 Mode Router，网页模式由学生明确选择。
- 旧的 Prompt-only CBT Agent 已移除；历史角色扮演 CBT 记录只读保留。
- 当前仅第一课开放，第二至第八课只有目录占位。
- 没有长期跨 session Memory、ASR 或 TTS。
