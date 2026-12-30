import logging
import os

import discord
from discord import app_commands

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("novaris-helpline")

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("Missing DISCORD_TOKEN environment variable.")

GUILD_ID = 1587942887566344396

intents = discord.Intents.default()
intents.message_content = True


class NovarisHelpline(discord.Client):
    def __init__(self) -> None:
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self) -> None:
        guild = discord.Object(id=GUILD_ID)
        self.tree.copy_global_to(guild=guild)
        synced = await self.tree.sync(guild=guild)
        logger.info(
            "Synced %s application command(s) to guild %s.",
            len(synced),
            GUILD_ID,
        )

    async def on_ready(self) -> None:
        activity = discord.Activity(
            type=discord.ActivityType.playing,
            name="Solving fellow members issues.",
        )
        await self.change_presence(
            status=discord.Status.online,
            activity=activity,
        )
        logger.info("Logged in as %s (ID: %s)", self.user, self.user.id)


bot = NovarisHelpline()


@bot.tree.command(
    name="helpline-status",
    description="Check whether Novaris Helpline is running.",
)
async def helpline_status(interaction: discord.Interaction) -> None:
    await interaction.response.send_message(
        "Novaris Helpline is online. ModMail setup is coming next.",
        ephemeral=True,
    )


bot.run(TOKEN)
