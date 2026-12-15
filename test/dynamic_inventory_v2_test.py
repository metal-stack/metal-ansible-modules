import unittest

import mock
from connectrpc.code import Code
from connectrpc.errors import ConnectError
from google.protobuf.timestamp_pb2 import Timestamp
from metalstack.admin.v2 import machine_pb2 as admin_machine_pb2
from metalstack.admin.v2 import project_pb2 as admin_project_pb2
from metalstack.api.v2 import (common_pb2, image_pb2, machine_pb2, network_pb2, partition_pb2, project_pb2,
                               size_pb2)
from metalstack.client import client as apiclient
from metalstack.client.test_interceptor import RpcCall, TestClientInterceptor

from inventory import metal_v2
from test import RequestTypeCheckInterceptor, V2_TEST_API_TOKEN, V2_TEST_API_URL

PROJECT_ID = "12e1b1db-44d7-4f57-9c9d-5799b582ab8f"
OTHER_PROJECT_ID = "5c0f3a2b-0d36-4f0a-9d71-3a3b5c2a1e10"

TIMESTAMP = Timestamp(seconds=1765800000)
TIMESTAMP_STRING = "2025-12-15T12:00:00Z"

MANAGED_LABELS = {"ci.metal-stack.io/manager": "ansible"}

PROJECT = project_pb2.Project(uuid=PROJECT_ID, name="project-a", tenant="tt")
OTHER_PROJECT = project_pb2.Project(uuid=OTHER_PROJECT_ID, name="project-b", tenant="other")


def _machine(uuid, hostname, allocation_type=machine_pb2.MACHINE_ALLOCATION_TYPE_MACHINE, labels=None,
             project=PROJECT_ID):
    return machine_pb2.Machine(
        uuid=uuid,
        rack="rack-1",
        room="room.1",
        size=size_pb2.Size(id="c1-xlarge-x86"),
        partition=partition_pb2.Partition(id="partition-a"),
        recent_provisioning_events=machine_pb2.MachineRecentProvisioningEvents(
            events=[
                machine_pb2.MachineProvisioningEvent(
                    time=TIMESTAMP,
                    event=machine_pb2.MACHINE_PROVISIONING_EVENT_TYPE_PHONED_HOME,
                    message="phoned home",
                ),
            ],
        ),
        allocation=machine_pb2.MachineAllocation(
            uuid="d87250e5-ff2f-49fd-a8fe-9eee23085511",
            meta=common_pb2.Meta(
                labels=common_pb2.Labels(labels=MANAGED_LABELS if labels is None else labels),
                created_at=TIMESTAMP,
            ),
            name=hostname + "-name",
            hostname=hostname,
            description="my machine",
            created_by="metal-stack",
            project=project,
            allocation_type=allocation_type,
            image=image_pb2.Image(id="ubuntu-24.04", expires_at=TIMESTAMP),
            networks=[
                machine_pb2.MachineNetwork(
                    network="bd94cb7f-1531-41ab-9171-fd479425804f",
                    ips=["10.0.0.1"],
                    network_type=network_pb2.NETWORK_TYPE_CHILD,
                ),
                machine_pb2.MachineNetwork(
                    network="internet",
                    ips=["1.2.3.4"],
                    network_type=network_pb2.NETWORK_TYPE_EXTERNAL,
                ),
            ],
        ),
    )


MACHINE = _machine("5345b85e-9841-4699-b20e-0efaa806b690", "m-hostname")
FIREWALL = _machine("8a1e5d0c-2f3b-4b7e-9c55-1f0e2d3c4b5a", "fw-hostname",
                    allocation_type=machine_pb2.MACHINE_ALLOCATION_TYPE_FIREWALL)
UNMANAGED = _machine("0b6c3a51-6a8e-4a37-8f5e-2d8f3c9e7a11", "unmanaged", labels={"a": "b"})

MANAGED_QUERY = machine_pb2.MachineQuery(
    allocation=machine_pb2.MachineAllocationQuery(labels=common_pb2.Labels(labels=MANAGED_LABELS)),
)

