import discord
import json
import logging
import os
from datetime import datetime
from discord.ext import tasks
from config import (
    TOKEN,
    LOG_CHANNEL_ID,
    GUILD_ID,
    PLOT_CHANNEL_ID,
    POINT_CHANNEL_ID,
    PEARL_REFILLER_ROLE_ID,
)
from commands import register_commands, clear_all_points
from command_modules.daily_stats import create_daily_stats_view
from command_modules.pearldebt.ledger import snapshot_pearldebt_before_reset

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
client = discord.Client(intents=intents)
tree = discord.app_commands.CommandTree(client)
logger = logging.getLogger(__name__)

RESET_STATE_FILE = "reset_state.json"
last_reset_date = None
commands_registered = False


def load_last_reset_date():
    if not os.path.exists(RESET_STATE_FILE):
        return None
    try:
        with open(RESET_STATE_FILE, "r") as f:
            payload = json.load(f)
            return payload.get("last_reset_date")
    except (json.JSONDecodeError, OSError):
        return None


def save_last_reset_date(date_str: str):
    with open(RESET_STATE_FILE, "w") as f:
        json.dump({"last_reset_date": date_str}, f, indent=2)


async def send_reset_messages(goats, daily_stats):
    channels = []
    if PLOT_CHANNEL_ID:
        channels.append(PLOT_CHANNEL_ID)
    if POINT_CHANNEL_ID and POINT_CHANNEL_ID != PLOT_CHANNEL_ID:
        channels.append(POINT_CHANNEL_ID)

    for channel_id in channels:
        channel = client.get_channel(channel_id)
        if channel is None:
            try:
                channel = await client.fetch_channel(channel_id)
            except Exception as exc:
                print(f"⚠️ Failed to fetch reset message channel {channel_id}: {exc}")
                continue

        if channel_id == PLOT_CHANNEL_ID:
            view = (
                create_daily_stats_view(
                    daily_stats,
                    title="🔄 Pearl Spawns Reset",
                    note="Maps cleared • Good luck mapping today!",
                )
                if daily_stats
                else None
            )
            embed = view.make_embed() if view else discord.Embed(
                title="🔄 Pearl Spawns Reset",
                color=discord.Color.blue(),
            )
            embed.description = (
                "The maps have been reset. Please wait for today's pearls to be plotted!"
            )
            if goats:
                goat_lines = [
                    f"🐐 <@{user_id}> — **{count}** points in **{village}**"
                    for user_id, count, village in goats
                ]
                embed.add_field(
                    name="🏆 GOAT Achievements",
                    value="\n".join(goat_lines),
                    inline=False,
                )
            guild = client.get_guild(GUILD_ID)
            refiller_role = (
                guild.get_role(PEARL_REFILLER_ROLE_ID)
                if guild and PEARL_REFILLER_ROLE_ID
                else None
            )
            if PEARL_REFILLER_ROLE_ID and refiller_role is None:
                logger.warning(
                    "Pearl Refiller role %s is configured but was not found in guild %s",
                    PEARL_REFILLER_ROLE_ID,
                    GUILD_ID,
                )
            await channel.send(
                content=refiller_role.mention if refiller_role else None,
                embed=embed,
                view=view,
                allowed_mentions=discord.AllowedMentions(
                    everyone=False,
                    users=False,
                    roles=[refiller_role] if refiller_role else [],
                    replied_user=False,
                ),
            )
        else:
            view = (
                create_daily_stats_view(
                    daily_stats,
                    title="🧹 Maps Cleared",
                    note="All village maps reset",
                )
                if daily_stats
                else None
            )
            await channel.send(
                embed=view.make_embed() if view else discord.Embed(
                    title="🧹 Maps Cleared",
                    description="All village maps have been reset for today.",
                    color=discord.Color.green(),
                ),
                view=view,
                allowed_mentions=discord.AllowedMentions.none(),
            )

@client.event
async def on_ready():
    global commands_registered, last_reset_date
    guild = discord.Object(id=GUILD_ID)
    if not commands_registered:
        register_commands(tree)
        tree.copy_global_to(guild=guild)
        commands_registered = True

    await tree.sync(guild=guild)
    tree.clear_commands(guild=None)
    await tree.sync()
    print(f"✅ Synced commands to guild {GUILD_ID} and cleared global commands")
    
    # Debug: Print all registered commands  
    all_commands = tree.get_commands(guild=guild)  
    print(f"📋 Registered commands: {[cmd.name for cmd in all_commands]}")
    
    print(f"✅ Logged in as {client.user}")

    if last_reset_date is None:
        last_reset_date = load_last_reset_date()
        if last_reset_date is None:
            last_reset_date = datetime.utcnow().strftime("%Y-%m-%d")
            save_last_reset_date(last_reset_date)
    if not reset_loop.is_running():
        reset_loop.start()


@tree.error
async def on_app_command_error(interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
    root_error = error
    while isinstance(root_error, discord.app_commands.AppCommandError):
        original = getattr(root_error, "original", None)
        if original is None:
            break
        root_error = original

    if isinstance(root_error, discord.NotFound) and root_error.code == 10062:
        logger.info("Ignoring response to expired interaction")
        return

    if isinstance(error, discord.app_commands.CommandNotFound):
        command_name = interaction.data.get("name", "unknown") if interaction.data else "unknown"
        logger.warning(
            "Received stale application command %r while command registrations are refreshing",
            command_name,
        )
        message = (
            "The bot is refreshing its slash commands. Wait for the startup "
            "'Synced commands' message, then try again."
        )
    else:
        logger.error(
            "Application command failed",
            exc_info=(type(error), error, error.__traceback__),
        )
        message = "That command failed unexpectedly. The error has been logged."

    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.NotFound as response_error:
        if response_error.code != 10062:
            raise
        logger.info("Could not report command error because interaction expired")


@tasks.loop(minutes=1)
async def reset_loop():
    global last_reset_date
    today = datetime.utcnow().strftime("%Y-%m-%d")
    if last_reset_date == today:
        return
    snapshot_pearldebt_before_reset()
    _, goats, daily_stats = clear_all_points()
    await send_reset_messages(goats, daily_stats)
    last_reset_date = today
    save_last_reset_date(today)




client.run(TOKEN)