import sys
import io
from pathlib import Path

# 在导入 app 之前，确保项目根目录在 path 中
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    # 切换到内存数据库
    import app.config as cfg
    cfg.DATABASE_URL = "sqlite:///:memory:"

    from app.database import engine
    from app.models import Base
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    from app.main import app
    with TestClient(app) as c:
        yield c


def test_app_imports():
    from app.main import app
    from app.models import Account, Collection, ManualCollection
    from app.models import Influencer, AnalysisResult, CollectionTask, AuthSession
    assert "小红书" in app.title
    # 确认所有模型类可导入
    assert Account is not None
    assert Influencer is not None


def test_root_redirect(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307, 200)


def test_admin_page(client):
    r = client.get("/admin")
    assert r.status_code == 200


def test_api_docs(client):
    r = client.get("/docs")
    assert r.status_code == 200


def test_collect_all_no_accounts(client):
    r = client.post("/api/collect/all")
    # 空数据库时可能 200（返回空结果）或 422（无活跃账号），都是正常情况
    assert r.status_code in (200, 422)