EXPECTED_MACHINE_HOSTVARS = {
    "ansible_host": "1.2.3.4",
    "ansible_user": "metal",
    "metal_allocated_at": TIMESTAMP_STRING,
    "metal_created_by": "metal-stack",
    "metal_description": "my machine",
    "metal_event_log": [
        {"event": "Phoned Home", "message": "phoned home", "time": TIMESTAMP_STRING},
    ],
    "metal_external_ip": "1.2.3.4",
    "metal_hostname": "m-hostname",
    "metal_id": "5345b85e-9841-4699-b20e-0efaa806b690",
    "metal_image": "ubuntu-24.04",
    "metal_image_expiration": TIMESTAMP_STRING,
    "metal_internal_ip": "10.0.0.1",
    "metal_is_firewall": False,
    "metal_is_machine": True,
    "metal_labels": MANAGED_LABELS,
    "metal_name": "m-hostname-name",
    "metal_partition": "partition-a",
    "metal_project": PROJECT_ID,
    "metal_rack_id": "rack-1",
    "metal_room": "room.1",
    "metal_size": "c1-xlarge-x86",
    "metal_tenant": "tt",
}

EXPECTED_MACHINE_GROUPS = {
    "metal": {"hosts": ["m-hostname"]},
    "project_12e1b1db_44d7_4f57_9c9d_5799b582ab8f": {"hosts": ["m-hostname"]},
    "tenant_tt": {"hosts": ["m-hostname"]},
    "size_c1_xlarge_x86": {"hosts": ["m-hostname"]},
    "partition_partition_a": {"hosts": ["m-hostname"]},
    "image_ubuntu_24_04": {"hosts": ["m-hostname"]},
    "rack_rack_1": {"hosts": ["m-hostname"]},
}


