# 老人陪伴 Agent：Daily Chat 与 LLM CBT 对比 Demo

这是一个面向课堂角色扮演研究的老人陪伴 Agent 实验原型，比较两种回复方式：

```text
Daily Chat Agent：用日常陪聊 Prompt 直接生成回复
LLM CBT Agent：用完整 CBT Prompt 直接生成回复
```

项目不提供正式心理治疗、医疗诊断或紧急救援服务。

## 网页实验平台

FastAPI 网页允许学生使用独立匿名邀请码登录，选择 Daily Chat 或 CBT。CBT 会话开始前会随机展示一张老年人语境卡；语境卡只展示给扮演者，绝不会发送给 Agent。

网页会加密保存完整消息、语境快照、运行标记、模型元数据、耗时、错误和安全事件，并提供管理员查看及 JSON/CSV 导出。管理员的单会话 JSON 下载直接返回与 Agent `dialogue_history` 一致的完整对话数组；CSV 继续包含会话与消息字段。网页中的模式值仍为 `cbt`，但实际调用的是 `LLMCBTAgent`。

CBT 对话采用类似 ChatGPT 的流式展示：浏览器只提交本轮老人消息，服务端从数据库恢复最近 8 条历史，以 System Prompt 发起一次 Azure OpenAI Chat Completions 流式调用，并把文本分片实时传给页面。生成完成后，服务端才将完整 Agent 回复加密保存并完成 `TurnEvent` 审计；断流、模型错误和安全拦截同样会留下审计记录。每轮仍只有一次模型调用，流式展示不会让语境卡进入模型请求。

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

阿里云 ECS、PostgreSQL、Nginx、HTTPS 和 OSS 备份步骤见 [ECS 部署手册](docs/ECS_DEPLOYMENT.md)。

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
    -> 流式自然陪伴回复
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
