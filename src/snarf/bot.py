import asyncio
import importlib
import logging
import os
import re
import ssl
import subprocess
import sys
from types import ModuleType
from typing import Optional

from . import commands

# Setup basic logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


def notify(message: str) -> None:
    """Send a system notification using notify-send with a fun icon."""
    try:
        subprocess.run(["notify-send", "-i", "robot", "snarf", message], check=False)
    except Exception as e:
        logger.error(f"Notification error: {e}")


class SnarfBot:
    def __init__(self, server: str, port: int, nickname: str, channel: str) -> None:
        self.server: str = server
        self.port: int = port
        self.nickname: str = nickname
        self.channel: str = channel
        self.reader: Optional[asyncio.StreamReader] = None
        self.writer: Optional[asyncio.StreamWriter] = None
        self.commands_module: ModuleType = commands
        self.heartbeat_task: Optional[asyncio.Task] = None

        # Regex to match commands "snarf: <command> <args>"
        # Handles optional args
        self.command_pattern: re.Pattern[str] = re.compile(
            rf"^{re.escape(self.nickname)}:\s+(.*)", re.IGNORECASE
        )

    async def run(self) -> None:
        """Main loop with reconnection logic."""
        while True:
            try:
                await self.connect()
            except (asyncio.CancelledError, KeyboardInterrupt):
                logger.info("Bot shutting down...")
                break
            except Exception as e:
                err_msg = f"Connection error: {e}"
                logger.error(f"{err_msg}. Reconnecting in 5 seconds...")
                notify(f"Connection failed: {e}")
                await asyncio.sleep(5)
            finally:
                if self.heartbeat_task:
                    self.heartbeat_task.cancel()
                    self.heartbeat_task = None

    async def heartbeat(self) -> None:
        """Periodic PING to keep connection alive."""
        try:
            while True:
                await asyncio.sleep(60)
                if self.writer:
                    await self.send(f"PING {self.server}")
        except asyncio.CancelledError:
            pass

    async def connect(self) -> None:
        logger.info(f"Connecting to {self.server}:{self.port} with TLS...")
        ssl_context = ssl.create_default_context()
        self.reader, self.writer = await asyncio.open_connection(
            self.server, self.port, ssl=ssl_context
        )
        logger.info("Connected.")
        notify("Connected to server.")

        # Start heartbeat
        self.heartbeat_task = asyncio.create_task(self.heartbeat())

        # Send handshake
        await self.send(f"NICK {self.nickname}")
        await self.send(f"USER {self.nickname} 0 * :{self.nickname}")

        # Start listening loop
        await self.listen()

    async def send(self, message: str) -> None:
        if self.writer is None:
            logger.error("Attempted to send message but writer is None")
            return
        logger.debug(f"> {message}")
        self.writer.write(f"{message}\r\n".encode("utf-8"))
        await self.writer.drain()

    async def listen(self) -> None:
        if self.reader is None:
            logger.error("Attempted to listen but reader is None")
            return
        while True:
            try:
                line_bytes = await self.reader.readline()
                if not line_bytes:
                    logger.warning("Connection lost.")
                    notify("Connection lost.")
                    break

                line = line_bytes.decode("utf-8", errors="ignore").strip()
                logger.debug(f"< {line}")
                await self.handle_line(line)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f"Error reading line: {e}")
                break

    async def handle_line(self, line: str) -> None:
        # Handle PING from server
        if line.startswith("PING "):
            await self.send(f"PONG {line[5:]}")
            return

        # Parse standard IRC message format: :prefix COMMAND args :trailing
        # Simplistic parsing for our needs
        parts = line.split(" ", 3)
        if len(parts) >= 2 and parts[0].startswith(":"):
            prefix = parts[0][1:]
            command = parts[1]

            # Handle End of MOTD to join channel (376 or 422)
            if command in ("376", "422"):
                logger.info(f"End of MOTD received, joining {self.channel}")
                notify(f"Joining {self.channel}")
                await self.send(f"JOIN {self.channel}")

            # Handle PRIVMSG
            elif command == "PRIVMSG" and len(parts) >= 4:
                # args usually channel/user, trailing is the message
                target = parts[2]
                message = parts[3][1:] if parts[3].startswith(":") else parts[3]
                sender_nick = prefix.split("!")[0]

                # Only process messages in our channel
                if target.lower() == self.channel.lower():
                    await self.handle_channel_message(sender_nick, message)

    async def handle_channel_message(self, sender: str, message: str) -> None:
        match = self.command_pattern.match(message)
        if match:
            content = match.group(1).strip()
            logger.info(f"Request received from {sender}: '{content}'")

            # Check for YouTube URL first
            yt_match = self.commands_module.YOUTUBE_RE.search(content)
            # Check for Currency conversion
            curr_match = self.commands_module.CURRENCY_RE.search(content)

            if yt_match:
                url = yt_match.group(1)
                result = await self.commands_module.handle_youtube(sender, url)
                await self.respond(result)
            elif curr_match:
                symbol = curr_match.group(1)
                amount = curr_match.group(2)
                country = curr_match.group(3)
                result = await self.commands_module.handle_currency(
                    sender, symbol, amount, country
                )
                await self.respond(result)

            else:
                # Fall back to command processing
                parts = content.split(" ", 1)
                cmd = parts[0].lower()
                args = parts[1] if len(parts) > 1 else ""
                await self.execute_command(sender, cmd, args)

    async def respond(self, text: str, sender: Optional[str] = None) -> None:
        """Sends one or more lines to the channel as a response."""
        prefix = f"{sender}: " if sender else ""
        for line in text.split("\n"):
            line = line.strip()
            if line:
                await self.send(f"PRIVMSG {self.channel} :{prefix}{line}")

    async def execute_command(self, sender: str, cmd: str, args: str) -> None:
        should_prefix = cmd not in ("help",)

        if cmd == "reload":
            try:
                # Reload the commands module
                self.commands_module = importlib.reload(self.commands_module)
                result = "commands reloaded successfully"
            except Exception as e:
                logger.error(f"Error reloading commands: {e}")
                result = f"error reloading: {e}"
        else:
            # Look for a function named cmd_<name> in the commands module
            handler_name = f"cmd_{cmd}"
            handler = getattr(self.commands_module, handler_name, None)

            if handler and callable(handler):
                try:
                    result = await handler(sender, args)
                except Exception as e:
                    logger.error(f"Error executing command {cmd}: {e}")
                    result = f"error executing command: {e}"
            else:
                result = f"unknown command: {cmd}"

        # Send response(s)
        await self.respond(result, sender if should_prefix else None)


