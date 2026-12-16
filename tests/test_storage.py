from ctypes import wintypes
from pathlib import PurePosixPath
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from pc_diagnostic.collectors import storage
from pc_diagnostic.models import DiagnosticIssue, IssueKind, StorageVolume


def windows(monkeypatch, types):
    kernel = Mock()
    kernel.GetLogicalDrives.return_value = (1 << len(types)) - 1
    kernel.GetDriveTypeW.side_effect = types
    monkeypatch.setattr(storage, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(
        storage.ctypes, "WinDLL", lambda *a, **kw: kernel, raising=False
    )
    return kernel


def test_only_fixed_windows_drives_reach_filesystem_and_usage(monkeypatch):
    kernel = windows(monkeypatch, [2, 4, 3, 5, 6, 0, 1, 99])

    def filesystem(root, label, size, serial, length, flags, buffer, capacity):
        assert root == "C:\\"
        assert label is serial is None
        buffer.value = "NTFS"
        return True

    kernel.GetVolumeInformationW.side_effect = filesystem
    usage = Mock(return_value=SimpleNamespace(total=100, used=0, free=100, percent=0.0))
    monkeypatch.setattr(storage.psutil, "disk_usage", usage)
    issues = []
    assert storage.collect_storage(issues) == (
        StorageVolume("volume_1", "NTFS", 100, 0, 100, 0.0),
    )
    assert issues == [DiagnosticIssue("storage.type", IssueKind.UNAVAILABLE)] * 3
    usage.assert_called_once_with("C:\\")
    assert kernel.GetLogicalDrives.argtypes == []
    assert kernel.GetLogicalDrives.restype is wintypes.DWORD
    assert kernel.GetDriveTypeW.argtypes == [wintypes.LPCWSTR]
    assert kernel.GetDriveTypeW.restype is wintypes.UINT
    assert kernel.GetVolumeInformationW.argtypes == [
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.LPDWORD,
        wintypes.LPDWORD,
        wintypes.LPDWORD,
        wintypes.LPWSTR,
        wintypes.DWORD,
    ]
    assert kernel.GetVolumeInformationW.restype is wintypes.BOOL


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (PermissionError, IssueKind.ACCESS_DENIED),
        (FileNotFoundError, IssueKind.UNAVAILABLE),
    ],
)
def test_inaccessible_volume_does_not_discard_neighbors(monkeypatch, error, kind):
    windows(monkeypatch, [3, 3, 3])
    monkeypatch.setattr(storage, "_windows_filesystem", lambda *args: "NTFS")
    sample = SimpleNamespace(total=100, used=50, free=50, percent=50.0)
    usage = Mock(side_effect=[sample, error("private-account"), sample])
    monkeypatch.setattr(storage.psutil, "disk_usage", usage)
    issues = []
    first, denied, last = storage.collect_storage(issues)
    assert first.used_bytes == last.used_bytes == 50
    assert denied == StorageVolume("volume_2", "NTFS")
    assert issues == [DiagnosticIssue("storage.volume_2.usage", kind)]
    assert "private-account" not in repr((denied, issues))


def native_error(monkeypatch, code):
    # Exercise ctypes' real conversion on Windows and emulate it on other hosts.
    if not hasattr(storage.ctypes, "WinError"):
        errors = {
            2: FileNotFoundError,
            5: PermissionError,
            21: PermissionError,
            31: PermissionError,
            1117: OSError,
        }
        monkeypatch.setattr(
            storage.ctypes, "WinError", lambda n: errors[n]("private"), raising=False
        )
    monkeypatch.setattr(storage.ctypes, "get_last_error", lambda: code, raising=False)


