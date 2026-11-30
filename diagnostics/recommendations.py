# User-facing first checks are ordered from corroboration to isolation.
ACTIONS = {
    "gateway": [
        "Check the selected gateway and interface in the OS routing table.",
        "Compare from a second LAN host, then inspect the access link and gateway.",
    ],
    "device": [
        "Confirm the device address and power state.",
        "Check its ICMP policy and test a known service from another LAN host.",
    ],
    "dns": [
        "Query the same name and type against each configured resolver.",
        "Check response codes, resolver reachability and the authoritative record.",
    ],
    "latency": [
        "Compare wired and wireless measurements to the same target.",
        "Compare with the gateway RTT and inspect link utilization.",
    ],
    "loss": [
        "Repeat a longer ICMP sample and compare with a TCP service.",
        "Inspect link errors and congestion along the suspected segment.",
    ],
    "unstable": [
        "Compare successive RTTs while the link is idle.",
        "Check Wi-Fi signal, roaming events and interface error counters.",
    ],
    "internet": [
        "Test a second independent public IP and a known TCP service.",
        "Compare with another device and check the WAN link status.",
    ],
    "upstream": [
        "Repeat the route from a second vantage point.",
        "Share timestamped reachability checks and explicit route errors with the upstream operator.",
    ],
}
