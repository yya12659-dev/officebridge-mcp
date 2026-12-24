import httpx
import pytest

from officebridge_mcp.errors import OfficeError, translate_tencent_error
from officebridge_mcp.providers.tencent_docs import TencentDocsProvider

CREDS = dict(access_token="tok", client_id="cid", open_id="oid")


def make_provider(handler):
    return TencentDocsProvider(transport=httpx.MockTransport(handler), **CREDS)


def ok(data):
    return httpx.Response(200, json={"ret": 0, "msg": "Succeed", "data": data})


async def test_search_builds_request_and_parses():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        return ok({"list": [{"ID": "300$AAA", "title": "预算", "type": "sheet",
                              "url": "https://docs.qq.com/sheet/AAA"}]})

    files = await make_provider(handler).search("预算", limit=10)
    assert "searchKey=%E9%A2%84%E7%AE%97" in seen["url"] or "searchKey=" in seen["url"]
    assert "searchType=title" in seen["url"]
    assert seen["headers"]["Access-Token"] == "tok"
    assert seen["headers"]["Client-Id"] == "cid"
    assert seen["headers"]["Open-Id"] == "oid"
    assert files[0].id == "300$AAA" and files[0].provider == "tencent-docs"


async def test_list_root_folder_encodes_slash():
    seen = {}

    def handler(request):
        seen["path"] = request.url.raw_path.decode()
        return ok({"list": []})

    assert await make_provider(handler).list_folder("/") == []
    assert seen["path"].endswith("/drive/v2/folders/%2F")


async def test_create_posts_form():
    seen = {}

    def handler(request):
        seen["body"] = request.content.decode()
        return ok({"ID": "300$BBB", "title": "纪要", "type": "doc",
                   "url": "https://docs.qq.com/doc/BBB"})

    created = await make_provider(handler).create("纪要", doc_type="doc")
    assert "type=doc" in seen["body"] and "folderID=%2F" in seen["body"]
    assert created.url.endswith("/doc/BBB")


async def test_create_rejects_bad_type_and_long_title():
    provider = make_provider(lambda r: ok({}))
    with pytest.raises(OfficeError):
        await provider.create("x", doc_type="nope")
    with pytest.raises(OfficeError):
        await provider.create("长" * 37)


async def test_metadata_read_usage_paths():
    paths = []

    def handler(request):
        paths.append(request.url.raw_path.decode())
        return ok({"ID": "300$AAA", "title": "t", "type": "doc"})

    provider = make_provider(handler)
    await provider.metadata("300$AAA")
    await provider.read("300$AAA")
    await provider.usage()
    assert paths[0].endswith("/drive/v2/files/300%24AAA/metadata")
    assert paths[1].endswith("/doc/v3/300%24AAA")
    assert paths[2].endswith("/drive/v2/util/resource-use")


async def test_error_code_translated():
    def handler(request):
        return httpx.Response(401, json={"ret": 37019, "msg": "token expired"})

    with pytest.raises(OfficeError) as exc:
        await make_provider(handler).search("x")
    assert exc.value.code == 37019
    assert "expired" in str(exc.value)


async def test_missing_credentials():
    provider = TencentDocsProvider(access_token="", client_id="", open_id="")
    with pytest.raises(OfficeError) as exc:
        await provider.usage()
    assert "TENCENT_DOCS_ACCESS_TOKEN" in str(exc.value)


def test_error_translations():
    assert "Rate limit" in translate_tencent_error(400007)
    assert "Not authorized" in translate_tencent_error(400006)
    assert "unknown" in translate_tencent_error(999999, "")
    assert "boom" in translate_tencent_error(999999, "boom")
