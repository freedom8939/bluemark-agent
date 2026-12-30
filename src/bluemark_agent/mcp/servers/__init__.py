from functools import partial

from . import deploy, docs
from .amap import amap_client
from .local import local_client

SERVERS = {
    "docs": partial(local_client, "docs", docs.TOOLS),
    "deploy": partial(local_client, "deploy", deploy.TOOLS),
    "amap": amap_client,
}
