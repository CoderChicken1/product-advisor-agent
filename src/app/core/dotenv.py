"""Doc .env bang thu vien chuan.

Khong dung pydantic-settings o day vi script eval phai chay duoc khi
chi cai phu thuoc toi thieu. `app.core.config` van la cho cau hinh
cua ung dung; day chi la buoc nap bien moi truong truoc do.

Dung `setdefault`: bien moi truong that LUON thang gia tri trong .env,
nen chay mot lan voi model khac chi can dat bien truoc lenh.
"""

from __future__ import annotations

import os
from pathlib import Path


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())
