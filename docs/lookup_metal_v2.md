# metal_v2

Query the metal-apiserver (v2 API)

## Synopsis

- Looks up entities in the metal-apiserver using the Get and List methods of the v2 API services.
- Any service of the v2 API that offers a Get or List method can be queried, e.g. machine, network, ip, partition, size, image, project, tenant, token, ...
- All keyword arguments that are not plugin options are used as fields of the request message, so the request can be shaped exactly like described in the API definition (https://github.com/metal-stack/api). Nested messages are passed as dicts, enums by name.
- Authentication can be provided via the *api_url* and *api_token* options, the `metal_apiv2_url` and `metal_apiv2_token` variables or the `METAL_APIV2_URL` and `METAL_APIV2_TOKEN` environment variables.
- Lookups run on the controller, so environment variables set with the `environment` keyword of a play or task are not visible to this plugin. Use the variables instead.

## Requirements

- [metal-stack-api](https://github.com/metal-stack/api)

## Parameters

| Parameter | Type | Required | Default | Choices | Comments |
|-----------|------|----------|---------|---------|----------|
| `_terms` | str | no |  |  | The first term is the method (`get` or `list`), the second one the entity. If only one term is given, it is the entity and the method defaults to `get`. Can be omitted when *method* and *entity* are passed as keyword arguments. |
| `api_timeout` | str | no |  |  | The request timeout in seconds. |
| `api_token` | str | no |  |  | The token used to authenticate against the metal-apiserver. |
| `api_url` | str | no |  |  | The url of the metal-apiserver. |
| `entity` | str | yes |  |  | The entity to look up, which is the name of the service in snake case (e.g. `machine`, `size_reservation`). |
| `method` | str | no | `get` | `get`, `list` | `get` returns a single entity. `list` returns a list of entities. |
| `scope` | str | no | `api` | `api`, `admin` | The API scope to use. `admin` requires a token with admin permissions. |

## Return Values

| Key | Type | Returned | Description | Sample |
|-----|------|----------|-------------|--------|
| `_raw` | raw |  | For `get` the entity as a dict, for `list` a list of entities. Field names are camel-cased as in the JSON representation of the API (same as in the v2 modules). |  |

**Version added:** 2.22

## Examples

```yaml
- name: Fetch a single machine
  ansible.builtin.debug:
    msg: "{{ lookup('metal_v2', 'get', 'machine', uuid='3e977e81-6ab5-4f28-b608-e7e94d62efb7', project=project_id) }}"

- name: List all partitions
  ansible.builtin.set_fact:
    partitions: "{{ lookup('metal_v2', 'list', 'partition') }}"

- name: List the networks of a project filtered by labels
  ansible.builtin.set_fact:
    networks: "{{ lookup('metal_v2', 'list', 'network', project=project_id, query={'labels': {'labels': {'purpose': 'test'}}}) }}"

- name: List all tenants using the admin api
  ansible.builtin.set_fact:
    tenants: "{{ lookup('metal_v2', method='list', entity='tenant', scope='admin') }}"
```

## Authors

- metal-stack

*status: stableinterface, supported_by: community*
