# Hard on the call, soft on the conclusion: code framework

<a href="README.md"><img src="../assets/lang-zh-link.svg" width="200" height="60" alt="切换到简体中文"></a>
<img src="../assets/lang-en-active.svg" width="200" height="60" alt="English (current)">

This is a **framework example**, not the code we run. It was rewritten from scratch to keep only the structure. The full production rules, source list, addresses and keys aren't here.

```text
framework/
├── hooks/
│   ├── gate_core.py            Gate rules: which commands need a docs lookup first
│   ├── claude_code_adapter.py  Connects to Claude Code PreToolUse / PostToolUseFailure
│   └── settings.example.json   Example hook config
├── kb-gateway/
│   ├── kb_gate.py              SSH forced command: allowlist, identity, context cost log
│   └── passages_skeleton.py    Returns raw passages with sources; search() is a stub for your own index
├── rules/
│   └── kb-call-rule.example.md Rule text for the AI to read
└── tests/
    └── test_gate.py
```

## Try it

It uses only the Python standard library:

```bash
python3 framework/tests/test_gate.py
```

Change the paths in `settings.example.json`, merge it into `~/.claude/settings.json`, and provide a command called `kb-query` that searches your own docs. To roll back, remove the two hooks.

## How a request flows

```mermaid
flowchart LR
    A["AI wants to run a command"] --> B{"Risky, or<br/>failed earlier?"}
    B -- no --> E["Run it"]
    B -- yes --> C["Denied, with a hint to check docs"]
    C --> D["AI queries<br/>SSH allowlist + identity log"]
    D --> F["AI reads the source<br/>and decides for itself"]
    F --> E
```

The gate only checks whether a query happened. It doesn't read the answer or check whether the AI followed it.

## Known gaps

- A command ending in `; echo EXIT:$?` exits 0, so the gate never sees the failure. `test_known_gap_exit_code_hidden_by_suffix` records this behavior.
- The regexes only see command text. They can't see inside `bash -s < script`, and mentioning `sed -i` in plain text can cause a false denial.
- Only terminal commands are covered. File edit tools and hosted web search are out of scope.
- A successful query doesn't mean the right content came back, let alone that the AI used it correctly. These need separate verification.

## How far this has been verified

The code has passed its unit tests, and the adapter was tested with simulated hook JSON, but it **hasn't run long-term in real sessions**. The matching rules are only examples, so copying them as they are will cause both misses and false denials.
