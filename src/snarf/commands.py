import asyncio
import logging
import re
import uuid
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

YOUTUBE_RE = re.compile(
    r"(https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)[a-zA-Z0-9_-]+)"
)

# Match any non-word/non-digit character as a symbol (e.g., $, €, £, ¥)
CURRENCY_RE = re.compile(r"([^\w\d\s])(\d+(?:\.\d+)?) in (\w+)", re.IGNORECASE)

SYMBOL_TO_CODE = {
    "£": "GBP",
    "$": "USD",
    "€": "EUR",
    "¥": "JPY",
    "A$": "AUD",
    "C$": "CAD",
}

COUNTRY_TO_CURRENCY = {
    "mexico": "MXN",
    "mexican": "MXN",
    "usa": "USD",
    "america": "USD",
    "spain": "EUR",
    "france": "EUR",
    "germany": "EUR",
    "italy": "EUR",
    "japan": "JPY",
    "china": "CNY",
    "canada": "CAD",
    "australia": "AUD",
    "uk": "GBP",
    "britain": "GBP",
}


async def cmd_help(sender: str, args: str) -> str:
    return (
        "b64 [-e|-d] <str>     base64 en/decode (auto-detects if omitted)\n"
        "<youtube>             automatically rehosts youtube videos\n"
        "$666.66 in <country>  converts currency on the fly"
    )


async def cmd_b64(sender: str, args: str) -> str:
    """Base64 encode or decode a string with auto-detection."""
    import base64

    args = args.strip()
    if not args:
        return "usage: b64 [-e|-d] <string>"

    parts = args.split(maxsplit=1)
    flag = parts[0].lower() if len(parts) > 1 else None

    mode = "auto"
    text = args

    if flag in ("-e", "-encode"):
        mode = "encode"
        text = parts[1]
    elif flag in ("-d", "-decode"):
        mode = "decode"
        text = parts[1]

    try:
        if mode == "encode":
            encoded = base64.b64encode(text.encode()).decode()
            return f"encoded: {encoded}"

        if mode == "decode":
            decoded = base64.b64decode(text.encode()).decode()
            return f"decoded: {decoded.lower()}"

        # Auto-detect mode
        # Check if it looks like b64 (valid chars and length)
        if re.match(r"^[A-Za-z0-9+/]*={0,2}$", text) and len(text) % 4 == 0:
            try:
                # Try to decode and see if it's round-trippable and readable
                decoded_bytes = base64.b64decode(text.encode(), validate=True)
                decoded_text = decoded_bytes.decode("utf-8")
                # If it's valid UTF-8 and looks like regular text, assume decode
                return f"decoded (auto): {decoded_text.lower()}"
            except Exception:
                pass

        # If not detected as b64, encode it
        encoded = base64.b64encode(text.encode()).decode()
        return f"encoded (auto): {encoded}"

    except Exception as e:
        return f"error: {str(e).lower()}"


async def handle_currency(
    sender: str, symbol: str, amount_str: str, country: str
) -> str:
    """Convert a base currency (from symbol) to a country's local currency."""
    try:
        amount = float(amount_str)
        country_key = country.lower().strip()
        target_currency = COUNTRY_TO_CURRENCY.get(country_key)
        base_currency = SYMBOL_TO_CODE.get(
            symbol, "USD"
        )  # Default to USD if symbol unknown

        if not target_currency:
            return f"unknown country: {country.lower()}"

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"https://api.exchangerate-api.com/v4/latest/{base_currency}"
            )
            resp.raise_for_status()
            data = resp.json()

            rate = data.get("rates", {}).get(target_currency)
            if not rate:
                return f"rate not found for {target_currency.lower()}"

            converted = amount * rate
            # Keep symbol and currency codes uppercase as they are technical standards
            return f"{symbol}{amount:.2f} = {converted:.2f} {target_currency}"
    except Exception as e:
        logger.error(f"Currency error: {e}")
        return "error converting currency"


async def handle_youtube(sender: str, url: str) -> str:
    """Download a youtube video and rehost it."""
    # Use a unique temporary directory for each download to avoid collisions
    job_id = str(uuid.uuid4())[:8]
    tmp_dir = Path(f"tmp_video_{job_id}")
    tmp_dir.mkdir(exist_ok=True)

    # Use a unique filename template
    output_template = str(tmp_dir / "%(id)s.%(ext)s")

    # Command to download the video
    cmd = [
        "yt-dlp",
        "--remote-components",
        "ejs:github",
        "--no-write-subs",
        "--no-write-auto-subs",
        "-f",
        "bestvideo+bestaudio/best",
        "--recode-video",
        "mp4",
        "-o",
        output_template,
        "--no-playlist",
        "--max-filesize",
        "50M",
        url,
    ]

    try:
        logger.info(f"Downloading {url} for {sender} (Job: {job_id})...")

        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()

        if process.returncode != 0:
            error_msg = stderr.decode().strip()
            clean_error = error_msg.split("\n")[-1]
            if "Requested format is not available" in error_msg:
                clean_error = "could not find a compatible mp4 format under 50MB"

            logger.error(f"yt-dlp error (Job: {job_id}): {error_msg}")
            return f"error downloading video: {clean_error.lower()}"

        # Find the downloaded file
        downloaded_files = list(tmp_dir.glob("*.mp4"))
        if not downloaded_files:
            all_files = list(tmp_dir.glob("*"))
            if not all_files:
                return "error: no file downloaded"
            video_file = all_files[0]
        else:
            video_file = downloaded_files[0]

        logger.info(f"Uploading {video_file.name} to jonesfilesandfootmassage.com...")

        # Upload to jonesfilesandfootmassage.com
        upload_url = "https://jonesfilesandfootmassage.com/"
        async with httpx.AsyncClient(timeout=120.0) as client:
            with video_file.open("rb") as f:
                files = {"file": (video_file.name, f, "video/mp4")}
                data = {"url_len": "5", "expiry": "172800"}  # 2 days
                response = await client.post(upload_url, files=files, data=data)

            if response.status_code == 200:
                resp_text = response.text.strip()
                if resp_text.startswith("http"):
                    rehosted_url = resp_text
                else:
                    match = re.search(
                        r"https://jonesfilesandfootmassage\.com/[a-zA-Z0-9]+", resp_text
                    )
                    if match:
                        rehosted_url = match.group(0)
                    else:
                        logger.warning(
                            f"Unexpected response (Job: {job_id}): {resp_text}"
                        )
                        return "video uploaded but couldn't parse the new link"

                return f"{rehosted_url.lower()}"
            else:
                logger.error(
                    f"Upload failed (Job: {job_id}): {response.status_code} {response.text}"
                )
                return f"error uploading video: status {response.status_code}"

    except Exception as e:
        logger.exception(f"Exception in handle_youtube (Job: {job_id})")
        return f"error: {str(e).lower()}"
    finally:
        # Cleanup
        for f in tmp_dir.glob("*"):
            try:
                f.unlink()
            except Exception:
                pass
        try:
            tmp_dir.rmdir()
        except Exception:
            pass
