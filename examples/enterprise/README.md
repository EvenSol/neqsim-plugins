# Fictional wet-gas extension

Run `python tests/enterprise_example.py` at the repository root after the public build.
Keep the example outside both distributions. In a company deployment, use a
separately reviewed private repository for the adapter, policy and manifest.

The example maps a fixed methane/water lab from percent and absolute kPa to
the public calculation, checks the composition and exercises an approval gate.
The test rejects an unknown company, insufficient rights, mismatched engine,
absent or duplicated dependencies, incompatible units, and a remote route.
It then replays the original lock and compares the mapped result to a public run.
It scans both ZIPs for the fictional tenant marker. This is a regression probe,
not a comprehensive secret scanner.

The caller supplies simulated claims, trusted code and a local calculation.
There is no authentication service or real isolation here. Production hosts must
authenticate before discovery, enforce permissions and egress outside the model,
bind approval to a specific result and reviewer, and isolate caches and records.
For upgrades, rebuild in a private staging area, change pins together, rerun
company reference cases, and retain the previous artifacts and manifest for rollback.
