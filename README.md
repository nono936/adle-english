# ADLE Utility Bot — English Edition

ADLE is a Discord utility bot with English slash commands, replies, buttons, built-in notices, and logs. Run it with a separate Discord application and database to operate it alongside the original edition.

## Run locally

1. Create a Discord bot and enable **Server Members Intent** and **Message Content Intent** on the Bot page of the Developer Portal.
2. Install the bot in a test server using the **bot** and **applications.commands** scopes. Grant the permissions needed for the features you plan to use.
3. In Windows PowerShell, run the following commands from the English edition folder. Enter the English bot's token in `.env` before running the final command.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\start.bat
```

Use `/help` to view commands. SQLite stores the bot's local state. The Yahoo Taiwan RSS feed, user-submitted content, and the Zhuyin keyboard conversion retain their original language.

## Daily restart and notice on Linux

Place the English edition at `/opt/adle-english`, set up its Python environment at `/opt/adle-english/venv`, and provide the English bot's environment file at `/etc/adle-english.env`. Give the `adlebot` service account write access to the configured database directory. Keep the application and service scripts root-owned and writable only by administrators.

Install `adle-english.service`, `adle-english-restart.service`, and `adle-english-restart.timer` from `deploy/` into `/etc/systemd/system/`. Then run:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now adle-english.service adle-english-restart.timer
systemctl list-timers adle-english-restart.timer
```

The timer restarts the English bot daily at 10:00 a.m. Taiwan time. After Discord login succeeds, the bot sends a restart notice to each existing `#adle-updates` channel it can write to.



## License

Copyright © 2026 nono936.

This project is licensed under the GNU General Public License v3.0 (GPL-3.0).

You are free to use, modify, and redistribute this software, including for commercial purposes, provided that you comply with the terms of the GPL-3.0 license.

Modified versions that are distributed must also comply with the GPL-3.0 license, including its corresponding source code requirements.

See the [LICENSE](LICENSE) file for full details.

Commercial customization, installation, deployment, and technical support services may be provided separately for a fee.
