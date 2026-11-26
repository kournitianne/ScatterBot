from __future__ import annotations

import asyncio
import ipaddress
import io
import socket
from urllib.parse import urlsplit

import aiohttp
import discord
from PIL import Image, UnidentifiedImageError
from yarl import URL


MAX_AVATAR_BYTES = 8 * 1024 * 1024
MAX_AVATAR_PIXELS = 16_000_000


class _PinnedResolver(aiohttp.abc.AbstractResolver):
    def __init__(self, host: str, addresses: list[tuple[int, str]]):
        self.host = host
        self.addresses = addresses

    async def resolve(self, host, port=0, family=socket.AF_INET):
        if host != self.host:
            raise OSError("Unexpected hostname during avatar download")

        return [
            {
                "hostname": host,
                "host": address,
                "port": port,
                "family": address_family,
                "proto": 0,
                "flags": 0,
            }
            for address_family, address in self.addresses
            if family in (socket.AF_UNSPEC, address_family)
        ]

    async def close(self):
        return None


async def _fetch_public_avatar(url_text: str) -> bytes:
    try:
        parsed = URL(url_text)
        parts = urlsplit(url_text)
        host = parsed.host
        port = parsed.port
    except (TypeError, ValueError) as exc:
        raise ValueError("Enter a valid HTTPS image URL.") from exc

    if (
        parsed.scheme != "https"
        or not host
        or parsed.user is not None
        or parsed.password is not None
        or port not in (None, 443)
        or parts.fragment
    ):
        raise ValueError("Use a public HTTPS image URL on the standard HTTPS port.")

    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("The image URL must use a public hostname, not an IP address.")

    try:
        resolved = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(
                host,
                443,
                type=socket.SOCK_STREAM,
            ),
            timeout=5,
        )
    except (socket.gaierror, asyncio.TimeoutError) as exc:
        raise ValueError("The image URL hostname could not be resolved.") from exc

    addresses = []
    for family, _, _, _, sockaddr in resolved:
        address = sockaddr[0]
        if not ipaddress.ip_address(address).is_global:
            raise ValueError("The image URL must resolve only to public IP addresses.")
        address_entry = (family, address)
        if address_entry not in addresses:
            addresses.append(address_entry)
    if not addresses:
        raise ValueError("The image URL hostname has no public IP addresses.")

    resolver = _PinnedResolver(host, addresses)
    connector = aiohttp.TCPConnector(resolver=resolver, use_dns_cache=False)
    timeout = aiohttp.ClientTimeout(total=20, connect=8)
    async with aiohttp.ClientSession(
        connector=connector,
        timeout=timeout,
        trust_env=False,
    ) as session:
        try:
            async with session.get(parsed, allow_redirects=False) as response:
                if response.status != 200:
                    raise ValueError(
                        f"Image download failed with HTTP status {response.status}."
                    )

                content_length = response.headers.get("Content-Length")
                if content_length is not None and int(content_length) > MAX_AVATAR_BYTES:
                    raise ValueError("The image must be 8 MB or smaller.")

                data = bytearray()
                async for chunk in response.content.iter_chunked(64 * 1024):
                    data.extend(chunk)
                    if len(data) > MAX_AVATAR_BYTES:
                        raise ValueError("The image must be 8 MB or smaller.")
        except aiohttp.InvalidURL as exc:
            raise ValueError("Enter a valid HTTPS image URL.") from exc

    try:
        with Image.open(io.BytesIO(data)) as source:
            if source.width * source.height > MAX_AVATAR_PIXELS:
                raise ValueError("The image dimensions are too large.")
            source.verify()
        with Image.open(io.BytesIO(data)) as source:
            image = source.convert("RGBA")
            image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("The URL must point to a valid PNG, JPEG, GIF, or WebP image.") from exc


async def handle_botprofile(
    interaction: discord.Interaction,
    url: str,
    config_module,
) -> None:
    if interaction.channel_id not in config_module.BOTPROFILE_CHANNEL_IDS:
        await interaction.response.send_message(
            "❌ `/botprofile` can only be used in "
            + ", ".join(
                f"<#{channel_id}>"
                for channel_id in config_module.BOTPROFILE_CHANNEL_IDS
            )
            + ".",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True)
    try:
        avatar = await _fetch_public_avatar(url)
        bot_user = interaction.client.user
        if bot_user is None:
            raise RuntimeError("The bot user is unavailable.")
        await bot_user.edit(avatar=avatar)
    except (ValueError, RuntimeError, aiohttp.ClientError, asyncio.TimeoutError) as exc:
        await interaction.edit_original_response(
            content=f"❌ Could not update the bot profile: {exc}"
        )
        return
    except discord.HTTPException as exc:
        await interaction.edit_original_response(
            content=f"❌ Discord rejected the profile image (HTTP {exc.status})."
        )
        return

    await interaction.edit_original_response(content="✅ Bot profile picture updated.")
