import logging
import os
import re
import sqlite3

import discord
from discord import app_commands

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("novaris-helpline")

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("Missing DISCORD_TOKEN environment variable.")

GUILD_ID = 1587942887566344396
DATABASE_PATH = os.getenv("DATABASE_PATH", "novaris_helpline.sqlite3")
intents = discord.Intents.default()
intents.message_content = True


def database():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialise_database():
    with database() as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS guild_config (
            guild_id INTEGER PRIMARY KEY, staff_role_id INTEGER NOT NULL,
            category_id INTEGER NOT NULL)""")
        connection.execute("""CREATE TABLE IF NOT EXISTS tickets (
            user_id INTEGER PRIMARY KEY, guild_id INTEGER NOT NULL,
            channel_id INTEGER NOT NULL)""")


def get_guild_config(guild_id):
    with database() as connection:
        return connection.execute(
            "SELECT * FROM guild_config WHERE guild_id = ?", (guild_id,)
        ).fetchone()


class TicketControls(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Close ticket", style=discord.ButtonStyle.danger,
                       custom_id="novaris:ticket:close")
    async def close_ticket(self, interaction, button):
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("This control only works in the server.", ephemeral=True)
            return
        config = get_guild_config(interaction.guild.id)
        staff_role = interaction.guild.get_role(config["staff_role_id"]) if config else None
        if staff_role is None or staff_role not in interaction.user.roles:
            await interaction.response.send_message("Only the support team can close tickets.", ephemeral=True)
            return
        with database() as connection:
            ticket = connection.execute(
                "SELECT user_id FROM tickets WHERE channel_id = ?", (interaction.channel_id,)
            ).fetchone()
            if ticket:
                connection.execute("DELETE FROM tickets WHERE channel_id = ?", (interaction.channel_id,))
        await interaction.response.send_message("Ticket closed. This channel will be deleted in 10 seconds.")
        if ticket:
            try:
                member = await bot.fetch_user(ticket["user_id"])
                await member.send("Your Novaris support ticket has been closed. If you need more help, send the bot another DM.")
            except (discord.NotFound, discord.Forbidden):
                pass
        await interaction.channel.delete(reason=f"Ticket closed by {interaction.user}")


class NovarisHelpline(discord.Client):
    def __init__(self):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        initialise_database()
        self.add_view(TicketControls())
        guild = discord.Object(id=GUILD_ID)
        self.tree.copy_global_to(guild=guild)
        synced = await self.tree.sync(guild=guild)
        logger.info("Synced %s command(s) to guild %s.", len(synced), GUILD_ID)

    async def on_ready(self):
        activity = discord.Activity(type=discord.ActivityType.playing, name="Helping the Novaris community.")
        await self.change_presence(status=discord.Status.online, activity=activity)
        logger.info("Logged in as %s (ID: %s)", self.user, self.user.id)

    async def on_message(self, message):
        if message.author.bot:
            return
        if isinstance(message.channel, discord.DMChannel):
            await handle_member_dm(message)
            return
        if message.guild is None:
            return
        with database() as connection:
            ticket = connection.execute(
                "SELECT user_id FROM tickets WHERE channel_id = ?", (message.channel.id,)
            ).fetchone()
        if ticket is None:
            return
        config = get_guild_config(message.guild.id)
        staff_role = message.guild.get_role(config["staff_role_id"]) if config else None
        if staff_role is None or staff_role not in getattr(message.author, "roles", []):
            return
        try:
            member = await self.fetch_user(ticket["user_id"])
            text = message.content.strip() or "(No text message)"
            await member.send(f"**Novaris Support:** {text}")
            if message.attachments:
                await member.send("Staff attachment(s):\n" + "\n".join(a.url for a in message.attachments))
        except discord.NotFound:
            await message.channel.send("I couldn't find the member's Discord account.")
        except discord.Forbidden:
            await message.channel.send("I couldn't DM the member. They may have DMs disabled.")


async def handle_member_dm(message):
    config = get_guild_config(GUILD_ID)
    if config is None:
        await message.channel.send("Novaris Helpline hasn't been set up yet. Please contact a server administrator.")
        return
    guild = bot.get_guild(GUILD_ID)
    if guild is None:
        await message.channel.send("The Novaris server is currently unavailable. Please try again later.")
        return
    with database() as connection:
        ticket = connection.execute(
            "SELECT channel_id FROM tickets WHERE user_id = ?", (message.author.id,)
        ).fetchone()

    channel = guild.get_channel(ticket["channel_id"]) if ticket else None
    if ticket and channel is None:
        with database() as connection:
            connection.execute("DELETE FROM tickets WHERE user_id = ?", (message.author.id,))
        ticket = None

    if ticket is None:
        category = guild.get_channel(config["category_id"])
        staff_role = guild.get_role(config["staff_role_id"])
        if not isinstance(category, discord.CategoryChannel) or staff_role is None:
            await message.channel.send("Ticket setup is incomplete. Ask an administrator to run /setup again.")
            return
        safe_name = re.sub(r"[^a-z0-9-]", "-", message.author.name.lower()).strip("-")[:40]
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            message.author: discord.PermissionOverwrite(view_channel=True, send_messages=True,
                read_message_history=True, attach_files=True),
            staff_role: discord.PermissionOverwrite(view_channel=True, send_messages=True,
                read_message_history=True, manage_messages=True, attach_files=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True,
                read_message_history=True, manage_channels=True),
        }
        channel = await guild.create_text_channel(
            name=f"ticket-{safe_name or message.author.id}", category=category,
            overwrites=overwrites, topic=f"Novaris Helpline ticket for Discord user {message.author.id}",
            reason="Member opened a Novaris Helpline ticket",
        )
        with database() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO tickets (user_id, guild_id, channel_id) VALUES (?, ?, ?)",
                (message.author.id, GUILD_ID, channel.id),
            )
        embed = discord.Embed(
            title="New Novaris support ticket",
            description=f"Member: {message.author.mention} (Discord ID: {message.author.id})\n"
                        "Reply in this channel to message the member. Use the button below to close the ticket.",
            color=discord.Color.blurple(),
        )
        await channel.send(embed=embed, view=TicketControls())
        await message.channel.send(
            f"Your support ticket has been opened in **#{channel.name}**. A member of the Novaris team will be with you shortly."
        )

    text = message.content.strip() or "(No text message)"
    embed = discord.Embed(description=text, color=discord.Color.blue(), timestamp=message.created_at)
    embed.set_author(name=f"{message.author} (member)", icon_url=message.author.display_avatar.url)
    if message.attachments:
        embed.add_field(name="Attachments", value="\n".join(a.url for a in message.attachments), inline=False)
    await channel.send(embed=embed)


bot = NovarisHelpline()


@bot.tree.command(name="helpline-status", description="Check whether Novaris Helpline is running.")
async def helpline_status(interaction):
    await interaction.response.send_message("Novaris Helpline is online.", ephemeral=True)


@bot.tree.command(name="setup", description="Configure Novaris Helpline ticket channels.")
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.guilds(discord.Object(id=GUILD_ID))
async def setup(interaction, staff_role: discord.Role, ticket_category: discord.CategoryChannel):
    with database() as connection:
        connection.execute(
            "INSERT OR REPLACE INTO guild_config (guild_id, staff_role_id, category_id) VALUES (?, ?, ?)",
            (interaction.guild_id, staff_role.id, ticket_category.id),
        )
    embed = discord.Embed(
        title="Novaris Helpline",
        description="Need help? **Send a direct message to Novaris Helpline** to open a private support ticket.\n\nYour conversation will be shared with the Novaris support team.",
        color=discord.Color.blurple(),
    )
    await interaction.response.send_message(
        f"Setup saved. Staff role: {staff_role.mention} | Ticket category: **{ticket_category.name}**.",
        ephemeral=True,
    )
    if interaction.channel is not None:
        await interaction.channel.send(embed=embed)


@bot.tree.command(name="ticket", description="Get instructions for opening a Novaris support ticket.")
@app_commands.guilds(discord.Object(id=GUILD_ID))
async def ticket(interaction):
    await interaction.response.send_message(
        "To open a private Novaris support ticket, send Novaris Helpline a direct message.",
        ephemeral=True,
    )


@setup.error
async def setup_error(interaction, error):
    if isinstance(error, app_commands.MissingPermissions):
        message = "You need the Manage Server permission to run /setup."
    else:
        logger.error("Setup command failed: %s", error)
        message = "Setup failed. Check that the bot has Manage Channels and View Channels permissions."
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


bot.run(TOKEN)
