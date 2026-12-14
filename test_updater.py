import hashlib, io, json, sqlite3, tempfile, threading, unittest, zipfile
from pathlib import Path
from unittest.mock import patch, Mock
from contextlib import closing
import settings, updater as u, github_client as gh, launcher
from version import VERSION


class Updates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for key in ["HOME", "LOCAL"]:
            p = patch.object(settings, key, self.root)
            p.start()
            self.addCleanup(p.stop)
        self.cancel = threading.Event()
        self.stage = self.root / "stage"
        self.app = self.root / "App"
        self.app.mkdir()
        (self.app / "old").touch()
        self.db = self.root / "planner.sqlite3"
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE original(id INTEGER)")
        self.prefs = self.root / "settings.json"
        self.prefs.write_text('{"testing":true}')
        self.zip = self.root / "test.zip"
        self.make_zip()
        name = gh.CONFIG["asset"]
        self.row = {
            "tag_name": "v2.0.0",
            "assets": [{"id": 1, "name": name}, {"id": 2, "name": name + ".sha256"}],
        }

    def make_zip(self, extra=None):
        with zipfile.ZipFile(self.zip, "w") as archive:
            archive.writestr(u.APP, "new")
            archive.writestr(u.MANIFEST, json.dumps({"version": "2.0.0"}))
            if extra:
                archive.writestr(extra, "invalid")
        self.sha = hashlib.sha256(self.zip.read_bytes()).hexdigest()

    def test_channels(self):
        stable = {"tag_name": "v1.1.0"}
        test = {"tag_name": "v2.1.0-beta.2", "prerelease": True}
        rows = [
            test,
            stable,
            {"tag_name": "v3.0.0", "draft": True},
            {"tag_name": "abc"},
        ]
        self.assertEqual(u.latest(rows, "1.1.0-alpha.5.6", False), stable)
        self.assertEqual(u.latest(rows, "1.1.0", True), test)
        self.assertIsNone(u.latest(rows, "1.1.0", False))
        self.assertGreater(u.order("1.2.0-alpha.10"), u.order("1.2.0-alpha.9"))

    def test_no_update(self):
        with patch.object(gh, "api", return_value=[]):
            self.assertEqual(gh.releases(VERSION, False, None), (None, None))

    def test_public_and_private(self):
        for private in [False, True]:
            token = "dummy" if private else None
            replies = ([u.Problem("Нет доступа")] if private else []) + [[self.row]]
            with patch.object(gh, "api", side_effect=replies):
                row, auth = gh.releases("1.0.0", False, token)
            self.assertEqual(auth, token)
            with patch.object(
                gh,
                "request",
                side_effect=[
                    io.BytesIO(self.sha.encode()),
                    io.BytesIO(self.zip.read_bytes()),
                ],
            ) as req:
                target = self.root / str(private)
                self.assertEqual(
                    gh.download(row, auth, target, self.cancel, Mock()), self.sha
                )
                self.assertEqual(target.read_bytes(), self.zip.read_bytes())
                self.assertEqual(req.call_args.args[1], token)

    def test_auth(self):
        with patch.dict(gh.CONFIG, client_id="test"), patch.object(
            gh,
            "api",
            side_effect=[
                {
                    "device_code": "test",
                    "user_code": "123",
                    "expires_in": 2,
                    "interval": 0,
                },
                {"access_token": "fake"},
            ],
        ):
            self.assertEqual(gh.authorize(self.cancel, Mock()), "fake")

    def test_network(self):
        for exc in [
            OSError("secret"),
            gh.urllib.error.HTTPError("", 503, "secret", {}, None),
        ]:
            with patch.object(gh.http, "build_opener") as op:
                op.return_value.open.side_effect = exc
                with self.assertRaises(u.Problem) as ex:
                    gh.api("user")
                self.assertNotIn("secret", str(ex.exception))

    def test_missing_and_cancel(self):
        with self.assertRaises(u.Problem):
            gh.download({"assets": []}, None, self.zip, self.cancel, Mock())
        self.cancel.set()
        with patch.object(
            gh,
            "request",
            side_effect=[io.BytesIO(self.sha.encode()), io.BytesIO(b"data")],
        ):
            with self.assertRaisesRegex(u.Problem, "отменено"):
                gh.download(self.row, None, self.root / "download", self.cancel, Mock())

    def test_invalid_archive(self):
        with self.assertRaises(u.Problem):
            u.unpack(self.zip, "0" * 64, self.stage, "2.0.0")
        self.make_zip("../bad")
        with self.assertRaises(u.Problem):
            u.unpack(self.zip, self.sha, self.stage, "2.0.0")
        self.zip.write_bytes(b"bad")
        with self.assertRaises(zipfile.BadZipFile):
            u.unpack(self.zip, hashlib.sha256(b"bad").hexdigest(), self.stage, "2.0.0")

    def test_install(self):
        u.unpack(self.zip, self.sha, self.stage, "2.0.0")

        def launch(*args, WP_READY):
            (self.root / ("ready-" + WP_READY)).write_text("2.0.0")
            return Mock(poll=lambda: None)

        u.install(self.stage, "2.0.0", self.cancel, launch)
        self.assertEqual((self.root / u.APP).read_text(), "new")
        self.assertEqual(json.loads(self.prefs.read_text()), {"testing": True})
        self.assertTrue(list((self.root / "Backups").glob("*.sqlite3")))

    def test_rollback(self):
        u.unpack(self.zip, self.sha, self.stage, "2.0.0")

        def fail(*args, **kwargs):
            if kwargs:
                with closing(sqlite3.connect(self.db)) as db:
                    db.execute("DROP TABLE original")
                raise OSError()

        with self.assertRaisesRegex(u.Problem, "Восстановлена"):
            u.install(self.stage, "2.0.0", self.cancel, fail)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("SELECT * FROM original")
        self.assertTrue((self.app / "old").exists())

    def test_access_denied(self):
        with patch.object(Path, "rename", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                u.install(self.stage, "2.0.0", self.cancel, Mock())
        self.assertTrue((self.app / "old").exists())

    def test_blocked(self):
        with settings.lock(self.root / "running.lock"):
            self.cancel.set()
            with self.assertRaises(u.Problem):
                u.wait_closed(self.root, self.cancel)
        self.assertFalse((self.root / "shutdown.request").exists())

    def test_redirect(self):
        req = gh.http.Request(
            "https://api.github.com/", headers={"Authorization": "fake"}
        )
        other = gh.Redirect().redirect_request(
            req, None, 302, "", {}, "https://release-assets.githubusercontent.com/abc"
        )
        self.assertFalse(other.has_header("Authorization"))
        with self.assertRaises(u.Problem):
            gh.Redirect().redirect_request(
                req, None, 302, "", {}, "https://example.com/"
            )
