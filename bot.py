import os
import asyncio
import discord
from discord import app_commands
from bokukoro3 import Account
from save_editor import key_current_stage, key_max_stage
from client import BokukoroClient

OWNER_ID = int(os.environ["OWNER_DISCORD_ID"])
DISCORD_TOKEN = os.environ["DISCORD_TOKEN"]

MONEY_TYPES = ["MONEY", "IAP_ITEM", "RELIC", "GOD_JUICE", "DUNGEON_PT", "GOD_BALL", "VIP_PT"]
STATS = ["attack", "money", "critical"]

CURRENT_USER_ID = None
CURRENT_PW = None
CURRENT_KEY = None
LOGGED_IN = False

class MyBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        await self.tree.sync()
        print("Slash commands synced.")

bot = MyBot()

def is_owner(interaction: discord.Interaction) -> bool:
    return interaction.user.id == OWNER_ID

def require_login(interaction: discord.Interaction):
    return LOGGED_IN

def load_account():
    if CURRENT_KEY:
        return Account.load(CURRENT_USER_ID, CURRENT_KEY)
    return Account.load_pw(CURRENT_USER_ID, CURRENT_PW)

def apply_all_items(acc, max_num=9999, id_range=range(1, 1000)):
    for iid in id_range:
        acc._save.set_item_num(iid, max_num)
        acc._save.set_material_num(iid, max_num)
        acc._save.set_artifact_lv(iid, max_num)
        acc._save.set_artifact_mix_count(iid, max_num)
        acc._save.set_servant_piece_num(iid, max_num)
        acc._save.set_servant_lv(iid, max_num)
        acc._save.set_servant_awake_lv(iid, max_num)

def apply_story_skip(acc):
    """ストーリーを完全に消化済みにして無効化する"""
    sd = acc._save
    # 既存のSTORY関連キーをすべてTrueまたは最大値に
    for k in sd.find("STORY"):
        tag = sd.get_type(k)
        val = sd.get_value(k)
        if tag == "bool" or isinstance(val, bool):
            sd.set_value(k, True)
        elif tag == "int" or isinstance(val, int):
            sd.set_value(k, 999999)

    # 存在するストーリーフラグを消化済みにする（過剰生成を防ぐため既存のキーのみ対象にし、1..100程度の現実的な範囲に絞る）
    # ※前回1..999で1998件生成されたため、既存フラグを優先しつつ最低限の範囲に留める
    for sid in range(1, 100):
        sd.set_story_flag(sid, dungeon_id=1, flag=True)
        sd.set_story_flag(sid, dungeon_id=2, flag=True)

    # 進行カウンタ・プレイログを最大に
    for k in sd.find("PLAYER_STAGE_COUNT", "STAGE_COUNT", "STORY_COUNT", "PLAY_LOG"):
        tag = sd.get_type(k)
        if tag == "int" or isinstance(sd.get_value(k), int):
            sd.set_value(k, 999999)
        elif tag == "bool" or isinstance(sd.get_value(k), bool):
            sd.set_value(k, True)

    # 既知の進行系キー
    if sd.has("CURRENT_PLAYER_STAGE_COUNT_SAVE_KEY"):
        sd.set_value("CURRENT_PLAYER_STAGE_COUNT_SAVE_KEY", 999999)
    if sd.has("PLAY_LOG_SAVE_KEYMAX_STAGE"):
        sd.set_value("PLAY_LOG_SAVE_KEYMAX_STAGE", 999999)
    if sd.has("BOUNTY_ENEMY_DEFEAT_COUNT_SAVE_KEY"):
        sd.set_value("BOUNTY_ENEMY_DEFEAT_COUNT_SAVE_KEY", 999999)

def cleanup_extra_story_flags(acc, keep_max_id=50):
    """大量生成された不要なSTORY_FLAGキーを整理する"""
    sd = acc._save
    remove_keys = []
    for k in sd.keys():
        if k.startswith("STORY_FLAG_SAVE_KEY_"):
            parts = k.split("_")
            if len(parts) >= 6:
                try:
                    sid = int(parts[4])
                    if sid > keep_max_id:
                        remove_keys.append(k)
                except ValueError:
                    pass
    for k in remove_keys:
        sd.delete(k)
    return len(remove_keys)

def apply_all_clear(acc, stage=999, money=999999999):
    acc.set_stage(stage)
    for t in MONEY_TYPES:
        acc.set_money(t, money if t in ("MONEY", "IAP_ITEM") else 999999)
    for s in STATS:
        acc.set_player_lv(s, 9999)
    acc.set("BOUNTY_ENEMY_DEFEAT_COUNT_SAVE_KEY", 999999)
    apply_story_skip(acc)
    cleanup_extra_story_flags(acc, keep_max_id=50)
    apply_all_items(acc)

