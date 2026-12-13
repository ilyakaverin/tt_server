"""Observe a separately initiated nftables restart on a disposable test VM."""
import json
import subprocess
import time

ENDPOINT = "trusttunnel.service"
FIREWALL = "nftables.service"
TRANSITIONS = ("ActiveExit", "InactiveEnter", "InactiveExit", "ActiveEnter")
PROPERTIES = ("ActiveState", "InvocationID", "After", "PartOf", "ExecStartPre",
              *(name + "TimestampMonotonic" for name in TRANSITIONS))


def unit(name):
    output = subprocess.check_output(
        ["systemctl", "show", "--all", "--property=" + ",".join(PROPERTIES), name],
        text=True,
    )
    fields = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
    if fields["ActiveState"] != "active" or not fields["InvocationID"].strip("0"):
        raise ValueError(f"{name} must be active with a valid invocation")
    if name == ENDPOINT:
        for key in ("After", "PartOf"):
            if FIREWALL not in fields[key].split():
                raise ValueError(f"missing loaded {key} dependency")
        if "/opt/tt-server/scripts/firewall-ready.sh" not in fields["ExecStartPre"]:
            raise ValueError("missing loaded startup gate")
    return {key: fields[key] for key in fields
            if key == "InvocationID" or key.endswith("TimestampMonotonic")}


def sample():
    rules = json.loads(subprocess.check_output(
        ["nft", "-j", "-a", "list", "table", "inet", "tt_filter"]))
    handle, = (item["table"]["handle"] for item in rules["nftables"] if "table" in item)
    if type(handle) is not int or handle <= 0:
        raise ValueError("invalid tt_filter handle")
    return unit(ENDPOINT), unit(FIREWALL), handle


def healthy_sample():
    first = sample()
    subprocess.run(["make", "doctor"], check=True)
    if sample() != first:
        raise ValueError("units or table changed during doctor")
    return first


def verify(before, after, since):
    endpoint, firewall, handle = after
    for name, old, new in zip((ENDPOINT, FIREWALL), before[:2], after[:2]):
        if old["InvocationID"] == new["InvocationID"]:
            raise ValueError(f"{name} did not restart")
    if before[2] == handle:
        raise ValueError("no evidence of tt_filter replacement")

    # The complete firewall stop/start interval must fit inside endpoint downtime.
    previous = since
    for service, transitions in ((endpoint, TRANSITIONS[:2]), (firewall, TRANSITIONS),
                                 (endpoint, TRANSITIONS[2:])):
        for transition in transitions:
            stamp = int(service[transition + "TimestampMonotonic"])
            if stamp <= previous:
                name = ENDPOINT if service is endpoint else FIREWALL
                raise ValueError(f"missing, ambiguous or out-of-order {name} {transition}")
            previous = stamp


def main():
    before = healthy_sample()
    since = time.monotonic_ns() // 1000
    input("Waiting for one external nftables restart. Press Enter after recovery. ")
    verify(before, healthy_sample(), since)
    print("PASS: ordered unit transitions, replaced tt_filter and healthy endpoint")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Restart check failed: {error}") from None
