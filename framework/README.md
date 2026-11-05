# 调用硬，采纳软：代码框架

<img src="../assets/lang-zh-active.svg" width="200" height="60" alt="简体中文（当前）">
<a href="README.en.md"><img src="../assets/lang-en-link.svg" width="200" height="60" alt="Switch to English"></a>

这是一份**框架示例**，不是我们线上跑的代码。它按真实系统的思路从零重写，只保留结构；线上的完整规则、来源清单、地址和密钥都不在这里。

```text
framework/
├── hooks/
│   ├── gate_core.py            门禁规则：哪些命令要先查文档
│   ├── claude_code_adapter.py  接 Claude Code 的 PreToolUse / PostToolUseFailure
│   └── settings.example.json   钩子配置示例
├── kb-gateway/
│   ├── kb_gate.py              SSH 强制命令：白名单 + 身份 + 上下文成本日志
│   └── passages_skeleton.py    返回带出处的原文片段；search() 留空，接你自己的索引
├── rules/
│   └── kb-call-rule.example.md 给 AI 看的规则文字
└── tests/
    └── test_gate.py
```

## 试一下

只用 Python 标准库：

```bash
python3 framework/tests/test_gate.py
```

把 `settings.example.json` 里的路径改掉，合并进 `~/.claude/settings.json`，再准备一个叫 `kb-query` 的命令查你自己的文档。回滚：删掉这两条钩子。

## 一个请求怎么走

```mermaid
flowchart LR
    A["AI 要跑命令"] --> B{"风险命令，或<br/>之前失败过？"}
    B -- 否 --> E["执行"]
    B -- 是 --> C["拒绝，并提示先查文档"]
    C --> D["AI 查询<br/>SSH 白名单 + 身份日志"]
    D --> F["AI 读原文<br/>自己判断采不采纳"]
    F --> E
```

门禁只看“查了没有”，不读答案，也不检查 AI 有没有照做。

## 已知缺口

- 命令以 `; echo EXIT:$?` 结尾时退出码是 0，门禁看不到失败。`test_known_gap_exit_code_hidden_by_suffix` 记录了这个行为。
- 正则只看命令文字，`bash -s < script` 里的内容看不到，文字里提到 `sed -i` 也可能误拦。
- 只管终端命令，文件编辑工具和托管的联网搜索不在范围内。
- 查询成功不代表查到了对的内容，更不代表 AI 用对了。这三件事要分开验证。

## 验证到什么程度

这份代码跑过单元测试，也用模拟的钩子 JSON 测过适配器，但**没有在真实会话里长期运行**。上面的匹配规则只是示例，直接照搬会有漏拦和误拦。
