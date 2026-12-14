import json, time, urllib.request as http, urllib.error, urllib.parse
from updater import Problem, latest
from settings import CONFIG


class Redirect(http.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urlsplit(newurl)
        if target.scheme != "https" or not (target.hostname or "").endswith(
            ".githubusercontent.com"
        ):
            raise Problem("Неожиданный адрес загрузки.")
        return http.Request(newurl, headers={"User-Agent": "WorkloadPlanner"})


def request(path, token=None, form=None, binary=False):
    headers = {
        "Accept": "application/octet-stream" if binary else "application/json",
        "User-Agent": "WorkloadPlanner",
    }
    url = ("https://github.com/login/" if form else "https://api.github.com/") + path
    req = http.Request(
        url,
        data=urllib.parse.urlencode(form).encode() if form else None,
        headers=headers,
    )
    if token:
        req.add_unredirected_header("Authorization", "Bearer " + token)
    try:
        return http.build_opener(Redirect()).open(req, timeout=10)
    except urllib.error.HTTPError as ex:
        if ex.code in (401, 403, 404):
            raise Problem(
                "Проверьте доступ к репозиторию, лимит GitHub или подключите аккаунт повторно."
            ) from None
        raise Problem("Сервис GitHub временно недоступен.") from None
    except OSError:
        raise Problem("Нет связи с GitHub. Можно работать без интернета.") from None


def api(*args, **kwargs):
    with request(*args, **kwargs) as stream:
        return json.loads(stream.read(16 * 1024**2))


def repo():
    return "repos/{owner}/{repo}/".format(**CONFIG)


def releases(version, test, token):
    for auth in ([None, token] if token else [None]):
        try:
            rows = api(repo() + "releases?per_page=100", auth)
            return latest(rows, version, test), auth
        except Problem:
            if auth == token:
                raise


def download(row, auth, path, cancel, progress):
    asset = CONFIG["asset"]
    ids = {a["name"]: int(a["id"]) for a in row["assets"]}

    def open_asset(name):
        if name not in ids:
            raise Problem("В релизе отсутствует ZIP или файл SHA-256.")
        return request(repo() + "releases/assets/" + str(ids[name]), auth, binary=True)

    with open_asset(asset + ".sha256") as stream:
        checksum = stream.read(1024).decode("ascii").split()
        if not checksum:
            raise Problem("Пустая контрольная сумма.")
    with open_asset(asset) as stream, path.open("xb") as out:
        while True:
            if cancel.is_set():
                raise Problem("Скачивание отменено.")
            block = stream.read(256 * 1024)
            if not block:
                break
            out.write(block)
            if out.tell() > 200 * 1024**2:
                raise Problem("Превышен размер загрузки.")
            progress(f"Скачано {out.tell()/1024**2:.1f} МБ")
    return checksum[0]


def authorize(cancel, show):
    client = CONFIG.get("client_id")
    if not client:
        raise Problem(
            "Укажите публичный Client ID GitHub App в config.json. См. инструкцию."
        )
    info = api("device/code", form={"client_id": client})
    if "user_code" not in info:
        raise Problem("Проверьте настройки Device Flow в GitHub App.")
    show(info["user_code"])
    interval = info.get("interval", 5)
    until = time.monotonic() + info["expires_in"]
    while time.monotonic() < until and not cancel.wait(interval):
        reply = api(
            "oauth/access_token",
            form={
                "client_id": client,
                "device_code": info["device_code"],
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
        )
        if "access_token" in reply:
            return reply["access_token"]
        if reply.get("error") == "slow_down":
            interval += 5
        elif reply.get("error") != "authorization_pending":
            break
    raise Problem("Вход отменён или срок кода истёк.")
