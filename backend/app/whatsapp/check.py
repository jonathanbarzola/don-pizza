"""Check only this app and WABA, without printing credentials or customer data."""

import argparse
import sqlite3
from urllib.parse import urlsplit

import httpx

from .cloud import ROOT, Settings


def check(config: Settings, callback: str, subscribe: bool, client: httpx.Client) -> bool:
    auth = {"Authorization": "Bearer " + config.token}

    def call(path: str, *, headers=auth, method="GET", params=None):
        response = client.request(method, path, headers=headers, params=params)
        if not response.is_success:
            raise RuntimeError(
                f"Graph API HTTP {response.status_code}. Revisa el token, App Secret y permisos."
            )
        return response.json()

    def list_all(path: str, headers=auth):
        after = None
        for _ in range(10):
            result = call(path, headers=headers, params={"after": after} if after else None)
            yield from result["data"]
            if not result.get("paging", {}).get("next"):
                return
            after = result["paging"]["cursors"]["after"]
        raise RuntimeError("Paginación incompleta, no se puede comprobar la cuenta.")

    app_id = call("app", params={"fields": "id"})["id"]
    if not config.secret or not app_id.isdigit():
        raise RuntimeError("Falta WHATSAPP_APP_SECRET o el identificador de la app.")
    app_auth = {"Authorization": f"Bearer {app_id}|{config.secret}"}
    subscribed = list(list_all(f"{app_id}/subscriptions", app_auth))
    matches = [
        s
        for s in subscribed
        if s.get("object") == "whatsapp_business_account"
        and s.get("active")
        and s.get("callback_url") == callback
    ]
    field = any(f.get("name") == "messages" for s in matches for f in s.get("fields", []))
    phones = {p["id"] for p in list_all(config.business_id + "/phone_numbers")}
    path = config.business_id + "/subscribed_apps"

    def apps():
        return {row["whatsapp_business_api_data"]["id"] for row in list_all(path)}

    before = apps()
    print(
        "Callback activo y correcto:",
        bool(matches),
        "| messages:",
        field,
        "| número en cuenta:",
        config.phone_id in phones,
        "| app en cuenta:",
        app_id in before,
    )
    if not field or config.phone_id not in phones:
        return False
    if app_id in before:
        return True
    if not subscribe:
        return False
    if phones != {config.phone_id}:
        raise RuntimeError("Se esperaba una cuenta con un único número de prueba.")
    if not call(path, method="POST").get("success"):
        raise RuntimeError("Meta no confirmó la suscripción.")
    after = apps()
    if not (before | {app_id}) <= after:
        raise RuntimeError("No se pudo verificar el conjunto final de apps.")
    print("App añadida. Suscripciones anteriores conservadas.")
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("callback")
    parser.add_argument(
        "--subscribe",
        action="store_true",
        help="Suscribir la app a la WABA si el callback y messages ya coinciden.",
    )
    args = parser.parse_args()
    url = urlsplit(args.callback)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.path != "/webhooks/whatsapp"
        or url.query
        or url.fragment
        or url.username is not None
    ):
        parser.error("Se necesita la URL HTTPS terminada en /webhooks/whatsapp.")
    config = Settings.load()
    try:
        with httpx.Client(
            base_url=f"https://graph.facebook.com/{config.version}/",
            timeout=10,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            ready = check(config, args.callback, args.subscribe, client)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        raise SystemExit("Error de consulta a Meta: " + type(exc).__name__) from None
    db = ROOT / "backend/data/whatsapp-echo.db"
    if db.is_file():
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
            print("Modo configurado:", config.mode)
            print(
                "Mensajes por estado:",
                conn.execute(
                    "SELECT state,error_code,count(*) FROM inbox GROUP BY state,error_code"
                ).fetchall(),
            )
            print(
                "Estados de Meta:",
                conn.execute(
                    "SELECT status,error_code,count(*) FROM receipts GROUP BY status,error_code"
                ).fetchall(),
            )
    if not ready:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
