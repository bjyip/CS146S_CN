# 教程自学实验

这里是中文教程的自学改编，不是 2025 或 2026 原作业目录。只想读原理时回到[教程首页](../../README.md)。

会前端、想动手做 AI 应用？走[前端转 AI 应用开发](frontend-to-ai.md)：复用 Week 2 网页和 Qwen 接口，独立完成候选确认、保存和知识引用；也可先跑其中的无 Key 实验。

## 离线实验

从仓库根目录运行，需要 Python 3.10+，建议使用已配置的 3.12。不需要 Poetry、API Key 或 Ollama。

```powershell
python -X utf8 -B Tutorial/chapters/pratic/ai_app_lab.py all
python -B -m unittest discover -s Tutorial/chapters/pratic -p test_ai_app_lab.py -v
```

第一条显示检索、保存与恢复、选学扩展三个场景，第二条运行确定性测试。这些结果验证本地流程，不代表真实模型会做出同样的决策。

## 远程 API 练习

在 PowerShell 中，从仓库根目录进入自学目录。已有可用的 Conda 环境时先激活，不必重复新建。

```powershell
Set-Location Tutorial/chapters/pratic
python --version
poetry install --no-interaction
```

在运行脚本的终端环境中设置 `ZAI_API_KEY` 和 `ZAI_MODEL`，模型可用时例如 `glm-5.2`。不要把真实密钥填进 Git 已跟踪的 `week1/.env`。联网前先确认账户权限、调用预算与数据政策；不上传真实笔记或提交密钥。依赖表中的 Python `ollama` 包不等于安装或启动 Ollama 服务，这组脚本不需要服务或本地模型。

```powershell
poetry run python week1/k_shot_prompting.py
```

它会实际请求智谱，成功匹配时输出 `SUCCESS`，不匹配可能重试，当前最多五次尝试。如果预算不足以覆盖五次，不运行这条命令，改做离线实验。随后可按需运行同目录的 `chain_of_thought.py`、`tool_calling.py`、`rag.py` 或 `reflexion.py`。单题通过只说明这次结果符合对应判据。

## 贯穿项目：行动项提取器

这是[第 03 章规格练习](../03-context-spec.md#可运行检查点从规格到行动项项目)之后的起点，不是完整项目。先运行 `workflow` 观察固定候选如何获批、写入和核对，再按[第 10 章里程碑](../10-capstone.md#2-五个交付里程碑)扩展。

```powershell
python -X utf8 -B Tutorial/chapters/pratic/ai_app_lab.py workflow
```

预期：未获批返回 `needs_approval`；回执丢失后重新核对返回 `reconciled`，再次执行返回 `already_saved`。CLI 在同一进程演示，离线测试另起子进程复核。实际网页与真实提取从 [Week 2](week2/README.md) 起步，Week 2 本身不保存行动项。

| 接下来做什么 | 对应章节与证据 |
| --- | --- |
| 用可核对规则替换固定假数据，补上无任务和拒绝条件 | [01](../01-llm-prompting.md)、[03](../03-context-spec.md)：先写预期，再看输出与规则是否一致 |
| 将模型限制在生成候选，保留确认和保存边界 | [02](../02-coding-agent.md)、[04](../04-mcp-oauth.md)：记录调用和拒绝，不把模型回复当授权 |
| 加入真实评测、失败回归和恢复记录 | [07](../07-testing-review.md)、[09](../09-delivery-operations.md)：区分模型失败、规则降级与已保存结果 |

这个起点不包含完整 CRUD、真实模型评测、OAuth 或生产级回滚，不能据此勾选综合项目的全部里程碑。