class TestMetalV2DynamicInventory(unittest.TestCase):
    interceptor = None

    def setUp(self):
        self.maxDiff = None

        patcher = mock.patch.object(metal_v2, "create_client", side_effect=self._create_client)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _create_client(self, **kwargs):
        return apiclient.Client(interceptors=[RequestTypeCheckInterceptor(), self.interceptor], **kwargs)

    def tearDown(self):
        if self.interceptor is not None:
            self.interceptor.assert_all_calls_used()

    @staticmethod
    def _config(**kwargs):
        config = dict(url=V2_TEST_API_URL, token=V2_TEST_API_TOKEN)
        config.update(kwargs)
        return metal_v2.Configuration(config)

    def test_empty(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=project_pb2.ProjectServiceListRequest(),
                response=project_pb2.ProjectServiceListResponse(),
            ),
        ])

        inventory = metal_v2.host_list(self._config())

        self.assertDictEqual(inventory, {"_meta": {"hostvars": {}}})

    def test_api_scope(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=project_pb2.ProjectServiceListRequest(),
                response=project_pb2.ProjectServiceListResponse(projects=[PROJECT, OTHER_PROJECT]),
            ),
            RpcCall(
                request=machine_pb2.MachineServiceListRequest(project=PROJECT_ID, query=MANAGED_QUERY),
                response=machine_pb2.MachineServiceListResponse(machines=[MACHINE, FIREWALL, UNMANAGED]),
            ),
            RpcCall(
                request=machine_pb2.MachineServiceListRequest(project=OTHER_PROJECT_ID, query=MANAGED_QUERY),
                response=machine_pb2.MachineServiceListResponse(),
            ),
        ])

        inventory = metal_v2.host_list(self._config())

        expected_firewall_hostvars = dict(EXPECTED_MACHINE_HOSTVARS)
        expected_firewall_hostvars.update({
            "metal_hostname": "fw-hostname",
            "metal_id": "8a1e5d0c-2f3b-4b7e-9c55-1f0e2d3c4b5a",
            "metal_name": "fw-hostname-name",
            "metal_is_firewall": True,
            "metal_is_machine": False,
        })

        expected = {
            "_meta": {
                "hostvars": {
                    "m-hostname": EXPECTED_MACHINE_HOSTVARS,
                    "fw-hostname": expected_firewall_hostvars,
                },
            },
            "metal_firewalls": {"hosts": ["fw-hostname"]},
        }
        expected.update(EXPECTED_MACHINE_GROUPS)

        self.assertDictEqual(inventory, expected)

    def test_api_scope_restricted_to_projects_with_query(self):
        query = machine_pb2.MachineQuery(partition="partition-a")
        query.MergeFrom(MANAGED_QUERY)

        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=project_pb2.ProjectServiceListRequest(),
                response=project_pb2.ProjectServiceListResponse(projects=[PROJECT, OTHER_PROJECT]),
            ),
            RpcCall(
                request=machine_pb2.MachineServiceListRequest(project=PROJECT_ID, query=query),
                response=machine_pb2.MachineServiceListResponse(machines=[MACHINE]),
            ),
        ])

        inventory = metal_v2.host_list(self._config(
            projects=[PROJECT_ID],
            query={"partition": "partition-a"},
            static_machine_ip_mapping={"m-hostname": "5.6.7.8"},
        ))

        expected_hostvars = dict(EXPECTED_MACHINE_HOSTVARS, ansible_host="5.6.7.8")
        expected = {"_meta": {"hostvars": {"m-hostname": expected_hostvars}}}
        expected.update(EXPECTED_MACHINE_GROUPS)

        self.assertDictEqual(inventory, expected)

    def test_admin_scope(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=admin_project_pb2.ProjectServiceListRequest(),
                response=admin_project_pb2.ProjectServiceListResponse(projects=[PROJECT]),
            ),
            RpcCall(
                request=admin_machine_pb2.MachineServiceListRequest(query=MANAGED_QUERY),
                response=admin_machine_pb2.MachineServiceListResponse(machines=[MACHINE]),
            ),
        ])

        inventory = metal_v2.host_list(self._config(scope="admin"))

        expected = {"_meta": {"hostvars": {"m-hostname": EXPECTED_MACHINE_HOSTVARS}}}
        expected.update(EXPECTED_MACHINE_GROUPS)

        self.assertDictEqual(inventory, expected)

    def test_api_error(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=project_pb2.ProjectServiceListRequest(),
                error=ConnectError(Code.PERMISSION_DENIED, "denied"),
            ),
        ])

        with self.assertRaises(metal_v2.InventoryError) as e:
            metal_v2.host_list(self._config())

        self.assertEqual(
            "calling metalstack.api.v2.ProjectService/List at http://test failed: denied (code: permission_denied), "
            "the token is not allowed to call this endpoint",
            str(e.exception),
        )

    def test_api_error_not_found(self):
        self.interceptor = TestClientInterceptor([
            RpcCall(
                request=project_pb2.ProjectServiceListRequest(),
                response=project_pb2.ProjectServiceListResponse(projects=[PROJECT]),
            ),
            RpcCall(
                request=machine_pb2.MachineServiceListRequest(project=PROJECT_ID, query=MANAGED_QUERY),
                error=ConnectError(Code.UNIMPLEMENTED, "Not Found"),
            ),
        ])

        with self.assertRaises(metal_v2.InventoryError) as e:
            metal_v2.host_list(self._config())

        self.assertEqual(
            "calling metalstack.api.v2.MachineService/List at http://test failed: Not Found (code: unimplemented), "
            "the endpoint does not exist, check that the url points to the metal-apiserver (v2 api) without any path, "
            "e.g. https://api.example.com",
            str(e.exception),
        )

    def test_endpoint_names(self):
        self.assertEqual("metalstack.admin.v2.MachineService/List",
                         metal_v2._endpoint(admin_machine_pb2.MachineServiceListRequest()))
        self.assertEqual("metalstack.api.v2.ProjectService/List",
                         metal_v2._endpoint(project_pb2.ProjectServiceListRequest()))

    def test_invalid_scope(self):
        with self.assertRaisesRegex(metal_v2.InventoryError, "scope"):
            metal_v2.host_list(self._config(scope="infra"))

    def test_missing_token(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(metal_v2.InventoryError, "token"):
                metal_v2.host_list(metal_v2.Configuration(dict(url=V2_TEST_API_URL)))

    def test_empty_config_values_fall_back_to_environment(self):
        env = dict(METAL_APIV2_URL=V2_TEST_API_URL, METAL_APIV2_TOKEN=V2_TEST_API_TOKEN)
        with mock.patch.dict("os.environ", env, clear=True):
            c = metal_v2.Configuration(dict(url=None, token=None, scope=None, projects=None))

            self.assertEqual(c.url(), V2_TEST_API_URL)
            self.assertEqual(c.token(), V2_TEST_API_TOKEN)
            self.assertEqual(c.scope(), "api")
            self.assertEqual(c.projects(), [])

    def test_group_names_are_valid(self):
        self.assertEqual(metal_v2._group_name("project", PROJECT_ID),
                         "project_12e1b1db_44d7_4f57_9c9d_5799b582ab8f")
        self.assertEqual(metal_v2._group_name("image", "debian-12.0.20240101"), "image_debian_12_0_20240101")
        self.assertIsNone(metal_v2._group_name("rack", ""))


if __name__ == '__main__':
    unittest.main()
