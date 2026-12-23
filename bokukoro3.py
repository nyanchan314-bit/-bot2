"""ぼくころ3 簡易ラッパー。

    from bokukoro3 import Account

    acc = Account.create()                  # 新規アカウント
    acc = Account.load(user_id, backup_key) # サーバから開く
    acc = Account.load_pw(user_id, pw)      # 引き継ぎパスワードで開く

    acc.set_money("MONEY", 999999)
    acc.set_stage(100)
    acc.save()                              # サーバへ保存

通貨の種別: MONEY / IAP_ITEM / RELIC / GOD_JUICE / DUNGEON_PT / GOD_BALL / VIP_PT
ここに無い項目は acc.get(キー) / acc.set(キー, 値) で直接触る。
"""
import random
import uuid

from client import BokukoroClient
from save_editor import SaveData, key_current_stage, key_max_stage

__all__ = ["Account", "random_key"]


def random_key():
    """本物と同じ GUID 形式の backup_key をランダム生成する。"""
    return str(uuid.uuid4())


class Account:
    def __init__(self, user_id, key=None, pw=None):
        self.user_id = int(user_id)
        self.key = key            # backup_key (GUID形式)
        self._pw = pw
        self._cli = BokukoroClient(user_id=self.user_id)
        self._save = SaveData({})

    @property
    def pw(self):
        """引き継ぎパスワード (key の先頭8文字)。"""
        return self.key[:8] if self.key else self._pw

    # ----- 開く / 作る -----
    @classmethod
    def create(cls):
        acc = cls(random.randint(100_000_000, 999_999_999),
                  key=random_key())
        res = acc._cli.login()
        if not (isinstance(res, dict) and res.get("result_code") == 0):
            raise RuntimeError(f"登録失敗: {res}")
        acc._save.set_user_id(acc.user_id)
        acc.save()
        return acc

    @classmethod
    def load(cls, user_id, key):
        acc = cls(user_id, key=key)
        acc._save = SaveData(acc._cli.save_restore(key))
        return acc

    @classmethod
    def load_pw(cls, user_id, pw):
        acc = cls(user_id, pw=pw)
        res = acc._cli.save_migrate(pw)
        if not (isinstance(res, dict) and res.get("data")):
            raise RuntimeError(f"引き継ぎ失敗: {res}")
        acc._save = SaveData.from_b64(res["data"])
        return acc

    # ----- 保存 -----
    def save(self):
        """サーバへアップロード。key が無ければ自動生成される。"""
        if not self.key:
            self.key = random_key()
        self._cli.save_backup(self.key, self._save.data)

    def new_key(self):
        """backup_key をランダムに作り直す (次回 save() から有効)。"""
        self.key = random_key()
        return self.key

    # ----- 通貨 -----
    def get_money(self, kind, dungeon=1):
        return self._save.get_game_money(kind, dungeon)

    def set_money(self, kind, num, dungeon=1):
        self._save.set_game_money(kind, num, dungeon)

    # ----- ステージ -----
    def get_stage(self, dungeon=1):
        return self._save.get_value(key_current_stage(dungeon))

    def set_stage(self, num, dungeon=1):
        self._save.set_current_stage(num, dungeon)
        self._save.set_max_stage(num, dungeon)

    # ----- その他よく使うもの -----
    def set_player_lv(self, kind, lv, dungeon=1):  # kind: attack/money/critical
        self._save.set_player_lv(kind, lv, dungeon)

    def set_servant_lv(self, servant_id, lv):
        self._save.set_servant_lv(servant_id, lv)

    # ----- 生キー (なんでも) -----
    def get(self, key, default=None):
        return self._save.get_value(key, default)

    def set(self, key, value):
        self._save.set_value(key, value)
