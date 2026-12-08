# Process Scout

Process Scout by Gami Lab scans your company folder on its own, in read-only mode, and finds the business processes your company runs. With your permission it reads the folder, works out which processes exist, who runs them (a person, an assistant or an automation) and how, checks the evidence and builds a map of 102 business processes in 8 areas with a coverage score. It asks you only about what your files cannot tell. When there is no folder to read, Process Scout maps your company from 5 short questions in the chat instead.

## Install

In Claude Code:

```
/plugin install process-scout --marketplace gamilab-ai/process-scout
```

## Use it

Open your company folder in Claude Code or Cowork and ask something like "Map my company's processes" or "Where does work get stuck in my company?". You can also type `/process-scout:process-scout`.

1. Process Scout asks for your permission before it reads anything. You can name folders or files to skip.
2. It asks for the email you used to sign up at https://gamilab.ai/process-scout/ and sends you a one-time code. Process Scout is free.
3. It scans the folder read only, reports progress area by area and shows your map: the coverage score, what it found with evidence, the main gaps and what you can automate first.
4. From the menu under the map you can search further, see the full map, take the next step on one process or send feedback. Your answers are remembered, so it never asks twice.

The results stay in a `czujka` folder inside your company folder: the map, your answers and a processes file you can point your AI agents to.

### 5-question mode

In a chat without a folder, when you prefer that no file is read, or before you sign up, Process Scout uses its connector instead: you answer 5 questions (what the company does, daily tools, who handles what, the biggest bottleneck, where documents live) and get a coverage score, your main bottleneck area, the top 3 gaps and one step for today. From there you can open a guide for any of the 102 processes or get a draft message to a teammate (the draft is never sent).

## What the plugin contains

- One skill, `process-scout`, that tells Claude when to scan the folder and when to use the 5 questions.
- The local engine in `skills/process-scout/engine/`: the same signed Process Scout package that https://gamilab.ai/process-scout/ installs on your computer, unchanged. The file `PROCESS_SCOUT_RELEASE.json` names the release and the SHA-256 of every engine file. It needs Python 3. In the plugin the engine's own updater is switched off: new versions arrive only as new plugin versions.
- One remote connector, Process Scout, at `https://mcp.gamilab.ai/mcp`, used only in the 5-question mode. On claude.ai and in Cowork, connect it from the plugin's Connectors tab. No sign in is needed for it.

The plugin has no hooks and installs nothing outside the plugin. Besides the `czujka` results folder, the engine keeps only your sign-in session in `~/.config/aibl/` in your home folder.

## Data

Folder scan: your files, your answers and your map stay on your computer. Process Scout never uploads company files, file names, process names or map contents to Gami Lab or anyone else. Your AI assistant reads the files on your own AI account. Gami Lab receives only what the Privacy Policy lists for the local skill: your sign-in email and the one-time code, the Process Scout version and usage dates (first and last day of use, week numbers, the date of your first map and of your first next-step answer). Feedback is sent only if you write it and confirm the exact preview.

5-question mode: the plugin sends only the text of each tool call to `https://mcp.gamilab.ai/mcp`: your 5 answers, a process name or ID, or a teammate's first name or role. The server is read only and stateless: it does not store your answers, does not read or upload files, and does not send emails or messages. It keeps technical logs without company content or personal data, limited to a closed list of fields: channel (anthropic, openai or direct), language (en or pl), method, tool name, status, protocol version, server version and the date in UTC.

Privacy Policy: https://gamilab.ai/privacy/
Terms of Service: https://gamilab.ai/terms/
Support: https://gamilab.ai/support/ or support@gamilab.ai
