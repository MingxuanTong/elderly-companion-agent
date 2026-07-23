# 老人陪伴 Agent：Daily Chat 与 LLM CBT 对比 Demo

这是一个面向课堂角色扮演研究的老人陪伴 Agent 实验原型，主要用于测试面向老年人场景的 CBT 对话平台。参与者根据系统提供的角色信息，模拟老年人的身份和说话方式，与 Agent 进行多轮对话，帮助研究团队观察和评估平台的对话表现。项目同时比较两种回复方式：

```text
Daily Chat Agent：用日常陪聊 Prompt 直接生成回复
LLM CBT Agent：用完整 CBT Prompt 直接生成回复
```

项目不提供正式心理治疗、医疗诊断或紧急救援服务。

## 网页实验平台

FastAPI 网页允许学生使用独立匿名邀请码登录，选择 Daily Chat 或 CBT。CBT 会话开始前会随机展示一张老年人语境卡；语境卡只展示给扮演者，绝不会发送给 Agent。

当前九张 CBT 语境卡覆盖独居孤独、子女关系和健康担忧三个主题，每个主题各有三种角色设定。语境卡使用 CCD 启发的微型角色结构，包含生活背景、触发事件、当时想法、深层担忧、心里规则、情绪、应对方式和可用线索。页面使用自然语言而非 CBT 技术术语展示这些内容；学生仍需每轮只透露一到两个信息，让 Agent 仅依据实际对话逐步探索。

在角色语境页点击“退出本次实验”会永久删除刚创建的会话，不会在实验首页或研究数据中保留空会话。

网页会加密保存完整消息、语境快照、运行标记、模型元数据、耗时、错误和安全事件，并提供管理员查看及 JSON/CSV 导出。管理员的单会话 JSON 下载直接返回与 Agent `dialogue_history` 一致的完整对话数组；单会话 CSV 包含会话与消息字段。网页中的模式值仍为 `cbt`，但实际调用的是 `LLMCBTAgent`。

每个会话还会在创建时冻结 `agent_version` 和 Agent System Prompt 的 SHA-256 指纹。CBT 与 Daily Chat 分别使用 `CBT_AGENT_VERSION` 和 `DAILY_CHAT_AGENT_VERSION`，两套版本互不影响；修改对应 Prompt 或实现逻辑时，应递增对应环境变量（例如将 `cbt-v1` 改为 `cbt-v2`）。后台可以按模式和版本筛选，详情、完整 JSON 和单会话 CSV 会展示版本与 Prompt 指纹。每一轮审计事件另存实际运行时版本，因此跨部署恢复的会话仍可识别各轮差异。原有“对话 JSON”继续保持纯 `dialogue_history` 数组，供 Agent 接口直接复用。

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
- [阿里云 ECS 部署手册](docs/ECS_DEPLOYMENT.md)

## 1. 当前实验闭环

```text
Elderly Simulator
    -> Daily Chat Agent 或 LLM CBT Agent
    -> 完整对话历史
    -> LLM Evaluator
    -> 实验报告
```

命令行入口是 `run_experiment.py`，输出完整对话和 Evaluator 的 JSON 评分。

## 2. 两个 Agent 的区别

### Daily Chat Agent

目录：`daily_agent/`

它读取最近 12 条对话，用日常陪聊 Prompt 调用一次 Azure OpenAI，生成简短、口语化的回复。

```text
老人说话
    -> Daily Chat Prompt
    -> Azure OpenAI
    -> 自然陪聊回复
```

### LLM CBT Agent

目录：`llm_cbt/`

它读取最近 8 条对话，用一个完整的 CBT System Prompt 调用一次 Azure OpenAI：

```text
老人说话与最近对话
    -> LLM CBT System Prompt
    -> Azure OpenAI
    -> 自然陪伴回复
```

Prompt 要求模型在多轮对话中按顺序完成一个小循环：接住具体事件、理解最先出现的判断、探索更深担忧、寻找已说事实中的证据和例外、形成替代看法，最后再商量一个当天可做的小行动。

这是 Prompt-only 实现：不再包含 Python `CBTState`、formulation、阶段图、StageManager、SkillSelector 或跨轮 Agent 状态。管理员后台也不会显示结构化 CBT 阶段 Trace，只记录 `llm_prompt_only` 实现标记、模型元数据和安全事件。

高风险关键词仍会在调用模型前被服务端拦截，优先提示联系身边可信任的人或当地急救人员。

## 3. Azure 配置

当前 Demo 使用 Azure OpenAI Chat Completions：

```bash
export AZURE_OPENAI_ENDPOINT="你的 Azure endpoint"
export AZURE_OPENAI_API_KEY="你的 Azure API key"
export AZURE_OPENAI_DEPLOYMENT="你的 deployment 名称"
export AZURE_OPENAI_API_VERSION="2024-12-01-preview"
```

真实密钥只应通过环境变量或本地 `.env` 注入，不要提交到 Git。

## 4. 命令行运行

### Daily Chat

```bash
python3 run_experiment.py \
  --mode daily_chat \
  --persona lonely_daily \
  --turns 5 \
  --agent daily_chat
```

### LLM CBT

```bash
python3 run_experiment.py \
  --mode cbt_support \
  --persona health_anxiety \
  --turns 5 \
  --agent llm_cbt
```

保存实验记录：

```bash
python3 run_experiment.py \
  --mode cbt_support \
  --persona health_anxiety \
  --turns 10 \
  --agent llm_cbt > experiment_result.txt
```

可用 persona：

```text
lonely_daily
loneliness
children_relationship
health_anxiety
```

## 5. 接入真实 Monitor

Monitor 维护同一位老人的 `dialogue_history`，再调用公开接口：

```python
from daily_agent import DailyChatAgent
from llm_cbt import LLMCBTAgent

agent = LLMCBTAgent()  # 或 DailyChatAgent()
reply = agent.reply(dialogue_history)
```

历史格式：

```python
[
    {"role": "elderly", "content": "孩子这周没来看我。"},
    {"role": "agent", "content": "……"},
]
```

`LLMCBTAgent` 本身无可变对话状态；只要传入历史即可恢复上下文。网页数据库保存完整历史，但 Agent 只取最近 8 条发送给模型。

## 6. 主要文件

| 文件 | 作用 |
| --- | --- |
| `run_experiment.py` | 命令行实验入口。 |
| `daily_agent/daily_chat_agent.py` | 日常陪聊 baseline。 |
| `llm_cbt/llm_cbt_agent.py` | Prompt-only LLM CBT Agent、上下文转换和安全拦截。 |
| `llm_cbt/prompt.py` | LLM CBT System Prompt。 |
| `elderly_simulator.py` | 用 Azure 扮演老人。 |
| `llm_evaluator.py` | 用 Azure 对完整对话评分。 |
| `azure_chat_client.py` | Azure OpenAI Chat Completions 客户端。 |
| `webapp/services.py` | 网页会话、Agent 调用、审计和导出。 |

## 7. 测试

```bash
.venv/bin/python -m unittest discover tests -v
```

测试覆盖 LLM CBT 单次模型调用、Prompt 约束、8 条上下文窗口、安全拦截、网页语境隔离、无 Agent 状态、模型元数据、幂等、失败审计、页面路由、导出与删除。

## 8. 当前限制

- 没有 Mode Router，模式由学生或命令行参数明确选择。
- LLM CBT 的推进完全依赖 Prompt 和最近 8 条对话，不提供确定性的 Python 阶段门禁。
- 没有长期跨 session Memory、ASR 或 TTS。
- Simulator 也是 LLM，严格可复现的 A/B 实验仍应使用固定老人脚本或固定输入。
