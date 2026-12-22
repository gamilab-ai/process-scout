# Process Scout

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-gamilab-ai-process-scout-66aa2fad/badge.svg)](https://www.tensorblock.co/mcp/servers/github-gamilab-ai-process-scout-66aa2fad)

Process Scout by Gami Lab finds the business processes your company runs on its own. After you say yes, Claude reads your company folder read only with its own file tools, works out which processes exist, who runs them (a person, an AI assistant or an automation) and how, checks the evidence and maps them against a library of 102 business processes in 8 areas: Marketing, Sales, Customer Service, Operations and Administration, Product and Service Delivery, Finance and Accounting, HR and Hiring, and Legal and Compliance. You get a coverage score, the main gaps with evidence and a processes file you can give to your AI agents. It asks you only about what your files cannot tell. With no folder to read, Process Scout maps your company from 5 short questions in the chat.

## Install

In Claude Code:

```
/plugin marketplace add gamilab-ai/process-scout
/plugin install process-scout-folder@gamilab-ai
```

On claude.ai and in Cowork, add Process Scout from the plugin directory and connect its Process Scout connector from the plugin's Connectors tab. The connector needs no sign in.

In OpenAI Codex:

1. Add the remote read only MCP connector `https://mcp.gamilab.ai/mcp` (no sign in required) in your Codex MCP settings (`~/.codex/config.toml`).
2. Copy `skills/process-scout/` from this repository into `~/.codex/skills/process-scout/` (or `~/.agents/skills/process-scout/`), restart Codex, open your company folder, and ask: "Map my company's processes".

## Use it

Open your company folder in Claude Code, Cowork, or OpenAI Codex and ask something like "Map my company's processes" or "Where does work get stuck in my company?". In Claude Code you can also type `/process-scout-folder:process-scout`.

1. Process Scout asks one question before it reads anything. You can name folders or files to skip.
2. Your assistant reads the folder read only, reports progress area by area and shows your map: the coverage score, the score per area, what it found with the file and line behind each finding, the top 3 gaps and one step for today.
3. It asks at most 3 short questions about what the files could not show. You can skip any of them.
4. If you agree, it saves two files in a `process-scout` folder inside your company folder: `MAP.md` (the full map and your answers, so it never asks twice) and `PROCESSES.md` (how your company runs its processes, for people and AI agents).
5. From the menu under the map you can search further, see the full map, work on one process with its guide or get a draft question for a teammate.

### 5-question mode

In a chat without a folder, or when you prefer that no file is read, you answer 5 questions (what the company does, daily tools, who handles what, the biggest bottleneck, where documents live) and get a coverage score, your main bottleneck area, the top 3 gaps and one step for today.

## What the plugin contains

- One skill, `process-scout`, with three reference pages: the investigation method, the scoring rules and the format of the two saved files. It is plain text instructions for Claude and Codex. The plugin contains no scripts, programs, hooks or installers, and it does not ask your assistant to download or run anything.
- One remote connector, Process Scout, at `https://mcp.gamilab.ai/mcp`. It provides the library of 102 processes, the guide for each process, the 5-question diagnosis, teammate question drafts and the data policy. It is read only and stateless.

## Data

Folder scan: your assistant reads your files inside your own Claude or Codex account, only after you say yes, and never changes, moves or deletes them. Your files, the map and your answers stay on your computer. Process Scout never uploads company files, file names, process findings or map contents to Gami Lab or anyone else. The only files it writes are `process-scout/MAP.md` and `process-scout/PROCESSES.md`, and only after you agree; they name roles, never people, and hold no contact details, amounts or message contents. It skips files with passwords, keys or tokens. In the folder scan, the connector receives only the language and the names or IDs of library processes, never anything from your folder.

5-question mode: the plugin sends only the text of each tool call to `https://mcp.gamilab.ai/mcp`: your 5 answers, a process name or ID, or a teammate's first name or role for a draft (the draft is never sent). The server is read only and stateless: it does not store your answers, does not read or upload files, and does not send emails or messages. It keeps technical logs without company content or personal data, limited to a closed list of fields: channel (anthropic, openai or direct), language (en or pl), method, tool name, status, protocol version, server version and the date in UTC.

There is no sign in and no account. Process Scout is free.

## Learn more

About Process Scout and Gami Lab: https://gamilab.ai/process-scout/?utm_source=github&utm_medium=readme&utm_campaign=world_fala4_github

Privacy Policy: https://gamilab.ai/privacy/
Terms of Service: https://gamilab.ai/terms/
Support: https://gamilab.ai/support/ or support@gamilab.ai
