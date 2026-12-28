from huisly_examples.new_build_projects import projects
from tests.conftest import MockApi, Reply, fixture


def test_new_build_projects(mock_api: MockApi) -> None:
    body = fixture("new-build-projects")
    mock_api.replies.extend([Reply(body), Reply(body)])
    client = mock_api.client()
    page = projects(client)
    assert page == body
    assert page["data"][0]["unitTypes"][0]["name"] == "Garden house"
    assert len(mock_api.requests) == 1
    projects(client, "next")
    query = {
        "placeType": "municipality",
        "placeSlug": "amsterdam-gsxxzjaz98rj",
        "listingType": "for-sale",
        "limit": "20",
    }
    for i, request in enumerate(mock_api.requests):
        assert request.method == "GET"
        assert request.path == "/data/v1/new-build-projects"
        assert request.query == (query if i == 0 else {**query, "cursor": "next"})
