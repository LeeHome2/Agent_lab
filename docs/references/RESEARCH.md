# Research references

Prior design discussion identified these references; this document records design inspiration, not a fresh audit of upstream versions, availability or licenses. Recheck upstream at the time of reuse. Prefer original assets; verify code and asset licenses separately and retain notices.

| Reference | What to investigate |
| --- | --- |
| https://github.com/atlassian-labs/roving-office | Isometric office, Agent Office Protocol, provider-neutral activity and simulation |
| https://github.com/clawprowl/clawprowl | R3F scene and adapter/state patterns |
| https://github.com/bagidea/bagidea-office | Windows desktop wallpaper integration and compatibility |
| https://github.com/chainofdive/ravenclaw | Persistent project context and execution continuity |
| https://github.com/vfarcic/dot-agent-deck | CLI agent runtime and task management |
| https://github.com/microsoft/data-formulator | Data exploration and analysis history |
| https://github.com/ruc-datalab/DeepAnalyze | Data science workflow |
| https://news.hada.io/topic?id=37556 | Codex workflow and tool integration |
| https://news.hada.io/topic?id=37550 | Always-on agents: inbox, timers, context |
| https://news.hada.io/topic?id=37359 | Verification-first agent development |
| https://news.hada.io/topic?id=36776 | Lightweight home infrastructure |

Avoid importing entire runtimes or artwork blindly. Current priority is an independent static mock frontend, not a dependency on an upstream office or a new agent framework.