async def _main() -> None:
    server = os.environ.get("SNARF_SERVER", "internetrelaychat.net")
    port = int(os.environ.get("SNARF_PORT", "6697"))
    nickname = os.environ.get("SNARF_NICK", "snarf")
    channel = os.environ.get("SNARF_CHANNEL", "#sniff")

    bot = SnarfBot(server=server, port=port, nickname=nickname, channel=channel)
    await bot.run()


def main() -> None:
    """Fork and run the bot in the background, unless SNARF_FOREGROUND is set."""
    if os.environ.get("SNARF_FOREGROUND") == "1":
        logger.info("Starting in foreground mode.")
        asyncio.run(_main())
        return

    try:
        pid = os.fork()
        if pid > 0:
            # Parent process
            logger.info(f"Forked child process (PID: {pid}). Parent exiting.")
            sys.exit(0)
    except OSError as e:
        logger.error(f"Fork failed: {e}")
        sys.exit(1)

    # Child process: decouple from the parent's environment
    os.setsid()
    # Redirect standard file descriptors to /dev/null if not already logging to a file
    # But since we use logging to bot_stable.log in the shell command, we might not want to close everything here.
    # However, a proper fork usually closes them.
    # For now, let's just run the bot.
    asyncio.run(_main())


if __name__ == "__main__":
    main()
