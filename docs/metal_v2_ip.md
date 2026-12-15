# metal_v2_ip

A module to manage metal ip entities.

## Synopsis

- Manages ip entities in the metal-apiserver.
- Requires metal-stack-api to be installed.
- Authentication can be provided via the *api_url* and *api_token* options or the METAL_APIV2_URL and METAL_APIV2_TOKEN environment variables.
- An optional *api_timeout* can be set to limit the request duration.

## Requirements

- [metal-stack-api](https://github.com/metal-stack/api)

## Parameters

| Parameter | Type | Required | Default | Choices | Comments |
|-----------|------|----------|---------|---------|----------|
| `address_family` | str | no |  | `ipv4`, `ipv6` | The address family of the ip to allocate, only used on creation. Only needs to be provided when the network contains prefixes of both address families. |
| `description` | str | no |  |  | The description of the ip. |
| `identifier` | str | yes |  |  | A resource identifier for resources that have auto-generated uuids. The identifier gets stored in the resource labels. With this, the module can figure out if the resource already exists using the identifier label. If multiple resources with the same identifier label are found, the module will throw an error. |
| `ip` | str | no |  |  | A specific ip address to allocate. If not given, a random ip address is allocated from the network. This field cannot be changed after the ip was allocated. |
| `labels` | str | no |  |  | The labels of the ip. Set to empty dict in order to clean existing. |
| `machine` | str | no |  |  | The uuid of the machine to associate the ip with, only used on creation. |
| `name` | str | no |  |  | The name of the ip. |
| `network` | str | no |  |  | The network to allocate the ip from. Required when *state=present*. This field cannot be changed after the ip was allocated. |
| `project` | str | yes |  |  | The project of the ip. This field cannot be changed after the ip was allocated. |
| `state` | str | no | `present` | `absent`, `present` | Assert the state of the ip. Use `present` to allocate or update an ip and `absent` to free it. |
| `type` | str | no | `ephemeral` | `ephemeral`, `static` | The type of the ip. |
| `use_latest_identifier` | str | no | `false` |  | If set to true and multiple resources with the same identifier label are found, the module acts on the latest created resource. If set to false (default) and multiple resources match, the module will fail with an error. |

## Return Values

| Key | Type | Returned | Description | Sample |
|-----|------|----------|-------------|--------|
| `address` | str | ifexisted | ip address | 203.0.113.10 |
| `id` | str | ifexisted | ip uuid | 9f9e6a0c-1a4e-4a8b-a3c2-5d3c7e0f4b11 |
| `ip` | dict | ifexisted | ip response | [sample_ip](#sample-sample_ip) |

#### Sample sample_ip

```json
{
  "description": "my static ip",
  "ip": "203.0.113.10",
  "meta": {
    "createdAt": "2025-01-01T12:00:00.00000000Z",
    "labels": {
      "labels": {
        "ci.metal-stack.io/id": "my-ip",
        "ci.metal-stack.io/manager": "ansible"
      }
    }
  },
  "name": "my-ip",
  "network": "internet",
  "project": "3e977e81-6ab5-4f28-b608-e7e94d62efb7",
  "type": "IP_TYPE_STATIC",
  "uuid": "9f9e6a0c-1a4e-4a8b-a3c2-5d3c7e0f4b11"
}
```

**Version added:** 2.18

## Examples

```yaml
- name: allocate a random static ip
  metal_v2_ip:
    identifier: my-ip
    name: my-ip
    description: my static ip
    project: 3e977e81-6ab5-4f28-b608-e7e94d62efb7
    network: internet
    type: static

- name: allocate a specific ip
  metal_v2_ip:
    identifier: my-specific-ip
    ip: 203.0.113.10
    project: 3e977e81-6ab5-4f28-b608-e7e94d62efb7
    network: internet
    type: static

- name: free an ip
  metal_v2_ip:
    identifier: my-ip
    project: 3e977e81-6ab5-4f28-b608-e7e94d62efb7
    state: absent
```

## Authors

- metal-stack

*status: preview, supported_by: community*
