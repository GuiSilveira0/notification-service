import uuid

URL = "/api/v1/templates"


def body(**overrides) -> dict:
    data = {
        "name": f"tpl-{uuid.uuid4()}",
        "channel": "email",
        "subject_template": "Olá {{ nome }}",
        "body_template": "Bem-vindo, {{ nome }}!",
    }
    data.update(overrides)
    return data


async def test_create_returns_201(client):
    response = await client.post(URL, json=body(name="boas-vindas"))

    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "boas-vindas"
    assert data["channel"] == "email"
    assert data["body_template"] == "Bem-vindo, {{ nome }}!"
    assert data["id"]


async def test_create_duplicate_name_returns_409(client):
    await client.post(URL, json=body(name="duplicado"))

    response = await client.post(URL, json=body(name="duplicado"))

    assert response.status_code == 409


async def test_create_with_invalid_syntax_returns_422(client):
    response = await client.post(URL, json=body(body_template="Olá {{ nome"))

    assert response.status_code == 422


async def test_create_with_invalid_subject_syntax_returns_422(client):
    response = await client.post(URL, json=body(subject_template="{% if %}"))

    assert response.status_code == 422


async def test_create_with_empty_body_returns_422(client):
    response = await client.post(URL, json=body(body_template=""))

    assert response.status_code == 422


async def test_create_with_blank_name_returns_422(client):
    response = await client.post(URL, json=body(name="   "))

    assert response.status_code == 422


async def test_create_with_unknown_channel_returns_422(client):
    response = await client.post(URL, json=body(channel="fax"))

    assert response.status_code == 422


async def test_get_returns_template(client):
    created = (await client.post(URL, json=body())).json()

    response = await client.get(f"{URL}/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


async def test_get_unknown_returns_404(client):
    response = await client.get(f"{URL}/{uuid.uuid4()}")

    assert response.status_code == 404


async def test_list_returns_all_templates(client):
    await client.post(URL, json=body(name="a"))
    await client.post(URL, json=body(name="b"))

    response = await client.get(URL)

    assert response.status_code == 200
    assert sorted(item["name"] for item in response.json()) == ["a", "b"]


async def test_list_is_empty_when_there_are_no_templates(client):
    response = await client.get(URL)

    assert response.status_code == 200
    assert response.json() == []


async def test_update_changes_fields_but_not_channel(client):
    created = (await client.post(URL, json=body(name="antes"))).json()

    response = await client.put(
        f"{URL}/{created['id']}",
        json={"name": "depois", "body_template": "Novo {{ x }}", "subject_template": None},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "depois"
    assert data["body_template"] == "Novo {{ x }}"
    assert data["subject_template"] is None
    assert data["channel"] == "email"


async def test_update_keeping_the_same_name_is_allowed(client):
    created = (await client.post(URL, json=body(name="mesmo"))).json()

    response = await client.put(
        f"{URL}/{created['id']}",
        json={"name": "mesmo", "body_template": "Outro corpo"},
    )

    assert response.status_code == 200


async def test_update_to_name_of_another_template_returns_409(client):
    await client.post(URL, json=body(name="ocupado"))
    other = (await client.post(URL, json=body(name="livre"))).json()

    response = await client.put(
        f"{URL}/{other['id']}",
        json={"name": "ocupado", "body_template": "x"},
    )

    assert response.status_code == 409


async def test_update_unknown_returns_404(client):
    response = await client.put(
        f"{URL}/{uuid.uuid4()}",
        json={"name": "x", "body_template": "y"},
    )

    assert response.status_code == 404


async def test_update_with_invalid_syntax_returns_422(client):
    created = (await client.post(URL, json=body())).json()

    response = await client.put(
        f"{URL}/{created['id']}",
        json={"name": "x", "body_template": "{{ quebrado"},
    )

    assert response.status_code == 422


async def test_delete_returns_204_and_removes_template(client):
    created = (await client.post(URL, json=body())).json()

    response = await client.delete(f"{URL}/{created['id']}")

    assert response.status_code == 204
    assert (await client.get(f"{URL}/{created['id']}")).status_code == 404


async def test_delete_unknown_returns_404(client):
    response = await client.delete(f"{URL}/{uuid.uuid4()}")

    assert response.status_code == 404
