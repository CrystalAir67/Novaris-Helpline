# Novaris Helpline

Discord ModMail bot for the Novaris community.

## Development status

This repository starts with the bot foundation. The ModMail workflow will be added in stages:
- DM intake and category selection
- Staff-side conversations organised by category
- Staff replies mirrored to member DMs
- Claim, close, reopen, transcript, staff notes and category transfer controls

## Requirements

- Python 3.11+
- A Discord application and bot
- Railway project for hosting

## Local setup

1. Create a virtual environment: `python -m venv .venv`
2. Activate it.
3. Install dependencies: `pip install -r requirements.txt`
4. Set the `DISCORD_TOKEN` environment variable.
5. Run: `python main.py`

Never commit your Discord bot token. Add it to Railway as the `DISCORD_TOKEN` variable.

## Railway

Deploy this repository and set the start command to `python main.py`. Add `DISCORD_TOKEN` in the Railway service Variables tab.

## Discord configuration

Enable the Message Content intent in the Discord Developer Portal. Keep the token secret.
