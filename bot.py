import os
import discord
from bokukoro3 import Account

OWNER_ID = int(os.environ["OWNER_DISCORD_ID"])
GAME_USER_ID = int(os.environ["GAME_USER_ID"])
GAME_PW = os.environ["GAME_PW"]  # 例: 4f02bb58

intents = discord.Intents.default()
bot = discord.Bot(intents=intents)

def owner_only(ctx):
    return ctx.author.id == OWNER_ID

def load_account():
    # パスワードで引き継ぎ
    return Account.load_pw(GAME_USER_ID, GAME_PW)

@bot.slash_command(description="セーブ取得")
async def status(ctx):
    if not owner_only(ctx):
        await ctx.respond("許可されていません", ephemeral=True)
        return
    try:
        acc = load_account()
        await ctx.respond(
            f"コイン: {acc.get_money('MONEY')}\n"
            f"ステージ: {acc.get_stage()}"
        )
    except Exception as e:
        await ctx.respond(f"エラー: {type(e).__name__}", ephemeral=True)

@bot.slash_command(description="コイン設定")
async def money(ctx, amount: int):
    if not owner_only(ctx):
        await ctx.respond("許可されていません", ephemeral=True)
        return
    try:
        acc = load_account()
        acc.set_money("MONEY", amount)
        acc.save()
        await ctx.respond(f"コインを {amount} に設定しました")
    except Exception as e:
        await ctx.respond(f"エラー: {type(e).__name__}", ephemeral=True)

@bot.slash_command(description="ステージ設定")
async def stage(ctx, num: int):
    if not owner_only(ctx):
        await ctx.respond("許可されていません", ephemeral=True)
        return
    try:
        acc = load_account()
        acc.set_stage(num)
        acc.save()
        await ctx.respond(f"ステージを {num} に設定しました")
    except Exception as e:
        await ctx.respond(f"エラー: {type(e).__name__}", ephemeral=True)

bot.run(os.environ["DISCORD_TOKEN"])
