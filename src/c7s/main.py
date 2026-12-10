import argparse
import json
import os
import tempfile
from pathlib import Path

from boot import Boot
from cdi import Context, Singleton
from config import ConfigFactory
from config.profile_config_loader import ProfileConfigLoader

from .alias import offer_alias
from .api import ResourceClient
from .ui import Browser


class LocalState:
    def __init__(self, directory):
        self.directory = directory

    def read(self, name):
        try:
            state = json.loads((self.directory / name).read_text(encoding="utf-8"))
            return state if isinstance(state, dict) else {}
        except (OSError, ValueError):
            return {}

    def write(self, name, data):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.directory, delete=False, mode="w", encoding="utf-8") as temp:
            try:
                json.dump(data, temp)
                temp.close()
                os.replace(temp.name, self.directory / name)
            finally:
                Path(temp.name).unlink(missing_ok=True)


class Application:
    def __init__(self):
        self.resource_client = None
        self.local_state = None

    def run(self, namespace=None):
        self.resource_client.connect()
        Browser(self.resource_client, self.local_state, namespace).run()


def context(directory):
    sources = ProfileConfigLoader.load(base_path=str(directory), fallback={
        "boot": {"banner-mode": "off"},
        "c7s": {"server": "http://localhost:8080/iac"},
    })
    return Boot.boot({
        "config": ConfigFactory.get_config(sources),
        "contexts": [Context([
            Singleton(ResourceClient),
            Singleton({"name": "local_state", "reference": LocalState(directory)}),
            Singleton(Application),
        ])],
        "run": False,
    })


def main():
    parser = argparse.ArgumentParser(description="Browse Chthonios resources")
    parser.add_argument("-n", "--namespace", help="list all resources in this namespace")
    args = parser.parse_args()
    try:
        directory = Path.home() / ".chthonios" / "c7s"
        offer_alias(directory)
        context(directory).get("application").run(args.namespace)
    except (ValueError, OSError) as error:
        raise SystemExit(f"c7s: {error}") from error


if __name__ == "__main__":
    main()
