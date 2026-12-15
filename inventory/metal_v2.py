#!/usr/bin/env python
"""Dynamic inventory for machines of the metal-apiserver (v2 API).

Only machines carrying the label ci.metal-stack.io/manager=ansible are part of the inventory.

By default the inventory uses the user api ("api" scope): it lists all projects the token has access to and
the machines of each of these projects. Using the "admin" scope lists all machines of the installation with
a single request, but it requires a token with admin permissions.

All group names only consist of letters, digits and underscores, so they are valid Ansible group names.
"""

import argparse
import json
import os
import re
import sys

import yaml

try:
    from connectrpc.code import Code
    from connectrpc.errors import ConnectError
    from google.protobuf.json_format import ParseDict, ParseError
    from metalstack.api.v2 import common_pb2, machine_pb2, network_pb2, project_pb2
    from metalstack.admin.v2 import machine_pb2 as admin_machine_pb2
    from metalstack.admin.v2 import project_pb2 as admin_project_pb2
    from metalstack.client import client as apiclient

    METAL_STACK_API_AVAILABLE = True
except ImportError:
    METAL_STACK_API_AVAILABLE = False

ANSIBLE_CI_MANAGED_KEY = "ci.metal-stack.io/manager"
ANSIBLE_CI_MANAGED_VALUE = "ansible"

SCOPES = ["api", "admin"]


class InventoryError(Exception):
    pass


class Configuration:
    def __init__(self, config=None):
        if config is not None:
            self._config = config
            return

        self._config = dict()

        path = os.environ.get("METAL_ANSIBLE_INVENTORY_V2_CONFIG")
        if path is None:
            # if the configuration path is not provided, the fallback file path is read if present
            fallback_path = os.path.join(
                os.path.dirname(__file__), "metal_v2_config.yaml")
            if os.path.isfile(fallback_path):
                path = fallback_path

        if path is not None:
            # if the configuration path is set explicitly, the file needs to be present and readable
            with open(path, "r") as f:
                self._config = yaml.safe_load(f) or dict()

    def url(self):
        return self._config.get("url") or os.environ.get("METAL_APIV2_URL")

    def token(self):
        return self._config.get("token") or os.environ.get("METAL_APIV2_TOKEN")

    def timeout(self):
        return self._config.get("timeout")

    def scope(self):
        return self._config.get("scope") or os.environ.get("METAL_ANSIBLE_INVENTORY_V2_SCOPE") or "api"

    def projects(self):
        return self._config.get("projects") or []

    def query(self):
        return self._config.get("query") or dict()

    def external_network_id(self):
        return self._config.get("external_network_id") or "internet"

    def static_machine_ip_mapping(self):
        return self._config.get("static_machine_ip_mapping") or dict()


def run():
    args = parse_arguments()

    if not METAL_STACK_API_AVAILABLE:
        # this allows to install metal-stack-api during playbook execution, just refresh the inventory
        # after installation
        return return_json(empty_inventory())

    if args.host:
        return return_json(host_vars(args.host))

    try:
        return_json(host_list(Configuration()))
    except InventoryError as e:
        sys.stderr.write("metal_v2 inventory: %s\n" % e)
        sys.exit(1)


def parse_arguments():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=False)
    group.add_argument(
        "--list",
        action="store_true",
        help="lists groups and hosts"
    )
    group.add_argument(
        "--host",
        help="returns host variables of the dynamic inventory source"
    )
    return parser.parse_args()


def create_client(**kwargs):
    return apiclient.Client(**kwargs)


def host_list(c):
    url = c.url()
    if not url:
        raise InventoryError("url or METAL_APIV2_URL must be provided")

    token = c.token()
    if not token:
        raise InventoryError("token or METAL_APIV2_TOKEN must be provided")

    scope = c.scope()
    if scope not in SCOPES:
        raise InventoryError("scope must be one of %s" % SCOPES)

    client_args = dict(baseurl=url)
    if c.timeout():
        client_args["timeout"] = c.timeout()
    client = create_client(**client_args)
    headers = dict(Authorization="Bearer " + token)

    query = _machine_query(c.query())

    def call(method, request):
        return _call(url, headers, method, request)

    if scope == "admin":
        projects, machines = _fetch_admin(client, call, query, c.projects())
    else:
        projects, machines = _fetch_api(client, call, query, c.projects())

    return _build_inventory(c, projects, machines)


ERROR_HINTS = {
    "unimplemented": "the endpoint does not exist, check that the url points to the metal-apiserver "
                     "(v2 api) without any path, e.g. https://api.example.com",
    "unauthenticated": "the token was not accepted, check that it is valid and not expired",
    "permission_denied": "the token is not allowed to call this endpoint",
}


def _call(url, headers, method, request):
    try:
        return method(request=request, headers=headers)
    except ConnectError as e:
        message = "calling %s at %s failed: %s (code: %s)" % (
            _endpoint(request), url, e.message, e.code.value)
        hint = ERROR_HINTS.get(e.code.value)
        if hint:
            message += ", " + hint
        raise InventoryError(message)


def _endpoint(request):
    # derives the endpoint from the request message, e.g. ProjectServiceListRequest -> ProjectService/List
    name = request.DESCRIPTOR.name
    service_end = name.index("Service") + len("Service")
    return "%s.%s/%s" % (request.DESCRIPTOR.file.package, name[:service_end], name[service_end:-len("Request")])


