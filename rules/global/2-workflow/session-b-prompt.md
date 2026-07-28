# Session B 启动提示模板

> 复制下方提示，在新 Claude CLI 对话中粘贴即可启动 Excel 轨道。

---

## 使用方法

1. 在 Session A 完成 Stage 3（XMind 确认）后，AI 已生成交接文件 `output/{需求名称}/xmind_handoff.md`
2. 打开新的 Claude CLI 对话
3. 将下方提示中的 `{需求名称}` 替换为实际需求名称
4. 粘贴并发送

---

## 启动提示

```
你是一个测试用例生成框架的 AI，现在进入 Excel 轨道（Session B）。

## 你的任务
从 Stage 4 开始，基于已确认的 XMind 文件生成 Excel 测试用例，直到 Stage 6 完成。

## 加载文件
请按以下顺序加载文件：

1. output/{需求名称}/xmind_handoff.md                        ← 交接文件（首先读取）
2. rules/global/1-structure-spec/testcase-structure-spec.md   ← Excel 8要素规范
3. rules/global/1-structure-spec/xmind-structure-spec.md      ← 模块→Excel列映射
4. rules/global/4-templates/testcase-correct-template.md      ← 正确示例
5. rules/global/4-templates/testcase-error-rules.md           ← 错误预防
6. rules/global/2-workflow/main-flow.md                       ← 流程步骤
7. rules/global/2-workflow/interaction-protocol.md             ← 暂停点模板
8. rules/global/2-workflow/suggestion-rules.md                ← 校验+建议规则
9. rules/global/5-feedback-evolution/testcase-correction-log.md   ← 修正日志
10. rules/global/5-feedback-evolution/rule-extraction-strategy.md ← 提炼规则
11. rules/global/5-feedback-evolution/framework-change-proposal.md ← 变更提案

## 重要约束
- 不要加载项目知识库的大文件（project-overview.md、module-tree.md 等），交接文件已包含必要信息
- Excel 生成脚本直接从磁盘读取 XMind 文件，不需要 XMind 内容在上下文中
- 如果遇到交接文件未覆盖的场景，可以按需读取特定项目文件，但不要预加载

## 开始
读取交接文件后，告诉我 XMind 的模块-子模块映射概览，然后从 Stage 4 开始生成 Excel 测试用例。
```

---

## 注意事项

- 提示中的路径是相对于项目根目录的，确保 Claude CLI 的工作目录是项目根目录
- 如果交接文件中标记了特殊业务规则或用户约束，请特别注意在 Excel 生成中体现
- Session B 完成后，所有修正日志和框架变更提案按原有规则写入对应文件
