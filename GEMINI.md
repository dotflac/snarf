# GEMINI.md

## Project Standards
- **Modern Python**: Built with `asyncio` and `pathlib` for high-performance, non-blocking I/O.
- **Type Safety**: 100% type hint coverage. Verified with `ty check`.
- **Code Style**: Adheres strictly to `ruff` formatting and linting.
- **Minimalist Output**: Responses are extremely concise. Multi-line outputs use spaces for alignment. Prefixes (like "rehosted:") are avoided.
- **Prefer Lowercase**: All bot responses should be in lowercase unless there is a critical technical reason for uppercase (e.g., currency codes).
- **Dependency Management**: Powered by `uv`.

## Core Features
- **YouTube Rehosting**: Automatically detects YouTube links, downloads them via `yt-dlp` (max 50MB), and uploads them to `jonesfilesandfootmassage.com`.
- **Currency Conversion**: Converts GBP or any other currency symbol ($, €, ¥, etc.) to local country currencies on the fly using real-time exchange rates.
- **Crypto Lab**: Intelligent Base64 en/decoding with auto-detection and manual overrides (`-e`, `-d`).
- **Hot Reloading**: Command logic in `commands.py` can be refreshed instantly via `snarf: reload` without disconnecting the bot.

## Architecture & Workflow
- **Forking Wrapper**: The bot automatically forks into the background on startup.
- **System Notifications**: Integrated with `notify-send` to provide desktop alerts for connection status and failures.
- **Systemd Integration**: Supports `Type=simple` management. Use `SNARF_FOREGROUND=1` to prevent forking when managed by systemd.
- **Reconnection Logic**: Robust error handling with automatic reconnection and a 60-second heartbeat (`PING`) to maintain server stability.

## Installation & Deployment
- **Local Development**: `uv run snarf`
- **Portable Service**:
  ```bash
  git clone <url> ~/snarf && cd ~/snarf && make install
  ```
- **AUR Support**: `PKGBUILD` included for Arch Linux users, installing to `/opt/snarf` with a systemd user unit.

## IRC Configuration
- Server: `internetrelaychat.net`
- Port: `6697` (TLS)
- Nick: `snarf`
- Channel: `#sniff`
