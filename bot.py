import os
import discord
from bokukoro3 import Account

OWNER_ID = int(os.environ["OWNER_DISCORD_ID"])
GAME_USER_ID = int(os.environ["GAME_USER_ID"])
BACKUP_KEY = os.environ["BACKUP_KEY"]

intents = discord.Intents.default()
bot = discord.Bot(intents=intents)

def owner_only(ctx):
    return ctx.author.id == OWNER_ID

@bot.slash_command(description="セーブ取得")
async def status(ctx):
    if not owner_only(ctx):
        await ctx.respond("許可されていません", ephemeral=True)
        return
    acc = Account.load(GAME_USER_ID, BACKUP_KEY)
    await ctx.respond(
        f"コイン: {acc.get_money('MONEY')}\n"
        f"ステージ: {acc.get_stage()}"
    )

@bot.slash_command(description="コイン設定")
async def money(ctx, amount: int):
    if not owner_only(ctx):
        await ctx.respond("許可されていません", ephemeral=True)
        return
    acc = Account.load(GAME_USER_ID, BACKUP_KEY)
    acc.set_money("MONEY", amount)
    acc.save()
    await ctx.respond(f"コインを {amount} に設定しました")

@bot.slash_command(description="ステージ設定")
async def stage(ctx, num: int):
    if not owner_only(ctx):
        await ctx.respond("許可されていません", ephemeral=True)
        return
    acc = Account.load(GAME_USER_ID, BACKUP_KEY)
    acc.set_stage(num)
    acc.save()
    await ctx.respond(f"ステージを {num} に設定しました")

bot.run(os.environ["DISCORD_TOKEN"])