def test_zero_drive_mask_raises_last_error_without_probing(monkeypatch):
    kernel = windows(monkeypatch, [])
    native_error(monkeypatch, 5)
    usage = Mock()
    monkeypatch.setattr(storage.psutil, "disk_usage", usage)
    with pytest.raises(PermissionError):
        storage.collect_storage([])
    kernel.GetDriveTypeW.assert_not_called()
    kernel.GetVolumeInformationW.assert_not_called()
    usage.assert_not_called()


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        (2, IssueKind.UNAVAILABLE),
        (5, IssueKind.ACCESS_DENIED),
        (21, IssueKind.OPERATIONAL_ERROR),
        (31, IssueKind.OPERATIONAL_ERROR),
        (1117, IssueKind.OPERATIONAL_ERROR),
    ],
)
def test_zero_volume_information_result_converts_last_error(monkeypatch, code, kind):
    kernel = windows(monkeypatch, [3])
    native_error(monkeypatch, code)
    kernel.GetVolumeInformationW.return_value = 0
    usage = Mock()
    monkeypatch.setattr(storage.psutil, "disk_usage", usage)
    issues = []
    assert storage.collect_storage(issues) == ()
    assert issues[0] == DiagnosticIssue("storage.filesystem", kind)
    usage.assert_not_called()


def test_unverified_windows_filesystem_is_skipped(monkeypatch):
    kernel = windows(monkeypatch, [3, 3])
    kernel.GetVolumeInformationW.side_effect = [PermissionError("private"), True]
    usage = Mock()
    monkeypatch.setattr(storage.psutil, "disk_usage", usage)
    issues = []
    assert storage.collect_storage(issues) == ()
    usage.assert_not_called()
    assert [issue.kind for issue in issues[:2]] == [
        IssueKind.ACCESS_DENIED,
        IssueKind.UNAVAILABLE,
    ]


ROOT = "10 1 0:1 / / rw - tmpfs tmpfs rw\n"
LOCAL = "11 10 8:1 / /sample rw shared:2 - ext4 /dev/sda1 rw\n"
SECOND = "12 10 8:1 / /backup rw - ext4 /dev/sda1 rw\n"
REMOTE = "13 11 0:9 / /sample rw - nfs server:/private rw\n"
SAMPLE = SimpleNamespace(total=100, used=40, free=50, percent=44.4)


