import sys
import unittest

import mock
from ansible.errors import AnsibleError
from connectrpc.code import Code
from connectrpc.errors import ConnectError
from google.protobuf.json_format import MessageToDict
from metalstack.admin.v2 import tenant_pb2 as admin_tenant_pb2
from metalstack.api.v2 import common_pb2, machine_pb2, partition_pb2, tenant_pb2
from metalstack.client import client as apiclient
from metalstack.client.test_interceptor import RpcCall, TestClientInterceptor

from test import LOOKUP_PLUGINS_PATH, V2_TEST_API_TOKEN, V2_TEST_API_URL

sys.path.insert(0, LOOKUP_PLUGINS_PATH)

import metal_v2  # noqa: E402

MACHINE = machine_pb2.Machine(
    uuid="3e977e81-6ab5-4f28-b608-e7e94d62efb7",
    partition=partition_pb2.Partition(id="partition-a"),
    meta=common_pb2.Meta(labels=common_pb2.Labels(labels={"a": "b"})),
)

AUTH = dict(api_url=V2_TEST_API_URL, api_token=V2_TEST_API_TOKEN)


class TestMetalV2Lookup(unittest.TestCase):
    interceptor = None

    def setUp(self):
        self.lookup = metal_v2.LookupModule()

        patcher = mock.patch.object(metal_v2.LookupModule, "_create_client", side_effect=self._create_client)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _create_client(self, **kwargs):
        return apiclient.Client(interceptors=[self.interceptor], **kwargs)

    def tearDown(self):
        if self.interceptor is not None:
            self.interceptor.assert_all_calls_used()

    def test_get(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=machine_pb2.MachineServiceGetRequest(uuid=MACHINE.uuid, project="p"),
                response=machine_pb2.MachineServiceGetResponse(machine=MACHINE),
            ),
        ])

        result = self.lookup.run(["get", "machine"], uuid=MACHINE.uuid, project="p", **AUTH)

        self.assertEqual(result, [MessageToDict(MACHINE)])

    def test_get_is_default_method(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=machine_pb2.MachineServiceGetRequest(uuid=MACHINE.uuid),
                response=machine_pb2.MachineServiceGetResponse(machine=MACHINE),
            ),
        ])

        result = self.lookup.run(["machine"], uuid=MACHINE.uuid, **AUTH)

        self.assertEqual(result, [MessageToDict(MACHINE)])

    def test_list_with_nested_query_and_kwargs(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=machine_pb2.MachineServiceListRequest(
                    project="p",
                    query=machine_pb2.MachineQuery(
                        partition="partition-a",
                        labels=common_pb2.Labels(labels={"a": "b"}),
                    ),
                ),
                response=machine_pb2.MachineServiceListResponse(machines=[MACHINE, MACHINE]),
            ),
        ])

        result = self.lookup.run(
            [], method="list", entity="machine", project="p",
            query={"partition": "partition-a", "labels": {"labels": {"a": "b"}}},
            **AUTH,
        )

        self.assertEqual(result, [[MessageToDict(MACHINE), MessageToDict(MACHINE)]])

    def test_list_empty(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=partition_pb2.PartitionServiceListRequest(),
                response=partition_pb2.PartitionServiceListResponse(),
            ),
        ])

        result = self.lookup.run(["list", "partition"], **AUTH)

        self.assertEqual(result, [[]])

    def test_list_admin(self):
        t1 = tenant_pb2.Tenant(login="t1")
        t2 = tenant_pb2.Tenant(login="t2")

        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=admin_tenant_pb2.TenantServiceListRequest(),
                response=admin_tenant_pb2.TenantServiceListResponse(tenants=[t1, t2]),
            ),
        ])

        result = self.lookup.run(["list", "tenant"], scope="admin", **AUTH)

        self.assertEqual(result, [[MessageToDict(t1), MessageToDict(t2)]])

    def test_api_error(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=machine_pb2.MachineServiceGetRequest(uuid="unknown"),
                error=ConnectError(Code.NOT_FOUND, "machine not found"),
            ),
        ])

        with self.assertRaisesRegex(AnsibleError, "machine not found"):
            self.lookup.run(["machine"], uuid="unknown", **AUTH)

    def test_unknown_entity(self):
        with self.assertRaisesRegex(AnsibleError, "unknown entity"):
            self.lookup.run(["list", "foo"], **AUTH)

    def test_unsupported_method(self):
        with self.assertRaisesRegex(AnsibleError, "does not support method 'get'"):
            self.lookup.run(["get", "ip"], scope="admin", **AUTH)

    def test_invalid_request_field(self):
        with self.assertRaisesRegex(AnsibleError, "invalid request arguments"):
            self.lookup.run(["machine"], foo="bar", **AUTH)

    def test_invalid_method(self):
        with self.assertRaisesRegex(AnsibleError, "method must be one of"):
            self.lookup.run(["search", "machine"], **AUTH)

    def test_auth_from_environment(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=machine_pb2.MachineServiceGetRequest(uuid=MACHINE.uuid),
                response=machine_pb2.MachineServiceGetResponse(machine=MACHINE),
            ),
        ])

        env = dict(METAL_APIV2_URL=V2_TEST_API_URL, METAL_APIV2_TOKEN=V2_TEST_API_TOKEN)
        with mock.patch.dict("os.environ", env):
            result = self.lookup.run(["machine"], uuid=MACHINE.uuid)

        self.assertEqual(result, [MessageToDict(MACHINE)])

    def test_missing_auth(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(AnsibleError, "METAL_APIV2_URL"):
                self.lookup.run(["machine"], uuid=MACHINE.uuid)
