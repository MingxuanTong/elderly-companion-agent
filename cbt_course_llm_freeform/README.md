# 自由 LLM 主导 CBT 课程

这是与现有 `cbt_course` 隔离的实验实现。第一课由 LLM 根据完整的本课程对话历史自由推进；服务端只解析附件与完成控制标记，并负责持久化和审计。

本包不会被默认应用加载。需要实验性接入时，只把 `webapp/main.py` 中的路由导入改为：

```python
from cbt_course_llm_freeform.router import register_course_routes
```

现有模板、API 路径、数据库表和 `/cbt-course-assets` 静态资源挂载保持不变。由其他课程实现创建的记录在本实现中只读。未完成课程固定报告 0% 和“LLM 自由引导”，完成后报告 100%。

运行包内测试：

```powershell
.venv\Scripts\python.exe -m unittest discover cbt_course_llm_freeform\tests -v
```