@pytest.fixture
def linux(monkeypatch):
    """Simulate only the collector's OS, procfs, sysfs and capacity calls."""
    env = SimpleNamespace(
        table=ROOT + LOCAL,
        fdinfo="mnt_id:\t11\n",
        removable="0\n",
        topology="/sys/devices/pci0000:00/ata1/block/sda",
        device="8:1",
        usage=Mock(return_value=SAMPLE),
        open=Mock(return_value=41),
        close=Mock(),
        fstat=Mock(return_value=SimpleNamespace(st_dev=(8, 1))),
        major=lambda dev: dev[0],
        minor=lambda dev: dev[1],
        O_PATH=1,
        O_DIRECTORY=2,
        O_NOFOLLOW=4,
        O_CLOEXEC=8,
    )

    class SyntheticPath(PurePosixPath):
        def resolve(self, strict):
            assert strict
            if isinstance(env.topology, Exception):
                raise env.topology
            return PurePosixPath(env.topology)

        def read_text(self, **kwargs):
            if str(self) == "/proc/self/mountinfo":
                return env.table() if callable(env.table) else env.table
            if str(self) == "/proc/self/fdinfo/41":
                return env.fdinfo
            if self.name == "removable":
                return env.removable
            if self.name == "dev":
                if self.parent.name == "sdb1":
                    return "8:17"
                return env.device
            raise AssertionError("Unexpected metadata query")

    monkeypatch.setattr(storage, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(storage, "Path", SyntheticPath)
    monkeypatch.setattr(storage, "os", env, raising=False)
    monkeypatch.setattr(storage.psutil, "disk_usage", env.usage)
    monkeypatch.setattr(
        storage.psutil,
        "disk_partitions",
        Mock(side_effect=AssertionError("Unexpected enumeration")),
    )
    return env


def test_overmount_hidden_by_filtered_partition_list(linux):
    linux.table += REMOTE
    issues = []
    assert storage.collect_storage(issues) == ()
    assert issues and "private" not in repr(issues)
    linux.open.assert_not_called()
    linux.usage.assert_not_called()


def test_overmount_appears_before_open(linux):
    linux.table = Mock(side_effect=[ROOT + LOCAL, ROOT + LOCAL + REMOTE])
    issues = []
    storage.collect_storage(issues)
    assert issues[0].kind == IssueKind.UNAVAILABLE
    linux.open.assert_not_called()
    linux.usage.assert_not_called()


def test_rejected_network_parent_with_local_child(linux):
    linux.table = ROOT + "11 10 0:9 / /sample rw - nfs server:/private rw\n"
    linux.table += "14 11 8:1 / /sample/sub rw - ext4 /dev/sda1 rw\n"
    assert storage.collect_storage([]) == ()
    linux.open.assert_not_called()
    linux.usage.assert_not_called()


def test_unsafe_sysfs_mount_skips_classification(linux):
    linux.table += "14 10 0:9 / /sys/class/block rw - nfs server:/private rw\n"
    linux.topology = AssertionError("must not traverse sysfs")
    assert storage.collect_storage([]) == ()
    linux.open.assert_not_called()
    linux.usage.assert_not_called()


@pytest.mark.parametrize("invalid", ["", "incomplete\n", LOCAL + LOCAL])
def test_missing_or_malformed_table_fails_closed(linux, invalid):
    linux.table = invalid
    with pytest.raises(OSError):
        storage.collect_storage([])
    linux.open.assert_not_called()
    linux.usage.assert_not_called()


@pytest.mark.parametrize(
    "cover",
    [
        "13 11 8:2 / /sample rw - ext4 /dev/sdb2 rw\n",
        "13 10 0:9 / /sample rw - cifs //host/share rw\n",
        "13 10 0:9 / /sample rw - autofs auto rw\n",
    ],
)
def test_ambiguous_or_remote_ancestor_prevents_open(linux, cover):
    linux.table += cover + "14 11 8:1 / /sample/sub rw - ext4 /dev/sda1 rw\n"
    assert storage.collect_storage([]) == ()
    linux.open.assert_not_called()
    linux.usage.assert_not_called()


def test_alternative_after_access_denied_is_not_duplicated(linux):
    linux.table += SECOND + SECOND.replace("12 ", "14 ").replace("/backup", "/third")
    linux.usage.side_effect = [PermissionError("private"), SAMPLE]
    linux.fdinfo = "mnt_id:\t11\n"

    def open_mount(point, flags):
        linux.fdinfo = "mnt_id:\t11\n" if str(point) == "/sample" else "mnt_id:\t12\n"
        return 41

    linux.open.side_effect = open_mount
    issues = []
    assert storage.collect_storage(issues) == (
        StorageVolume("volume_1", "ext4", 100, 40, 50, 44.4),
    )
    assert issues == [
        DiagnosticIssue("storage.volume_1.usage", IssueKind.ACCESS_DENIED)
    ]
    assert linux.usage.call_args_list == [call(41), call(41)]
    assert linux.close.call_args_list == [call(41), call(41)]


def test_never_retry_an_overmounted_alternative(linux):
    linux.table += SECOND + "13 12 0:9 / /backup rw - nfs server:/private rw\n"
    linux.open.side_effect = PermissionError("private")
    issues = []
    assert storage.collect_storage(issues) == (StorageVolume("volume_1", "ext4"),)
    assert {i.kind for i in issues} == {IssueKind.UNAVAILABLE, IssueKind.ACCESS_DENIED}
    assert "private" not in repr(issues)
    linux.open.assert_called_once()
    linux.close.assert_not_called()
    linux.usage.assert_not_called()


def test_distinct_linux_devices_and_first_mount_success(linux):
    linux.table += SECOND + "13 10 8:17 / /other rw - xfs /dev/sdb1 rw\n"

    def open_mount(point, flags):
        if str(point) == "/other":
            linux.fdinfo = "mnt_id:\t13\n"
            linux.fstat.return_value = SimpleNamespace(st_dev=(8, 17))
        return 41

    linux.open.side_effect = open_mount
    issues = []
    assert storage.collect_storage(issues) == (
        StorageVolume("volume_1", "ext4", 100, 40, 50, 44.4),
        StorageVolume("volume_2", "xfs", 100, 40, 50, 44.4),
    )
    assert not issues
    assert [str(c.args[0]) for c in linux.open.call_args_list] == ["/sample", "/other"]
    assert linux.close.call_count == 2


def test_linux_root_volume(linux):
    linux.table = "11 1 8:1 / / rw - ext4 /dev/sda1 rw\n"
    assert storage.collect_storage([]) == (
        StorageVolume("volume_1", "ext4", 100, 40, 50, 44.4),
    )
    linux.open.assert_called_once_with(PurePosixPath("/"), 15)
    linux.usage.assert_called_once_with(41)


@pytest.mark.parametrize(
    "change", ["stacked", "replaced", "gone", "wrong_id", "no_id", "wrong_device"]
)
def test_mount_change_after_open_skips_capacity_and_closes_fd(linux, change):
    def change_mount(point, flags):
        if change == "stacked":
            linux.table += REMOTE
        elif change == "replaced":
            linux.table = ROOT + LOCAL.replace("11 ", "15 ")
        elif change == "gone":
            linux.table = ROOT
        elif change == "wrong_id":
            linux.fdinfo = "mnt_id:\t21\n"
        elif change == "no_id":
            linux.fdinfo = ""
        else:
            linux.fstat.return_value = SimpleNamespace(st_dev=(8, 9))
        return 41

    linux.open.side_effect = change_mount
    issues = []
    storage.collect_storage(issues)
    assert issues and issues[0].kind == IssueKind.UNAVAILABLE
    linux.close.assert_called_once_with(41)
    linux.usage.assert_not_called()
    if change != "wrong_device":
        linux.fstat.assert_not_called()


@pytest.mark.parametrize(
    "device,filesystem",
    [
        ("private:/data", "nfs"),
        ("//host/share", "cifs"),
        ("tmpfs", "tmpfs"),
        ("/dev/loop2", "ext4"),
        ("/dev/mapper/private", "ext4"),
    ],
)
def test_unsuitable_devices_never_reach_open(linux, device, filesystem):
    linux.table = ROOT + LOCAL.replace("/dev/sda1", device).replace("ext4", filesystem)
    assert storage.collect_storage([]) == ()
    linux.open.assert_not_called()
    linux.usage.assert_not_called()


@pytest.mark.parametrize(
    "topology",
    [
        "/sys/devices/virtual/block/sda",
        "/sys/devices/pci0000:00/usb1/block/sda",
        "/sys/devices/pci0000:00/session1/block/sda",
        FileNotFoundError("private"),
        PermissionError("private"),
        OSError("private"),
    ],
)
def test_unknown_or_ineligible_topology_skips_usage(linux, topology):
    linux.topology = topology
    issues = []
    assert storage.collect_storage(issues) == ()
    assert issues and "private" not in repr(issues)
    linux.open.assert_not_called()
    linux.usage.assert_not_called()


@pytest.mark.parametrize("flag", ["1", "invalid", "", "2"])
def test_removable_or_invalid_flag_skips_usage(linux, flag):
    linux.removable = flag
    issues = []
    assert storage.collect_storage(issues) == ()
    assert issues
    linux.open.assert_not_called()
    linux.usage.assert_not_called()


def test_wrong_sysfs_device_skips_open(linux):
    linux.device = "8:2"
    assert storage.collect_storage([]) == ()
    linux.open.assert_not_called()
    linux.usage.assert_not_called()


def test_safe_linux_usage_uses_fd_and_does_not_expose_paths(linux):
    linux.table = ROOT + LOCAL.replace("/sample", r"/private\040folder").replace(
        "/dev/sda1", "/dev/nvme0n1p3"
    ).replace("ext4", "xfs")
    linux.topology = "/sys/devices/pci0000:00/nvme/nvme0/nvme0n1"
    issues = []
    volumes = storage.collect_storage(issues)
    assert volumes == (StorageVolume("volume_1", "xfs", 100, 40, 50, 44.4),)
    assert not issues and "private" not in repr(volumes)
    assert str(linux.open.call_args.args[0]) == "/private folder"
    linux.usage.assert_called_once_with(41)
    linux.close.assert_called_once_with(41)


def test_unknown_platform_does_not_probe_mounts(monkeypatch):
    monkeypatch.setattr(storage, "sys", SimpleNamespace(platform="other"))
    partitions = Mock()
    usage = Mock()
    monkeypatch.setattr(storage.psutil, "disk_partitions", partitions)
    monkeypatch.setattr(storage.psutil, "disk_usage", usage)
    with pytest.raises(NotImplementedError):
        storage.collect_storage([])
    partitions.assert_not_called()
    usage.assert_not_called()
