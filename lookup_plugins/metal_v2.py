#!/usr/bin/python
# -*- coding: utf-8 -*-

import importlib
import os

try:
    from connectrpc.errors import ConnectError
    from google.protobuf.json_format import MessageToDict, ParseDict, ParseError
    from google.protobuf.message_factory import GetMessageClass
    from metalstack.client import client as apiclient

    METAL_STACK_API_AVAILABLE = True
except ImportError:
    METAL_STACK_API_AVAILABLE = False

from ansible.errors import AnsibleError
from ansible.plugins.lookup import LookupBase

ANSIBLE_METADATA = {
    'metadata_version': '1.0',
    'status': ['stableinterface'],
    'supported_by': 'community'
}

DOCUMENTATION = """
    lookup: metal_v2
    author: metal-stack
    version_added: '2.22'
    short_description: Query the metal-apiserver (v2 API)
    description:
      - Looks up entities in the metal-apiserver using the Get and List methods of the v2 API services.
      - Any service of the v2 API that offers a Get or List method can be queried, e.g. machine, network, ip,
        partition, size, image, project, tenant, token, ...
      - All keyword arguments that are not plugin options are used as fields of the request message,
        so the request can be shaped exactly like described in the API definition
        (https://github.com/metal-stack/api). Nested messages are passed as dicts, enums by name.
      - Authentication can be provided via the I(api_url) and I(api_token) options, the C(metal_apiv2_url)
        and C(metal_apiv2_token) variables or the C(METAL_APIV2_URL) and C(METAL_APIV2_TOKEN) environment variables.
      - Lookups run on the controller, so environment variables set with the C(environment) keyword of a play
        or task are not visible to this plugin. Use the variables instead.
    options:
      _terms:
        description:
          - The first term is the method (C(get) or C(list)), the second one the entity.
          - If only one term is given, it is the entity and the method defaults to C(get).
          - Can be omitted when I(method) and I(entity) are passed as keyword arguments.
        required: False
      method:
        description:
          - C(get) returns a single entity.
          - C(list) returns a list of entities.
        default: get
        choices: [get, list]
      entity:
        description:
          - The entity to look up, which is the name of the service in snake case (e.g. C(machine), C(size_reservation)).
        required: True
      scope:
        description:
          - The API scope to use. C(admin) requires a token with admin permissions.
        default: api
        choices: [api, admin]
      api_url:
        description: The url of the metal-apiserver.
      api_token:
        description: The token used to authenticate against the metal-apiserver.
      api_timeout:
        description: The request timeout in seconds.
    requirements:
      - L(metal-stack-api,https://github.com/metal-stack/api)
"""

EXAMPLES = """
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
"""

RETURN = """
  _raw:
    description:
      - For C(get) the entity as a dict, for C(list) a list of entities.
      - Field names are camel-cased as in the JSON representation of the API (same as in the v2 modules).
    type: raw
"""


class LookupModule(LookupBase):
    _methods = ["get", "list"]
    _scopes = ["api", "admin"]

    def run(self, terms, variables=None, **kwargs):
        if not METAL_STACK_API_AVAILABLE:
            raise AnsibleError(
                "metal-stack-api must be installed in order to use the metal_v2 lookup plugin")

        variables = variables or dict()

        url = kwargs.pop("api_url", None) or variables.get(
            "metal_apiv2_url") or os.environ.get("METAL_APIV2_URL")
        if not url:
            raise AnsibleError(
                "api_url, metal_apiv2_url or METAL_APIV2_URL must be provided")

        token = kwargs.pop("api_token", None) or variables.get(
            "metal_apiv2_token") or os.environ.get("METAL_APIV2_TOKEN")
        if not token:
            raise AnsibleError(
                "api_token, metal_apiv2_token or METAL_APIV2_TOKEN must be provided")

        timeout = kwargs.pop("api_timeout", None)

        if len(terms) > 2:
            raise AnsibleError(
                "at most two terms (method and entity) are allowed")

        method = kwargs.pop("method", terms[0] if len(terms) == 2 else "get")
        if method not in self._methods:
            raise AnsibleError("method must be one of %s" % self._methods)

        entity = kwargs.pop("entity", terms[-1] if terms else None)
        if not entity:
            raise AnsibleError("entity must be provided")

        scope = kwargs.pop("scope", "api")
        if scope not in self._scopes:
            raise AnsibleError("scope must be one of %s" % self._scopes)

        request_class = self._resolve_request_class(scope, entity, method)

        try:
            request = ParseDict(kwargs, request_class())
        except ParseError as e:
            raise AnsibleError("invalid request arguments for %s: %s" % (
                request_class.DESCRIPTOR.full_name, e))

        client_args = dict(baseurl=url)
        if timeout:
            client_args["timeout"] = timeout
        client = self._create_client(**client_args)
        service = getattr(getattr(client, scope + "v2")(), entity)()
        headers = dict(Authorization="Bearer " + token)

        call = getattr(service, method)

        if method == "get":
            response = self._call(call, request, headers)
            return [self._unwrap(response, repeated=False)]

        response = self._call(call, request, headers)
        return [self._unwrap(response, repeated=True)]

    @staticmethod
    def _create_client(**kwargs):
        return apiclient.Client(**kwargs)

    @staticmethod
    def _resolve_request_class(scope, entity, method):
        module_name = "metalstack.%s.v2.%s_pb2" % (scope, entity)
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            raise AnsibleError(
                "unknown entity '%s' in scope '%s'" % (entity, scope))

        services = list(module.DESCRIPTOR.services_by_name.values())
        if len(services) != 1:
            raise AnsibleError(
                "unable to determine service for entity '%s' in scope '%s'" % (entity, scope))

        rpc = services[0].methods_by_name.get(method.capitalize())
        if rpc is None:
            raise AnsibleError("%s does not support method '%s'" %
                               (services[0].full_name, method))

        return GetMessageClass(rpc.input_type)

    @staticmethod
    def _call(call, request, headers):
        try:
            return call(request=request, headers=headers)
        except ConnectError as e:
            raise AnsibleError("request to metal-apiserver failed: %s" % e)

    @staticmethod
    def _unwrap(response, repeated):
        fields = [f for f in response.DESCRIPTOR.fields if f.is_repeated ==
                  repeated and f.message_type is not None]
        if len(fields) != 1:
            # cannot determine the payload field, return the response as is
            return MessageToDict(response) if not repeated else [MessageToDict(response)]

        value = getattr(response, fields[0].name)
        if repeated:
            return [MessageToDict(v) for v in value]
        if not response.HasField(fields[0].name):
            return None
        return MessageToDict(value)