def _machine_query(raw):
    try:
        query = ParseDict(raw or dict(), machine_pb2.MachineQuery())
    except ParseError as e:
        raise InventoryError("invalid machine query: %s" % e)

    # only machines managed by ansible are part of the inventory, the filter is applied by the api
    query.allocation.labels.labels[ANSIBLE_CI_MANAGED_KEY] = ANSIBLE_CI_MANAGED_VALUE

    return query


def _fetch_api(client, call, query, project_ids):
    api = client.apiv2()

    projects = call(api.project().list,
                    project_pb2.ProjectServiceListRequest()).projects
    if project_ids:
        projects = [p for p in projects if p.uuid in project_ids]

    machines = []
    for project in projects:
        request = machine_pb2.MachineServiceListRequest(
            project=project.uuid, query=query)
        machines.extend(call(api.machine().list, request).machines)

    return projects, machines


def _fetch_admin(client, call, query, project_ids):
    admin = client.adminv2()

    projects = call(admin.project().list,
                    admin_project_pb2.ProjectServiceListRequest()).projects

    request = admin_machine_pb2.MachineServiceListRequest(query=query)
    machines = call(admin.machine().list, request).machines
    if project_ids:
        machines = [m for m in machines if m.allocation.project in project_ids]

    return projects, machines


def _build_inventory(c, projects, machines):
    hostvars = dict()
    inventory = empty_inventory()
    inventory["_meta"]["hostvars"] = hostvars

    tenants = {p.uuid: p.tenant for p in projects}
    static_machine_ip_mapping = c.static_machine_ip_mapping()

    for machine in machines:
        if not machine.uuid or not machine.HasField("allocation"):
            continue

        allocation = machine.allocation
        labels = dict(allocation.meta.labels.labels)
        if labels.get(ANSIBLE_CI_MANAGED_KEY) != ANSIBLE_CI_MANAGED_VALUE:
            continue

        hostname = allocation.hostname or allocation.name
        if not hostname:
            continue

        internal_ip = _first_ip(
            n for n in allocation.networks if n.network_type == network_pb2.NETWORK_TYPE_CHILD)
        external_ip = _first_ip(
            n for n in allocation.networks if n.network == c.external_network_id())

        ansible_host = external_ip or allocation.hostname or allocation.name

        is_machine = allocation.allocation_type == machine_pb2.MACHINE_ALLOCATION_TYPE_MACHINE
        is_firewall = allocation.allocation_type == machine_pb2.MACHINE_ALLOCATION_TYPE_FIREWALL

        size_id = machine.size.id or None
        partition_id = machine.partition.id or None
        rack_id = machine.rack or None
        image_id = allocation.image.id or None
        project_id = allocation.project or None
        tenant_id = tenants.get(allocation.project)

        hostvars[hostname] = dict(
            ansible_host=static_machine_ip_mapping.get(hostname, ansible_host),
            ansible_user="metal",
            metal_allocated_at=_timestamp(allocation.meta, "created_at"),
            metal_created_by=allocation.created_by,
            metal_id=machine.uuid,
            metal_name=allocation.name,
            metal_event_log=[
                dict(
                    event=_enum_string(
                        e.DESCRIPTOR.fields_by_name["event"], e.event),
                    message=e.message,
                    time=_timestamp(e, "time"),
                )
                for e in machine.recent_provisioning_events.events
            ],
            metal_hostname=allocation.hostname,
            metal_description=allocation.description,
            metal_rack_id=rack_id,
            metal_room=machine.room or None,
            metal_partition=partition_id,
            metal_project=project_id,
            metal_size=size_id,
            metal_image=image_id,
            metal_image_expiration=_timestamp(allocation.image, "expires_at"),
            metal_tenant=tenant_id,
            metal_is_firewall=is_firewall,
            metal_is_machine=is_machine,
            metal_internal_ip=internal_ip,
            metal_external_ip=external_ip,
            metal_labels=labels,
        )

        if is_machine:
            _add_to_group(inventory, "metal", hostname)
            _add_to_group(inventory, _group_name(
                "project", project_id), hostname)
            _add_to_group(inventory, _group_name(
                "tenant", tenant_id), hostname)
            _add_to_group(inventory, _group_name("size", size_id), hostname)
            _add_to_group(inventory, _group_name(
                "partition", partition_id), hostname)
            _add_to_group(inventory, _group_name("image", image_id), hostname)
            _add_to_group(inventory, _group_name("rack", rack_id), hostname)
        elif is_firewall:
            _add_to_group(inventory, "metal_firewalls", hostname)

    return inventory


def _first_ip(networks):
    for network in networks:
        if len(network.ips) > 0:
            return network.ips[0]
    return None


def _timestamp(message, field):
    if not message.HasField(field):
        return None
    return getattr(message, field).ToJsonString()


def _enum_string(field, value):
    enum_value = field.enum_type.values_by_number.get(value)
    if enum_value is None:
        return None
    return enum_value.GetOptions().Extensions[common_pb2.enum_string_value] or enum_value.name


def _group_name(prefix, value):
    if not value:
        return None
    # ansible group names may only contain letters, digits and underscores
    return prefix + "_" + re.sub(r"[^A-Za-z0-9_]", "_", value)


def _add_to_group(inventory, group, host):
    if not group:
        return

    inventory.setdefault(group, dict(hosts=[]))["hosts"].append(host)


def empty_inventory():
    return {"_meta": dict(hostvars=dict())}


def host_vars(host):
    # currently not required because host list returns _meta information
    return dict()


def return_json(result):
    print(json.dumps(result, sort_keys=True, indent=4))


if __name__ == '__main__':
    run()