async def save_and_report(acc, interaction, message_prefix):
    global CURRENT_KEY, CURRENT_PW
    if not acc.key:
        acc.new_key()
    await asyncio.to_thread(acc.save)
    CURRENT_KEY = acc.key
    CURRENT_PW = acc.pw

    acc2 = await asyncio.to_thread(Account.load, acc.user_id, acc.key)
    check = f"再取得ステージ: {acc2.get_stage()} / コイン: {acc2.get_money('MONEY')}"
    await interaction.followup.send(
        f"{message_prefix}\n"
        f"{check}\n"
        f"【引き継ぎ情報】\n"
        f"ユーザーID: `{acc.user_id}`\n"
        f"パスワード: `{acc.pw}`\n"
        f"backup_key: `{acc.key}`\n"
        f"⚠️ ゲームのデータ復元からこのパスワードで引き継ぎ直してください",
        ephemeral=True
    )

@bot.tree.command(name="login", description="ゲームアカウントにログイン")
@app_commands.describe(user_id="ゲームのユーザーID", pw="引き継ぎパスワード(8文字)")
async def login(interaction: discord.Interaction, user_id: int, pw: str):
    global CURRENT_USER_ID, CURRENT_PW, CURRENT_KEY, LOGGED_IN
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(Account.load_pw, user_id, pw)
        CURRENT_USER_ID = user_id
        CURRENT_PW = pw
        CURRENT_KEY = acc.key
        LOGGED_IN = True
        await interaction.followup.send(
            f"ログインしました\nユーザーID: `{user_id}`\nステージ: {acc.get_stage()} / コイン: {acc.get_money('MONEY')}",
            ephemeral=True
        )
    except Exception as e:
        LOGGED_IN = False
        await interaction.followup.send(f"ログイン失敗: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="logout", description="ゲームアカウントからログアウト")
async def logout(interaction: discord.Interaction):
    global CURRENT_USER_ID, CURRENT_PW, CURRENT_KEY, LOGGED_IN
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    CURRENT_USER_ID = None
    CURRENT_PW = None
    CURRENT_KEY = None
    LOGGED_IN = False
    await interaction.response.send_message("ログアウトしました", ephemeral=True)

@bot.tree.command(name="status", description="セーブ情報を表示")
async def status(interaction: discord.Interaction):
    if not is_owner(interaction) or not require_login(interaction):
        await interaction.response.send_message("ログインが必要です", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        await interaction.followup.send(
            f"ユーザーID: {CURRENT_USER_ID}\nコイン: {acc.get_money('MONEY')}\nステージ: {acc.get_stage()}",
            ephemeral=True
        )
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="stage", description="ステージを設定")
@app_commands.describe(num="設定するステージ")
async def stage(interaction: discord.Interaction, num: int):
    if not is_owner(interaction) or not require_login(interaction):
        await interaction.response.send_message("ログインが必要です", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        acc.set_stage(num)
        await save_and_report(acc, interaction, f"ステージを {num} に設定しました")
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="money", description="通貨を設定または加算")
@app_commands.describe(kind="通貨種別", amount="値", add="Trueなら加算")
@app_commands.choices(kind=[app_commands.Choice(name=t, value=t) for t in MONEY_TYPES])
async def money(interaction: discord.Interaction, kind: app_commands.Choice[str], amount: int, add: bool = False):
    if not is_owner(interaction) or not require_login(interaction):
        await interaction.response.send_message("ログインが必要です", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        t = kind.value
        if add:
            acc.add_money(t, amount)
            prefix = f"{t} を {amount} 加算しました"
        else:
            acc.set_money(t, amount)
            prefix = f"{t} を {amount} に設定しました"
        await save_and_report(acc, interaction, prefix)
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="create", description="全クリ状態の新規アカウントを作成")
async def create(interaction: discord.Interaction):
    global CURRENT_USER_ID, CURRENT_PW, CURRENT_KEY, LOGGED_IN
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(Account.create)
        apply_all_clear(acc)
        await asyncio.to_thread(acc.save)
        CURRENT_USER_ID = acc.user_id
        CURRENT_PW = acc.pw
        CURRENT_KEY = acc.key
        LOGGED_IN = True
        await interaction.followup.send(
            f"全クリ状態の新規アカウントを作成し、ログインしました\n"
            f"ユーザーID: `{acc.user_id}`\n"
            f"パスワード: `{acc.pw}`\n"
            f"backup_key: `{acc.key}`",
            ephemeral=True
        )
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="god", description="全クリ＋全スキップ＋カンスト")
@app_commands.describe(stage="ステージ", money="コイン")
async def god(interaction: discord.Interaction, stage: int = 999, money: int = 999999999):
    if not is_owner(interaction) or not require_login(interaction):
        await interaction.response.send_message("ログインが必要です", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        apply_all_clear(acc, stage, money)
        await save_and_report(acc, interaction, f"全クリ状態に設定しました (stage={stage}, money={money})")
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="skipstory", description="ストーリー関連のフラグ・カウンタを全スキップ")
async def skipstory(interaction: discord.Interaction):
    if not is_owner(interaction) or not require_login(interaction):
        await interaction.response.send_message("ログインが必要です", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        apply_story_skip(acc)
        cleanup_extra_story_flags(acc, keep_max_id=50)
        await save_and_report(acc, interaction, "ストーリーを全スキップしました")
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="allitems", description="全アイテム・素材・下僕をカンスト")
async def allitems(interaction: discord.Interaction):
    if not is_owner(interaction) or not require_login(interaction):
        await interaction.response.send_message("ログインが必要です", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        apply_all_items(acc)
        await save_and_report(acc, interaction, "全アイテム・素材・下僕をカンストしました")
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="findstory", description="ストーリー進行キーを検索")
async def findstory(interaction: discord.Interaction):
    if not is_owner(interaction) or not require_login(interaction):
        await interaction.response.send_message("ログインが必要です", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        sd = acc._save
        blocks = []
        for kw in ("STORY_FLAG", "STORY", "TUTORIAL", "PROLOGUE", "CHAPTER", "SCENARIO", "STAGE_COUNT"):
            ks = sd.find(kw)
            lines = [f"■ {kw}: {len(ks)}件"]
            for k in ks[:15]:
                lines.append(f"  {k} = {sd.get_value(k)}")
            if len(ks) > 15:
                lines.append(f"  ...他 {len(ks)-15}件")
            blocks.append("\n".join(lines))
        msg = "\n".join(blocks)
        if len(msg) > 1900:
            msg = msg[:1900] + "\n...(省略)"
        await interaction.followup.send(f"```\n{msg}\n```", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="setkey", description="任意のキーの値を直接書き換える")
@app_commands.describe(key="キー名", value="新しい値")
async def setkey(interaction: discord.Interaction, key: str, value: str):
    if not is_owner(interaction) or not require_login(interaction):
        await interaction.response.send_message("ログインが必要です", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        sd = acc._save
        if not sd.has(key):
            await interaction.followup.send(f"キーが存在しません: `{key}`", ephemeral=True)
            return
        tag = sd.get_type(key)
        if tag == "int":
            val = int(value)
        elif tag == "BigInteger":
            val = str(int(value))
        elif tag == "float":
            val = float(value)
        elif tag == "bool":
            val = value.lower() in ("true", "1", "yes")
        else:
            val = value
        sd.set_value(key, val)
        await save_and_report(acc, interaction, f"{key} を {val} に設定しました")
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="debug", description="内部キー確認")
async def debug(interaction: discord.Interaction):
    if not is_owner(interaction) or not require_login(interaction):
        await interaction.response.send_message("ログインが必要です", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        sd = acc._save
        lines = [
            f"USER_ID: {sd.get_value('USER_ID_SAVE_KEY')}",
            f"CURRENT_STAGE(d1): {sd.get_value(key_current_stage(1))}",
            f"MAX_STAGE(d1): {sd.get_value(key_max_stage(1))}",
            f"acc.key: {acc.key}",
        ]
        for prefix in ("STORY", "TUTORIAL", "CURRENT_PLAYER_STAGE_COUNT"):
            ks = sd.find(prefix)
            lines.append(f"{prefix} keys: {len(ks)}")
            for k in ks[:10]:
                lines.append(f"  {k} = {sd.get_value(k)}")
        msg = "\n".join(lines)
        if len(msg) > 1900:
            msg = msg[:1900] + "\n...(省略)"
        await interaction.followup.send(f"```\n{msg}\n```", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    global CURRENT_USER_ID, CURRENT_PW, CURRENT_KEY, LOGGED_IN
    env_uid = os.environ.get("GAME_USER_ID")
    env_pw = os.environ.get("GAME_PW")
    if env_uid and env_pw:
        try:
            uid = int(env_uid)
            acc = await asyncio.to_thread(Account.load_pw, uid, env_pw)
            CURRENT_USER_ID = uid
            CURRENT_PW = env_pw
            CURRENT_KEY = acc.key
            LOGGED_IN = True
            print(f"Auto-logged in as {uid}")
        except Exception as e:
            print(f"Auto-login failed: {e}")

bot.run(DISCORD_TOKEN)
