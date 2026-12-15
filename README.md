# Metal Ansible Modules

This repository contains modules and plugins for metal-stack.

The modules use [metal-python](https://github.com/metal-stack/metal-python) for accessing the metal-api. Please make sure you use the correct version of this repository in order to be compatible with the API.

The v2 modules require the [metal-stack-api](https://pypi.org/project/metal-stack-api/) python client from the [api](https://github.com/metal-stack/api) repository.

## Modules

| Module Name                                     | Description                           | Requirements |
| ----------------------------------------------- | ------------------------------------- | ------------ |
| [metal_ip](docs/metal_ip.md)                    | Manages metal-stack IP entities       | metal-python |
| [metal_firewall](docs/metal_firewall.md)        | Manages metal-stack firewall entities | metal-python |
| [metal_machine](docs/metal_machine.md)          | Manages metal-stack machine entities  | metal-python |
| [metal_network](docs/metal_network.md)          | Manages metal-stack network entities  | metal-python |
| [metal_project](docs/metal_project.md)          | Manages metal-stack project entities  | metal-python |

## V2 Modules

| Module Name                                                     | Description                            | Requirements    |
| --------------------------------------------------------------- | -------------------------------------- | --------------- |
| [metal_v2_admin_api_token](library/metal_v2_admin_api_token.py) | Manages metal-stack api token entities | metal-stack-api |
| [metal_v2_admin_project](library/metal_v2_admin_project.py)     | Manages metal-stack project entities   | metal-stack-api |
| [metal_v2_admin_tenant](library/metal_v2_admin_tenant.py)       | Manages metal-stack tenant entities    | metal-stack-api |
| [metal_v2_api_token](library/metal_v2_api_token.py)             | Manages metal-stack api token entities | metal-stack-api |
| [metal_v2_ip](library/metal_v2_ip.py)                           | Manages metal-stack ip entities        | metal-stack-api |
| [metal_v2_project](library/metal_v2_project.py)                 | Manages metal-stack project entities   | metal-stack-api |
| [metal_v2_tenant](library/metal_v2_tenant.py)                   | Manages metal-stack tenant entities    | metal-stack-api |


## Dynamic Inventories

| Inventory Name                              | Description                       |
| ------------------------------------------- | --------------------------------- |
| [metal](docs/inventory_metal.md)            | Dynamic inventory for metal-stack |

## Lookup Plugins

| Plugin Name                            | Description                         | Requirements    |
| -------------------------------------- | ----------------------------------- | --------------- |
| [metal](lookup_plugins/metal.py)       | Query the metal-api                 | metal-python    |
| [metal_v2](lookup_plugins/metal_v2.py) | Query the metal-apiserver (v2 API)  | metal-stack-api |

The `metal_v2` lookup plugin can query every service of the v2 API that provides a `Get` or `List` method. Keyword arguments are passed on as fields of the request message:

```yaml
- name: List machines of a project in a partition
  ansible.builtin.set_fact:
    machines: "{{ lookup('metal_v2', 'list', 'machine', project=project_id, query={'partition': 'partition-a'}) }}"
```

## Usage

It's convenient to use ansible-galaxy in order to use this project. For your project, set up a `requirements.yml`:

```yaml
- src: https://github.com/metal-stack/metal-ansible-modules.git
  name: metal-ansible-modules
  version: master
```

You can then download the roles with the following command:

```bash
ansible-galaxy install -r requirements.yml
```

Then reference the roles in your playbooks like this:

```yaml
- name: Deploy something
  hosts: localhost
  connection: local
  gather_facts: no
  roles:
    - metal-ansible-modules
```

## Develop

Here is one way how you can execute the modules locally for development:

- Start the [mini-lab](https://github.com/metal-stack/mini-lab)
- In the mini-lab folder set dev-env with `eval $(make dev-env)`
- Switch to this repository folder
- Adjust the proper API version you develop against in the [Dockerfile](./Dockerfile.test)
- Run `run-v2-test-example`
