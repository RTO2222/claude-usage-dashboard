# Claude Usage Dashboard

A dark, modern dashboard for your Claude usage: tokens, estimated cost, sessions, active time, model mix, when you work, top projects and recent sessions, filtered by 7 days, 30 days, 90 days, 1 year or all time. It's a static page. GitHub stores the data and serves the page through GitHub Pages, and Squarespace shows it in an iframe.

```
Your computer                     GitHub repo                     Squarespace
~/.claude/projects/*.jsonl  ──►   data/usage.json  ──► Pages ──►  Code block (iframe)
   scripts/publish.sh             index.html
```

## Where the data comes from

[Claude Code](https://code.claude.com) logs every session on the computer it runs on, with exact token counts per message. `scripts/collect.py` reads those logs (no extra packages needed). It removes duplicate messages, groups usage by hour, model and project, and writes `data/machines/<computer>.json`.

**Several computers:** each computer publishes its own file, and the dashboard adds them together. Once there's more than one, a filter (All / PC / Laptop) appears. If you remote into a computer to use Claude Code, the usage counts for that computer.

**Cost** is an *API-equivalent* estimate at published per-token prices, including cache writes and reads. If you're on a Pro or Max plan you don't pay this amount. It shows what the same usage would cost on the API. You can edit the `PRICING` table at the top of `collect.py`.

> Chats on claude.ai don't keep local logs, so only Claude Code usage appears.

## Setup (about 10 minutes)

### 1. Create the repo

1. On GitHub, create a new **public** repository named `claude-usage-dashboard`. GitHub Pages on a free account needs a public repo.
2. Upload the files in this folder, or push them:

```bash
cd claude-usage-dashboard
```

```bash
git init && git add . && git commit -m "Claude usage dashboard"
```

```bash
git branch -M main && git remote add origin https://github.com/RTO2222/claude-usage-dashboard.git && git push -u origin main
```

### 2. Turn on GitHub Pages

In the repo, go to **Settings → Pages → Build and deployment**. Choose **Deploy from a branch**, then **main** and **/ (root)**, and save. After a minute the dashboard is live at `https://rto2222.github.io/claude-usage-dashboard/`. Until you publish real data it shows sample data marked **DEMO DATA**.

### 3. Publish your real usage

On the computer where you use Claude Code (on Windows, use PowerShell and `.\scripts\publish.ps1` instead):

```bash
./scripts/publish.sh
```

> **Privacy:** the repo is public and the dashboard shows project folder names. If any of those are client names, use `--hide-projects`, which shows a short code such as "Project 3ab3" instead. The same folder name gets the same code on every computer. You can also map names with `--aliases aliases.json`, for example `{"acme-corp-site": "Client website"}`.

```bash
./scripts/publish.sh --machine Laptop --hide-projects
```

`--machine` sets the name shown in the dashboard's computer filter. If you leave it out, the computer's hostname is used.

### 4. Keep it updated automatically (optional)

**macOS / Linux:** run `crontab -e` and add this line to publish every hour:

```
0 * * * * cd /path/to/claude-usage-dashboard && ./scripts/publish.sh --machine Laptop --hide-projects >> /tmp/claude-usage.log 2>&1
```

**Windows:** see [Windows scheduling](#windows-scheduling) below.

### 5. Add it to Squarespace

1. Edit the page, click **+ Add block** and choose **Code**.
2. Paste the contents of [`squarespace/embed.html`](squarespace/embed.html).
3. Untick **Display Source**, then save.

The frame resizes itself to fit the dashboard. Some Squarespace plans don't run scripts in Code blocks. In that case the iframe still works at a fixed height (1500px), so adjust the `height` value if needed.

**Embed options**, added to the iframe URL after `?embed=1`:

| Option | Values |
|---|---|
| `theme` | `dark` (default), `light`, `auto` |
| `range` | `7`, `30`, `90`, `365`, `0` (all) |
| `bg` | `transparent` to show your site background |
| `title` | Custom heading, for example `title=My%20AI%20Usage` |

## Windows scheduling

To publish every hour, open PowerShell and run this once on each computer. Change the path to wherever you cloned the repo, and change `PC` to this computer's name (for example `Laptop`):

```powershell
$repo = "$HOME\claude-usage-dashboard"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$repo\scripts\publish.ps1`" --machine PC --hide-projects"
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName "Claude Usage Publish" -Action $action -Trigger $trigger
```

## Files

| Path | Purpose |
|---|---|
| `index.html` | The dashboard: one file, with Chart.js from cdnjs |
| `data/machines/*.json` | Usage data, one file per computer |
| `data/machines.json` | List of computers the dashboard loads |
| `scripts/collect.py` | Reads Claude Code logs and writes `usage.json` |
| `scripts/publish.sh` | Runs collect, then commits and pushes (Mac/Linux) |
| `scripts/publish.ps1` | The same for Windows PowerShell |
| `scripts/demo_data.py` | Regenerates the sample data |
| `squarespace/embed.html` | Snippet to paste into Squarespace |

## Preview locally

```bash
python3 -m http.server 8000
```

Then open http://localhost:8000.
