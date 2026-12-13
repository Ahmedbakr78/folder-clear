#!/usr/bin/env python3
"""Tests for the Docker parsing engine (no docker daemon needed)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import folder_clear_docker as docker


class SizeTests(unittest.TestCase):
    def test_parse_sizes(self):
        self.assertEqual(docker.parse_docker_size("0B"), 0)
        self.assertEqual(docker.parse_docker_size("512B"), 512)
        self.assertEqual(docker.parse_docker_size("1kB"), 1000)
        self.assertEqual(docker.parse_docker_size("77.8MB"), 77_800_000)
        self.assertEqual(docker.parse_docker_size("1.2GB"), 1_200_000_000)
        self.assertEqual(docker.parse_docker_size("2KiB"), 2048)
        self.assertEqual(docker.parse_docker_size("1.5GiB"), int(1.5 * 1024**3))
        self.assertEqual(docker.parse_docker_size("N/A"), 0)
        self.assertEqual(docker.parse_docker_size(""), 0)

    def test_virtual_size_string(self):
        self.assertEqual(docker.parse_docker_size("2B (virtual 187MB)"), 2)


class ImageTests(unittest.TestCase):
    SAMPLE = "\n".join(
        [
            '{"Containers":"N/A","CreatedAt":"2026-01-02 10:00:00 +0000 UTC","CreatedSince":"2 days ago","Digest":"<none>","ID":"sha256:aaaa","Repository":"ubuntu","SharedSize":"N/A","Size":"77.8MB","Tag":"latest","UniqueSize":"N/A","VirtualSize":"77.8MB"}',
            '{"Containers":"N/A","CreatedAt":"2026-01-01 10:00:00 +0000 UTC","CreatedSince":"3 days ago","Digest":"<none>","ID":"sha256:bbbb","Repository":"<none>","SharedSize":"N/A","Size":"12MB","Tag":"<none>","UniqueSize":"N/A","VirtualSize":"12MB"}',
            '{"ID":"sha256:cccc","Repository":"myapp","Tag":"dev","Size":"1.2GB","CreatedSince":"1 week ago"}',
        ]
    )

    def test_parse_and_sort(self):
        images = docker.parse_images(self.SAMPLE)
        self.assertEqual(len(images), 3)
        # dangling images are sorted last, the rest alphabetically
        self.assertEqual(images[0].repository, "myapp")
        self.assertEqual(images[1].repository, "ubuntu")
        self.assertTrue(images[2].dangling)
        self.assertEqual(images[2].size, 12_000_000)
        self.assertEqual(images[0].name, "myapp:dev")

    def test_bad_lines_ignored(self):
        self.assertEqual(docker.parse_images("not json\n\n{bad}"), [])


class ContainerTests(unittest.TestCase):
    SAMPLE = "\n".join(
        [
            '{"ID":"111","Image":"nginx:latest","Names":"web","State":"running","Status":"Up 2 hours"}',
            '{"ID":"222","Image":"postgres:16","Names":"db","State":"exited","Status":"Exited (0) 3 days ago"}',
            '{"ID":"333","Image":"redis","Names":"cache","State":"running","Status":"Up 5 minutes"}',
        ]
    )

    def test_parse_and_sort(self):
        containers = docker.parse_containers(self.SAMPLE)
        self.assertEqual(len(containers), 3)
        self.assertTrue(containers[0].running)
        self.assertTrue(containers[1].running)
        self.assertFalse(containers[2].running)
        self.assertEqual(containers[2].name, "db")

    def test_name_fallback(self):
        parsed = docker.parse_containers('{"ID":"1","Name":"old-style","State":"exited"}')
        self.assertEqual(parsed[0].name, "old-style")


class VolumeTests(unittest.TestCase):
    def test_parse_and_enrich(self):
        volumes = docker.parse_volumes(
            '{"Driver":"local","Labels":"","Name":"pgdata","Scope":"local"}\n'
            '{"Driver":"local","Labels":"","Name":"cache","Scope":"local"}'
        )
        self.assertEqual([v.name for v in volumes], ["cache", "pgdata"])
        details = docker.parse_volume_inspect(
            "pgdata\tlocal\t/var/lib/docker/volumes/pgdata/_data\n"
            "cache\tlocal\t/var/lib/docker/volumes/cache/_data"
        )
        self.assertEqual(details["pgdata"][1], "/var/lib/docker/volumes/pgdata/_data")


class SummaryTests(unittest.TestCase):
    def test_parse(self):
        rows = docker.parse_summary(
            '{"Type":"Images","TotalCount":"12","Active":"4","Size":"3.2GB","Reclaimable":"2.1GB (65%)"}\n'
            '{"Type":"Build Cache","TotalCount":"80","Active":"0","Size":"1.1GB","Reclaimable":"1.1GB"}'
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].kind, "Images")
        self.assertEqual(rows[1].reclaimable, "1.1GB")


class PermissionTests(unittest.TestCase):
    def test_permission_problem(self):
        self.assertTrue(
            docker.permission_problem(
                "permission denied while trying to connect to the Docker daemon socket"
            )
        )
        self.assertTrue(docker.permission_problem("Cannot connect to the Docker daemon"))
        self.assertFalse(docker.permission_problem("No such image: nope"))


class RunnerTests(unittest.TestCase):
    def test_base_command(self):
        self.assertEqual(docker.DockerRunner().base_command(), ["docker"])
        self.assertEqual(
            docker.DockerRunner(use_pkexec=True).base_command(), ["pkexec", "docker"]
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
