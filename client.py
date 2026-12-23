"""ぼくころ3 (君の目的はボクを殺すこと3) API クライアント

仕様 (apk/API_SPEC.md):
- 本番API: https://prod-bokukoro3.fundoshiapps.com/  平文JSON/フォーム、署名・暗号化なし
- バックアップAPI: https://bokukoro3-backup.fundoshiapps.com/api/v1/  POST JSON
  backup_data はセーブJSONを UTF-8 -> Base64 したもの (暗号化なし)
- 認証: user_id (+ 端末の device_id)。トークン発行なし。Play Integrity 不使用。
"""
import base64
import json

import requests

PROD_BASE = "https://prod-bokukoro3.fundoshiapps.com/"
BACKUP_BASE = "https://bokukoro3-backup.fundoshiapps.com/api/v1/"


class BokukoroError(Exception):
    pass


class BokukoroClient:
    def __init__(self, user_id=None, device_id="", lang="ja", platform="android"):
        self.user_id = user_id
        self.device_id = device_id
        self.lang = lang
        self.platform = platform
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "UnityPlayer/6000.0.58f2"

    # --- 本番API ---
    def _prod_get(self, path, params=None):
        r = self.session.get(PROD_BASE + path, params=params, timeout=30)
        return self._handle(r, path)

    def _prod_post_form(self, path, data=None):
        r = self.session.post(PROD_BASE + path, data=data or {}, timeout=30)
        return self._handle(r, path)

    @staticmethod
    def _handle(r, path):
        if r.status_code != 200:
            raise BokukoroError(f"HTTP {r.status_code} {path}: {r.text[:300]}")
        try:
            return r.json()
        except ValueError:
            return r.text

    def user_check_id(self, user_id):
        """ID重複チェック (GET user_checkId?userid=)"""
        return self._prod_get("user_checkId", params={"userid": user_id})

    def user_is_exist(self, user_id):
        return self._prod_get("user_isExist", params={"user_id": user_id})

    def user_get_account_type(self, user_id):
        return self._prod_get("user_getAccountType", params={"userid": user_id})

    def login(self, method="form"):
        """account_login。実機は NetworkHelper 汎用経由で静的には
        フォームPOST/GET 未断定のため method で切替可能にしておく。"""
        params = {
            "userid": self.user_id,
            "lang": self.lang,
            "device_id": self.device_id,
            "platform": self.platform,
            "is_bounty_available": "false",
        }
        if method == "get":
            return self._prod_get("account_login", params=params)
        return self._prod_post_form("account_login", data=params)

    def daily_check(self, method="form"):
        params = {
            "userid": self.user_id,
            "lang": self.lang,
            "device_id": self.device_id,
            "is_bounty_available": "false",
        }
        if method == "get":
            return self._prod_get("account_dailyCheck", params=params)
        return self._prod_post_form("account_dailyCheck", data=params)

    # --- バックアップAPI (セーブデータ) ---
    def _backup_post(self, path, payload):
        r = self.session.post(
            BACKUP_BASE + path,
            data=json.dumps(payload),
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=30,
        )
        return self._handle(r, path)

    def save_backup(self, backup_key, save_obj, backup_version=1):
        """セーブJSON(dict)を Base64 化してアップロード"""
        raw = json.dumps(save_obj, ensure_ascii=False).encode("utf-8")
        return self._backup_post("backup", {
            "user_id": self.user_id,
            "backup_key": backup_key,
            "backup_version": backup_version,
            "backup_data": base64.b64encode(raw).decode("ascii"),
        })

    def save_restore(self, backup_key):
        """セーブをダウンロードし dict で返す (data が Base64 のセーブJSON)"""
        res = self._backup_post("restore", {
            "user_id": self.user_id,
            "backup_key": backup_key,
        })
        if isinstance(res, dict) and res.get("data"):
            raw = base64.b64decode(res["data"])
            try:
                return json.loads(raw.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return {"_raw": raw.decode("utf-8", errors="replace"),
                        "_version": res.get("version")}
        return res

    def save_migrate(self, password):
        """手動リストア (引き継ぎ): user_id + password"""
        return self._backup_post("migrate", {
            "user_id": self.user_id,
            "password": password,
        })

    def save_delete(self, backup_key):
        return self._backup_post("delete", {
            "user_id": self.user_id,
            "backup_key": backup_key,
        })
