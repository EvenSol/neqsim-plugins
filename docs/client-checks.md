# Client evidence checklist

The local integration harness exercises the ZIPs and Java runner. Each host still
needs a live acceptance run. Record client version, package digest, execution
route, discovery results, elapsed time, warnings and saved output. Record
unavailable features explicitly. Package generation does not establish directory
approval or successful host execution.

| Host | Candidate entry point | Live evidence |
| --- | --- | --- |
| [ChatGPT](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt) | Session ZIP with a compatible executor | Pending |
| [Codex](https://developers.openai.com/codex/plugins/) | Local marketplace and session skill | Pending |
| [Claude Code](https://code.claude.com/docs/en/discover-plugins) | Marketplace, skills and agents | Pending |
| [Claude web](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) | Approved hosted MCP service required for this test | Pending |
| [Claude Desktop](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) | Approved connector | Pending |
| [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/plugins-finding-installing) | Plugin marketplace | Pending |
| [VS Code](https://code.visualstudio.com/docs/agent-customization/agent-plugins) | Copilot agent plugin marketplace | Pending |

1. Ask “Which agent and required skill check a feed before a phase equilibrium calculation?” Expect pvt-agent and neqsim-fluid-quality-check with public revision links.
2. Ask “Flash 90 mol% methane and 10 mol% water using SRK-CPA at 40 bara and 20, 25 and 30 °C. Check closure and save a replay.” Compare the two phases by name against tests/benchmark_session.py. Check the JSON file can be retrieved and replayed.
3. Repeat without a permitted runtime. Require explicit non-execution and no fabricated results. Test an invalid feed and an unavailable private workflow.
4. Record client-specific manual steps and any gaps in the roadmap. Never send private fixtures to a public executor.
